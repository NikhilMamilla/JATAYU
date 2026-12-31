"""kernel.recon.cycles: bounded, deterministic cycle search over the case's transfer graph
(recon_design.md 8.4 and section 7; W2-SW-06).

Owner: Sathwik
Allowed imports: contracts, the standard library and ``kernel.finance.*``.
Status: IMPLEMENTED (W2-SW-06). The Fraud agent (W2-SW-07) turns the result into findings.

Graph (8.4 "Graph"). Nodes are party keys: each statement's ``account_holder_key`` and each row's
``party_key`` (Intake's key; only EXACT keys meet, nothing is merged here). A debit row is an
observation holder -> party, a credit row party -> holder. A row without a ``party_key``, or with
the holder's own key, is not a transfer between two parties and is left out. One real transfer
seen in two statements (A's debit to B and B's credit from A) is **one** observation: the credit
is linked to an unlinked debit in the payer's statement with the same amount, the payee's key and
a date at most ``LEG_LINK_DAYS`` (3) away (closest date first, then canonical row order); the
observation keeps both ev ids and the payer-side date. A credit with no such debit (the payer has
no statement in the case, or the row is missing there) stays an observation of its own.

Search (8.4 "Search"). Only inside strongly connected components of size >= 2 (Tarjan, sorted
adjacency). For each start node in sorted order, depth-first over sorted neighbours that sort
after the start and are not on the path; a cycle is reported when an edge returns to the start,
so each cycle is found once, rooted at its smallest node, whatever the insertion order. Lengths
2 to ``CycleLimits.max_len`` (5; 6 on the deep check).

Validity (8.4 V1 to V5). Starting hops are tried in date order over every rotation of the
cycle (money can start anywhere on it). From a starting transfer, each next hop takes the
earliest unused transfer on or after the previous hop's date (V3 holds by construction); the
chain is kept when the hop amounts are within ``amount_tolerance_bp`` of the largest (V1, V5:
``amount_spread_bp``) and the last hop is at most ``window_days`` after the first (V2). A cycle
must also pass through the applicant, a promoter or a declared related entity (V4). Every kept
chain uses its transfers once, so ``repeats`` counts disjoint trips round the same cycle. A cycle
with no such chain gets one more look: ``_shrinking`` (each party keeps a part; decision 97).

The trip shown first (8.4 "The trip shown first"). In busy trade the earliest chain is often a chance match, so
``_show_closest`` picks the trip the officer reads first: whole payments, then the closest amounts, then the shortest
time. It uses only the payments of the kept chains and changes nothing else: the circles, the chains, their total,
``repeats`` and the severity stay. It has a step limit of its own (``SHOWN_MAX_OPS``) and at the limit keeps the
earliest chain; that is not a truncated search, because every circle was still found.

Budgets (8.4 "Budgets"), counted in operations so a replay on any machine gives the same answer.
The search spends one operation per edge examined, up to ``max_ops``. Validation has a budget
of its own of the same size, one operation per transfer examined, so a graph with many
transfers per edge cannot run unbounded after the search, and the cycles a truncated search
did find are still validated and returned. ``ops_used`` is the sum of both. Hitting either
budget or ``max_cycles`` returns what was found with ``budget_kind`` OPS or CYCLES
(reproducible; the search's kind wins when both stop). A graph over ``max_nodes`` or ``max_edges`` is refused before any
search (GRAPH_SIZE). An optional ``should_stop`` (the agent's wall-time guard) is polled every
``STOP_POLL_OPS`` operations; a stop there is WALL_TIME and not reproducible. A truncated
result is never a clean bill (section 7: ``CYCLE_SEARCH_TRUNCATED``).

One account holder (section 7, decision A1). With fewer than two account holders in the case
the graph is a star: nothing is searched and the result says ``assessable = False``, which the
agent reports as ``MULTIHOP_NOT_ASSESSABLE``, never as "no cycle".
"""

from __future__ import annotations

import bisect
import heapq
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, fields, replace
from datetime import date
from enum import StrEnum
from fractions import Fraction
from typing import Final

from saakshya.contracts.enums import Severity
from saakshya.contracts.parsed import BankStatement
from saakshya.contracts.transactions import Transaction
from saakshya.kernel.finance.numeric import (
    BPS_PER_UNIT,
    FinanceInputError,
    div_round_half_even,
)
from saakshya.kernel.finance.rows import canonical_order, is_credit

MIN_LEN: Final = 2
DEFAULT_MAX_LEN: Final = 5
DEEP_MAX_LEN: Final = 6
DEFAULT_MAX_OPS: Final = 2_000_000
DEFAULT_MAX_CYCLES: Final = 10_000
DEFAULT_MAX_NODES: Final = 5_000
DEFAULT_MAX_EDGES: Final = 50_000
DEFAULT_WINDOW_DAYS: Final = 90
DEFAULT_AMOUNT_TOLERANCE_BP: Final = 1000
LEG_LINK_DAYS: Final = 3
SPLIT_DAYS: Final = 3
MAX_PIECES: Final = 3
MANY_DAYS: Final = 10
MANY_PIECES: Final = 8
"""A hop may be paid in two or three pieces within ``SPLIT_DAYS``, or in four to eight within ``MANY_DAYS``."""
CUT_BP: Final = 2000
CUT_DAYS: Final = 15
"""A shrinking circle: each party may keep up to ``CUT_BP`` (20 %) and must pay on within ``CUT_DAYS``."""
CLOSE_TOLERANCE_BP: Final = 300
"""A hop that is not simply the next payment on the edge (a later one, or one paid in pieces) must match this closely
(3 %). Partners who also trade normally would otherwise look like a circle by chance."""
STOP_POLL_OPS: Final = 1024
SHOWN_MAX_OPS: Final = 500_000
"""Steps for choosing the trip shown first, for all circles of a case together."""
OTHERS_MAX_OPS: Final = 500_000
"""Steps for counting the other payments that also fit, for all circles of a case together."""
EV_IDS_CAP: Final = 60
MATCH_LEVEL: Final = "EXACT"
POSSIBLE: Final = "POSSIBLE"
PARTY_KEYS_SEPARATOR: Final = ">"
RELEVANT_ROLES: Final = frozenset({"APPLICANT", "PROMOTER", "RELATED_ENTITY"})
_ROLE_RANK: Final = {"APPLICANT": 0, "PROMOTER": 1, "RELATED_ENTITY": 2, "OTHER": 3}

Cycle = tuple[str, ...]
EdgeKey = tuple[str, str]


class BudgetKind(StrEnum):
    OPS = "OPS"
    CYCLES = "CYCLES"
    GRAPH_SIZE = "GRAPH_SIZE"
    WALL_TIME = "WALL_TIME"


@dataclass(frozen=True, slots=True)
class CycleLimits:
    """The search limits; defaults are ``config/app.yaml`` (``graph.*`` and ``recon.*``)."""

    max_len: int = DEFAULT_MAX_LEN
    max_ops: int = DEFAULT_MAX_OPS
    max_cycles: int = DEFAULT_MAX_CYCLES
    max_nodes: int = DEFAULT_MAX_NODES
    max_edges: int = DEFAULT_MAX_EDGES
    window_days: int = DEFAULT_WINDOW_DAYS
    amount_tolerance_bp: int = DEFAULT_AMOUNT_TOLERANCE_BP

    def __post_init__(self) -> None:
        for item in fields(self):
            if type(getattr(self, item.name)) is not int:
                raise FinanceInputError(f"{item.name} must be an int")
        if self.max_len < MIN_LEN:
            raise FinanceInputError("max_len must be at least 2")
        if min(self.max_ops, self.max_cycles, self.max_nodes, self.max_edges) < 1:
            raise FinanceInputError("budgets and graph limits must be at least 1")
        if self.window_days < 0 or not 0 <= self.amount_tolerance_bp <= BPS_PER_UNIT:
            raise FinanceInputError("window_days must be >= 0, amount_tolerance_bp in 0..10000")


@dataclass(frozen=True, slots=True)
class Transfer:
    """One observed movement of money from ``payer`` to ``payee``."""

    payer: str
    payee: str
    amount_paise: int
    txn_date: date
    debit_ev_id: str | None
    credit_ev_id: str | None
    parts: tuple[Transfer, ...] = ()
    """Set when one hop was paid in pieces (``SPLIT_DAYS``, ``MANY_DAYS``): the pieces. The amount is their sum and the
    date is the last piece's."""

    @property
    def ev_ids(self) -> tuple[str, ...]:
        """The debit leg first, then the credit leg, whichever are in the case."""
        if self.parts:
            return tuple(e for part in self.parts for e in part.ev_ids)
        return tuple(e for e in (self.debit_ev_id, self.credit_ev_id) if e is not None)

    @property
    def sort_key(self) -> tuple[date, str, str]:
        return (self.txn_date, self.debit_ev_id or "", self.credit_ev_id or "")


@dataclass(frozen=True, slots=True)
class TransferGraph:
    edges: Mapping[EdgeKey, tuple[Transfer, ...]]
    """Every directed payer -> payee edge with its transfers in date order."""
    holder_roles: Mapping[str, str]
    """Account holder key -> holder role (the most central role when a holder has several)."""
    accounts_in_case: int
    """Distinct accounts (``account_no_hash``) across the case's statements."""

    @property
    def nodes(self) -> tuple[str, ...]:
        return tuple(sorted({key for edge in self.edges for key in edge}))

    @property
    def applicant_keys(self) -> frozenset[str]:
        return frozenset(k for k, role in self.holder_roles.items() if role == "APPLICANT")


@dataclass(frozen=True, slots=True)
class SearchOutcome:
    """The structural search alone: candidate cycles, rooted at their smallest node."""

    cycles: tuple[Cycle, ...]
    ops_used: int
    budget_kind: BudgetKind | None


@dataclass(frozen=True, slots=True)
class CircularCycle:
    """A candidate cycle that passed V1 to V5."""

    party_keys: Cycle
    """Nodes in cycle order, starting with the payer of the first hop of ``chains[0]``."""
    chains: tuple[tuple[Transfer, ...], ...]
    """Disjoint trips round the cycle, first by date."""
    shown: tuple[Transfer, ...]
    """The trip the officer reads first (``_show_closest``), made only of payments in ``chains``."""
    edge_transfers: tuple[tuple[Transfer, ...], ...]
    """Every transfer on each hop's edge, aligned with ``party_keys``."""
    amount_spread_bp: int
    """(max hop - min hop) / max hop of the shown trip, half-even."""
    elapsed_days: int
    """Last hop date - first hop date of the shown trip."""
    shrinks: bool = False
    """Found only because each party kept a part (``_shrinking``): weaker evidence than a circle of equal amounts."""
    others_fit: bool | None = None
    """Whether another set of payments also fits this circle (``_other_sets``). None: the steps ran out before one was
    found, so nothing may be said, least of all that there is only one."""
    other_sets: int | None = None
    """How many other sets fit. None when the count was cut short."""

    @property
    def repeats(self) -> int:
        return len(self.chains)

    @property
    def total_paise(self) -> int:
        """Money sent round the cycle: the first hop's amount, summed over every trip."""
        return sum(chain[0].amount_paise for chain in self.chains)

    def ev_ids(self, cap: int = EV_IDS_CAP) -> tuple[str, ...]:
        """The shown trip first, then the earliest trip, then the other transactions on the
        cycle's edges (in hop order, then date order), at most ``cap``."""
        out: list[str] = []
        seen: set[str] = set()
        ordered = [*self.shown, *self.chains[0], *(t for hop in self.edge_transfers for t in hop)]
        for transfer in ordered:
            for ev_id in transfer.ev_ids:
                if ev_id not in seen and len(out) < cap:
                    seen.add(ev_id)
                    out.append(ev_id)
        return tuple(out)


@dataclass(frozen=True, slots=True)
class CycleSearchResult:
    assessable: bool
    """False with fewer than two account holders: nothing searched (MULTIHOP_NOT_ASSESSABLE)."""
    accounts_in_case: int
    cycles: tuple[CircularCycle, ...]
    candidates_found: int
    ops_used: int
    budget_kind: BudgetKind | None
    applicant_keys: frozenset[str]

    @property
    def truncated(self) -> bool:
        return self.budget_kind is not None

    @property
    def reproducible(self) -> bool:
        return self.budget_kind != BudgetKind.WALL_TIME


# ---------------------------------------------------------------------------- graph


def build_graph(statements: Iterable[BankStatement]) -> TransferGraph:
    """The case's transfer graph (module docstring, "Graph")."""
    stmts = tuple(statements)
    holder_roles: dict[str, str] = {}
    for stmt in stmts:
        known = holder_roles.get(stmt.account_holder_key)
        if known is None or _ROLE_RANK[stmt.holder_role] < _ROLE_RANK[known]:
            holder_roles[stmt.account_holder_key] = stmt.holder_role
    rows = canonical_order(t for stmt in stmts for t in stmt.transactions)
    debits: dict[tuple[str, str, int], list[Transaction]] = {}
    credits: list[Transaction] = []
    for txn in rows:
        party = txn.party_key
        if party is None or party == txn.account_holder_key:
            continue
        if is_credit(txn):
            credits.append(txn)
        else:
            debits.setdefault((txn.account_holder_key, party, txn.amount_paise), []).append(txn)

    linked: dict[str, Transaction] = {}  # debit ev id -> its credit leg
    unlinked_credits: list[Transaction] = []
    for credit in credits:
        assert credit.party_key is not None
        candidates = [
            d
            for d in debits.get(
                (credit.party_key, credit.account_holder_key, credit.amount_paise), []
            )
            if d.ev_id not in linked and abs((d.txn_date - credit.txn_date).days) <= LEG_LINK_DAYS
        ]
        if candidates:
            debit = min(
                candidates,
                key=lambda d: (
                    abs((d.txn_date - credit.txn_date).days),
                    d.txn_date,
                    d.statement_id,
                    d.seq,
                    d.ev_id,
                ),
            )
            linked[debit.ev_id] = credit
        else:
            unlinked_credits.append(credit)

    edges: dict[EdgeKey, list[Transfer]] = {}
    for group in debits.values():
        for debit in group:
            assert debit.party_key is not None
            credit_leg = linked.get(debit.ev_id)
            transfer = Transfer(
                payer=debit.account_holder_key,
                payee=debit.party_key,
                amount_paise=debit.amount_paise,
                txn_date=debit.txn_date,
                debit_ev_id=debit.ev_id,
                credit_ev_id=credit_leg.ev_id if credit_leg is not None else None,
            )
            edges.setdefault((transfer.payer, transfer.payee), []).append(transfer)
    for credit in unlinked_credits:
        assert credit.party_key is not None
        transfer = Transfer(
            payer=credit.party_key,
            payee=credit.account_holder_key,
            amount_paise=credit.amount_paise,
            txn_date=credit.txn_date,
            debit_ev_id=None,
            credit_ev_id=credit.ev_id,
        )
        edges.setdefault((transfer.payer, transfer.payee), []).append(transfer)
    return TransferGraph(
        edges={k: tuple(sorted(v, key=lambda t: t.sort_key)) for k, v in sorted(edges.items())},
        holder_roles=dict(sorted(holder_roles.items())),
        accounts_in_case=len({stmt.account_no_hash for stmt in stmts}),
    )


# ---------------------------------------------------------------------------- budget


class _Meter:
    """Counts operations against ``max_ops`` and polls ``should_stop``."""

    def __init__(self, max_ops: int, should_stop: Callable[[], bool] | None) -> None:
        self.max_ops = max_ops
        self.should_stop = should_stop
        self.ops = 0
        self.kind: BudgetKind | None = None

    def step(self) -> bool:
        """Spend one operation; False (and ``kind`` set) when no budget is left."""
        if self.ops >= self.max_ops:
            self.kind = BudgetKind.OPS
            return False
        self.ops += 1
        if self.should_stop is not None and self.ops % STOP_POLL_OPS == 0 and self.should_stop():
            self.kind = BudgetKind.WALL_TIME
            return False
        return True


# ---------------------------------------------------------------------------- search


def _adjacency(pairs: Iterable[EdgeKey]) -> dict[str, list[str]]:
    adj: dict[str, set[str]] = {}
    for u, v in pairs:
        if u == v:
            continue
        adj.setdefault(u, set()).add(v)
        adj.setdefault(v, set())
    return {node: sorted(adj[node]) for node in sorted(adj)}


def _strong_components(adj: Mapping[str, Sequence[str]]) -> dict[str, int]:
    """Tarjan's algorithm, iterative, over sorted nodes and neighbours: node -> component no."""
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    component: dict[str, int] = {}
    counter = 0
    components = 0
    for root in adj:
        if root in index:
            continue
        index[root] = low[root] = counter
        counter += 1
        stack.append(root)
        on_stack.add(root)
        work: list[tuple[str, int]] = [(root, 0)]
        while work:
            node, i = work[-1]
            neighbours = adj[node]
            if i < len(neighbours):
                work[-1] = (node, i + 1)
                nxt = neighbours[i]
                if nxt not in index:
                    index[nxt] = low[nxt] = counter
                    counter += 1
                    stack.append(nxt)
                    on_stack.add(nxt)
                    work.append((nxt, 0))
                elif nxt in on_stack:
                    low[node] = min(low[node], index[nxt])
                continue
            work.pop()
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[node])
            if low[node] == index[node]:
                while True:
                    member = stack.pop()
                    on_stack.discard(member)
                    component[member] = components
                    if member == node:
                        break
                components += 1
    return component


def _search(
    pairs: Iterable[EdgeKey], max_len: int, max_cycles: int, meter: _Meter
) -> tuple[tuple[Cycle, ...], BudgetKind | None]:
    adj = _adjacency(pairs)
    component = _strong_components(adj)
    sizes: dict[int, int] = {}
    for number in component.values():
        sizes[number] = sizes.get(number, 0) + 1
    inner = {
        node: [n for n in neighbours if component[n] == component[node]]
        for node, neighbours in adj.items()
        if sizes[component[node]] >= MIN_LEN
    }
    cycles: list[Cycle] = []
    for start in inner:
        stack: list[tuple[str, int]] = [(start, 0)]
        path: list[str] = [start]
        on_path: set[str] = {start}
        while stack:
            node, i = stack[-1]
            neighbours = inner[node]
            if i >= len(neighbours):
                stack.pop()
                on_path.discard(path.pop())
                continue
            stack[-1] = (node, i + 1)
            if not meter.step():
                return tuple(cycles), meter.kind
            nxt = neighbours[i]
            if nxt == start:
                cycles.append(tuple(path))
                if len(cycles) >= max_cycles:
                    return tuple(cycles), BudgetKind.CYCLES
            elif nxt > start and nxt not in on_path and len(path) < max_len:
                stack.append((nxt, 0))
                path.append(nxt)
                on_path.add(nxt)
    return tuple(cycles), None


def find_cycles(
    pairs: Iterable[EdgeKey],
    *,
    max_len: int = DEFAULT_MAX_LEN,
    max_ops: int = DEFAULT_MAX_OPS,
    max_cycles: int = DEFAULT_MAX_CYCLES,
    should_stop: Callable[[], bool] | None = None,
) -> SearchOutcome:
    """Every simple cycle of length 2 to ``max_len`` over the directed ``pairs``, each once,
    rooted at its smallest node; truncated at ``max_ops`` operations or ``max_cycles`` cycles."""
    limits = CycleLimits(max_len=max_len, max_ops=max_ops, max_cycles=max_cycles)
    meter = _Meter(limits.max_ops, should_stop)
    cycles, kind = _search(pairs, limits.max_len, limits.max_cycles, meter)
    return SearchOutcome(cycles=cycles, ops_used=meter.ops, budget_kind=kind)


# ---------------------------------------------------------------------------- validity


def spread_bp(amounts: Sequence[int]) -> int:
    """(max - min) / max in basis points, half-even (V5's ``amount_spread_bp``)."""
    largest = max(amounts)
    return div_round_half_even((largest - min(amounts)) * BPS_PER_UNIT, largest)


def _within_tolerance(amounts: Sequence[int], tolerance_bp: int) -> bool:
    """V1, exact: (max - min) * 10000 <= tolerance_bp * max."""
    largest = max(amounts)
    return (largest - min(amounts)) * BPS_PER_UNIT <= tolerance_bp * largest


def _first_day(item: Transfer) -> date:
    return item.parts[0].txn_date if item.parts else item.txn_date


def _options(hop: tuple[Transfer, ...]) -> tuple[Transfer, ...]:
    """The payments of one edge, plus every run of them that can be one payment in pieces (``MANY_PIECES``)."""
    out = list(hop)
    for i, start in enumerate(hop):
        for size in range(2, MANY_PIECES + 1):
            run = hop[i : i + size]
            days = (run[-1].txn_date - start.txn_date).days
            if len(run) < size or days > MANY_DAYS:
                break
            if size <= MAX_PIECES and days > SPLIT_DAYS:
                continue
            out.append(
                Transfer(
                    payer=start.payer,
                    payee=start.payee,
                    amount_paise=sum(t.amount_paise for t in run),
                    txn_date=run[-1].txn_date,
                    debit_ev_id=start.debit_ev_id,
                    credit_ev_id=start.credit_ev_id,
                    parts=run,
                )
            )
    out.sort(key=lambda t: (_first_day(t), len(t.parts), t.sort_key))
    return tuple(out)


def _starts(
    hops: Sequence[tuple[Transfer, ...]],
) -> Iterator[tuple[date, int, tuple[date, str, str], Transfer]]:
    """Every (rotation, starting transfer) in date order, then rotation, then transfer key."""
    keyed = [[(t.txn_date, r, t.sort_key, t) for t in hop] for r, hop in enumerate(hops)]
    return heapq.merge(*keyed, key=lambda item: item[:3])


def _shrinking(
    cycle: Cycle, graph: TransferGraph, options: Sequence[tuple[Transfer, ...]], meter: _Meter
) -> tuple[int, tuple[Transfer, ...]] | BudgetKind | None:
    """One trip where the applicant pays, each party keeps a part and passes the rest on quickly, and it comes back.

    Three parties or more: with two it is a round trip, which has its own check. The amounts never grow, each hop
    keeps at least ``1 - CUT_BP`` of the one before, and follows it within ``CUT_DAYS``."""
    k = len(cycle)
    if k <= MIN_LEN:
        return None
    applicants = graph.applicant_keys
    dates = [[_first_day(t) for t in hop] for hop in options]
    for rotation in (i for i in range(k) if cycle[i] in applicants):
        trips: list[tuple[Transfer, ...]] = [(t,) for t in reversed(options[rotation])]
        while trips:
            trip = trips.pop()
            if len(trip) == k:
                return rotation, trip
            last = trip[-1]
            hop_no = (rotation + len(trip)) % k
            following: list[tuple[Transfer, ...]] = []
            for item in options[hop_no][bisect.bisect_left(dates[hop_no], last.txn_date) :]:
                if not meter.step():
                    return meter.kind if meter.kind is not None else BudgetKind.OPS
                if (_first_day(item) - last.txn_date).days > CUT_DAYS:
                    break
                kept_bp = (last.amount_paise - item.amount_paise) * BPS_PER_UNIT
                if 0 <= kept_bp <= CUT_BP * last.amount_paise:
                    following.append((*trip, item))
            # the closest amount is tried first, so a hop paid in pieces is cited whole
            trips.extend(sorted(following, key=lambda t: t[-1].amount_paise))
    return None


def _validate(
    cycle: Cycle, graph: TransferGraph, limits: CycleLimits, meter: _Meter
) -> CircularCycle | BudgetKind | None:
    """The cycle if it passes V1 to V5, None if not, or the budget kind if the budget ran out."""
    if not any(graph.holder_roles.get(node) in RELEVANT_ROLES for node in cycle):  # V4
        return None
    k = len(cycle)
    hops = [graph.edges[(cycle[i], cycle[(i + 1) % k])] for i in range(k)]
    options = [_options(hop) for hop in hops]
    option_dates = [[_first_day(t) for t in hop] for hop in options]
    used: set[str] = set()
    chains: list[tuple[int, tuple[Transfer, ...]]] = []
    for _, rotation, _, first in _starts(options):
        if not meter.step():
            return meter.kind if meter.kind is not None else BudgetKind.OPS
        if not used.isdisjoint(first.ev_ids):
            continue
        chain = [first]
        exact = not first.parts
        for j in range(1, k):
            hop_no = (rotation + j) % k
            hop = options[hop_no]
            position = bisect.bisect_left(option_dates[hop_no], chain[-1].txn_date)
            chosen: Transfer | None = None
            next_one = True  # the next free payment on this edge may differ more than a later one
            while position < len(hop):
                if not meter.step():
                    return meter.kind if meter.kind is not None else BudgetKind.OPS
                item = hop[position]
                position += 1
                if (item.txn_date - first.txn_date).days > limits.window_days and not item.parts:
                    break  # V2 cannot hold: every later transfer on this hop is later still
                if not used.isdisjoint(item.ev_ids):
                    continue
                amounts = [t.amount_paise for t in chain] + [item.amount_paise]
                plain = exact and next_one and not item.parts
                close = min(limits.amount_tolerance_bp, CLOSE_TOLERANCE_BP)
                if _within_tolerance(amounts, limits.amount_tolerance_bp if plain else close):
                    chosen, exact = item, plain
                    break
                next_one = next_one and bool(item.parts)
            if chosen is None or (chosen.txn_date - first.txn_date).days > limits.window_days:
                break
            chain.append(chosen)
        if len(chain) < k:
            continue
        chains.append((rotation, tuple(chain)))
        used.update(e for t in chain for e in t.ev_ids)
    shrinks = not chains
    if shrinks:
        trip = _shrinking(cycle, graph, options, meter)
        if trip is None or isinstance(trip, BudgetKind):
            return trip
        chains.append(trip)
    rotation, chosen_chain = chains[0]
    order = tuple(cycle[(rotation + i) % k] for i in range(k))
    return CircularCycle(
        party_keys=order,
        chains=tuple(chain for _, chain in chains),
        shown=chosen_chain,
        edge_transfers=tuple(hops[(rotation + i) % k] for i in range(k)),
        amount_spread_bp=spread_bp([t.amount_paise for t in chosen_chain]),
        elapsed_days=(chosen_chain[-1].txn_date - chosen_chain[0].txn_date).days,
        shrinks=shrinks,
    )


def _closeness(trip: tuple[Transfer, ...]) -> tuple[bool, Fraction, int, tuple[object, ...]]:
    """Whole payments before pieces, then the closest amounts, then the shortest time. The dates and ev ids decide a
    tie, so there is always exactly one best trip."""
    amounts = [t.amount_paise for t in trip]
    return (
        any(t.parts for t in trip),
        Fraction(max(amounts) - min(amounts), max(amounts)),
        (trip[-1].txn_date - trip[0].txn_date).days,
        tuple(t.sort_key for t in trip),
    )


def _show_closest(cycle: CircularCycle, limits: CycleLimits, meter: _Meter) -> CircularCycle:
    """The same circle, showing the closest trip that its own chains' payments can make. A payment that a chance match
    used can go back to the trip it fits best. ``meter`` out of steps: the earliest chain stays."""
    if len(cycle.chains) < 2:
        return cycle
    k = len(cycle.party_keys)
    pools: dict[str, list[Transfer]] = {party: [] for party in cycle.party_keys}
    for chain in cycle.chains:
        for item in chain:
            pools[item.payer].append(item)
    hops = [
        sorted(pools[party], key=lambda t: (_first_day(t), t.sort_key))
        for party in cycle.party_keys
    ]
    dates = [[_first_day(t) for t in hop] for hop in hops]
    close = min(limits.amount_tolerance_bp, CLOSE_TOLERANCE_BP)
    best = min(cycle.chains, key=_closeness)
    for rotation in range(k):
        trips: list[tuple[Transfer, ...]] = [(t,) for t in hops[rotation]]
        while trips:
            trip = trips.pop()
            if len(trip) == k:
                best = min(best, trip, key=_closeness)
                continue
            hop_no = (rotation + len(trip)) % k
            for item in hops[hop_no][bisect.bisect_left(dates[hop_no], trip[-1].txn_date) :]:
                if not meter.step():
                    return cycle
                if (_first_day(item) - trip[0].txn_date).days > limits.window_days:
                    break
                amounts = [t.amount_paise for t in trip] + [item.amount_paise]
                in_time = (item.txn_date - trip[0].txn_date).days <= limits.window_days
                if in_time and _within_tolerance(amounts, close):
                    trips.append((*trip, item))
    return replace(
        cycle,
        shown=best,
        amount_spread_bp=spread_bp([t.amount_paise for t in best]),
        elapsed_days=(best[-1].txn_date - best[0].txn_date).days,
    )


def _other_sets(
    cycle: CircularCycle, graph: TransferGraph, limits: CycleLimits, meter: _Meter
) -> CircularCycle:
    """The same circle, saying whether other payments also fit it. A set is one payment (or run of pieces) per hop. It
    fits if it is one of the circle's own trips, or goes round in date order as closely as a later payment must
    (``CLOSE_TOLERANCE_BP``); a shrinking circle is held to its own rule. The trip shown is always one of the sets, so
    the others are all but one. ``meter`` out of steps: no number, and nothing at all until a second set was found."""
    k = len(cycle.party_keys)
    options = [_options(hop) for hop in cycle.edge_transfers]
    dates = [[_first_day(t) for t in hop] for hop in options]
    place = [{t: i for i, t in enumerate(hop)} for hop in options]
    hop_of = {party: i for i, party in enumerate(cycle.party_keys)}
    # a set is the place of its payment on every hop, so the same payments found from two starts count once
    sets: set[tuple[int, ...]] = set()
    for chain in cycle.chains:
        by_hop = sorted((hop_of[t.payer], t) for t in chain)
        sets.add(tuple(place[hop_no][t] for hop_no, t in by_hop))
    close = min(limits.amount_tolerance_bp, CLOSE_TOLERANCE_BP)
    rotations = [
        i for i in range(k) if not cycle.shrinks or cycle.party_keys[i] in graph.applicant_keys
    ]
    for rotation in rotations:
        trips: list[tuple[int, ...]] = [(i,) for i in range(len(options[rotation]))]
        while trips:
            trip = trips.pop()
            if len(trip) == k:
                sets.add(trip[k - rotation :] + trip[: k - rotation])
                continue
            so_far = [options[(rotation + j) % k][i] for j, i in enumerate(trip)]
            first, last = so_far[0], so_far[-1]
            hop_no = (rotation + len(trip)) % k
            for i in range(bisect.bisect_left(dates[hop_no], last.txn_date), len(options[hop_no])):
                if not meter.step():
                    return replace(cycle, others_fit=True if len(sets) > 1 else None)
                item = options[hop_no][i]
                if cycle.shrinks:
                    if (_first_day(item) - last.txn_date).days > CUT_DAYS:
                        break
                    kept_bp = (last.amount_paise - item.amount_paise) * BPS_PER_UNIT
                    fits = 0 <= kept_bp <= CUT_BP * last.amount_paise
                else:
                    if (_first_day(item) - first.txn_date).days > limits.window_days:
                        break
                    in_time = (item.txn_date - first.txn_date).days <= limits.window_days
                    amounts = [t.amount_paise for t in so_far] + [item.amount_paise]
                    fits = in_time and _within_tolerance(amounts, close)
                if fits:
                    trips.append((*trip, i))
    return replace(cycle, others_fit=len(sets) > 1, other_sets=len(sets) - 1)


# ---------------------------------------------------------------------------- entry point


def search_cycles(
    statements: Iterable[BankStatement],
    limits: CycleLimits | None = None,
    *,
    should_stop: Callable[[], bool] | None = None,
) -> CycleSearchResult:
    """The whole of 8.4 for one case: graph, size guard, search, validity."""
    limits = limits or CycleLimits()
    stmts = tuple(statements)
    graph = build_graph(stmts)
    applicants = graph.applicant_keys
    if len(graph.holder_roles) < MIN_LEN:
        return CycleSearchResult(False, graph.accounts_in_case, (), 0, 0, None, applicants)
    if len(graph.nodes) > limits.max_nodes or len(graph.edges) > limits.max_edges:
        return CycleSearchResult(
            True, graph.accounts_in_case, (), 0, 0, BudgetKind.GRAPH_SIZE, applicants
        )
    search_meter = _Meter(limits.max_ops, should_stop)
    candidates, kind = _search(graph.edges, limits.max_len, limits.max_cycles, search_meter)
    check_meter = _Meter(limits.max_ops, should_stop)
    shown_meter = _Meter(SHOWN_MAX_OPS, None)  # counted in steps only, so a replay agrees
    others_meter = _Meter(OTHERS_MAX_OPS, None)
    found: list[CircularCycle] = []
    for cycle in candidates:
        outcome = _validate(cycle, graph, limits, check_meter)
        if isinstance(outcome, BudgetKind):
            kind = kind or outcome
            break
        if outcome is not None:
            shown = _show_closest(outcome, limits, shown_meter)
            found.append(_other_sets(shown, graph, limits, others_meter))
    ops_used = search_meter.ops + check_meter.ops
    return CycleSearchResult(
        True, graph.accounts_in_case, tuple(found), len(candidates), ops_used, kind, applicants
    )


# ---------------------------------------------------------------------------- finding inputs


def cycle_severity(cycle: CircularCycle, match_level: str = MATCH_LEVEL) -> Severity:
    """Decision Q2 (``W2-RS-08_scorecard_decisions.md``, R-RS-02; Nikhil, 7 Dec 2026): a cycle
    over EXACT party keys is CRITICAL whatever its size or repeats (the grade caps at E). A
    cycle that needs a POSSIBLE party match is capped at MEDIUM (decision A4). The amount bands
    of 8.4 apply only there and to other fraud signals, so they cannot raise a cycle above MEDIUM.
    Only EXACT keys meet in this module's graph. A shrinking circle is HIGH (decision 97): the amounts differ, so a
    person has to look at it."""
    if match_level == MATCH_LEVEL:
        return Severity.HIGH if cycle.shrinks else Severity.CRITICAL
    if match_level == POSSIBLE:
        return Severity.MEDIUM
    raise FinanceInputError(f"unknown match level {match_level!r}")


def circular_trading_params(cycle: CircularCycle) -> dict[str, int | str]:
    return {
        "cycle_len": len(cycle.party_keys),
        "cycle_party_keys": PARTY_KEYS_SEPARATOR.join(cycle.party_keys),
        "cycle_total_paise": cycle.total_paise,
        "amount_spread_bp": cycle.amount_spread_bp,
        "elapsed_days": cycle.elapsed_days,
        "match_level": MATCH_LEVEL,
    }


def other_sets_params(cycle: CircularCycle) -> dict[str, int | bool]:
    """Optional params of the finding: ``other_sets_fit``, and ``other_sets_count`` only when every set was counted.
    Empty when the count was cut short before another set was found."""
    out: dict[str, int | bool] = {}
    if cycle.others_fit is not None:
        out["other_sets_fit"] = cycle.others_fit
    if cycle.other_sets is not None:
        out["other_sets_count"] = cycle.other_sets
    return out


def truncation_params(result: CycleSearchResult) -> dict[str, int | str | bool] | None:
    """``CYCLE_SEARCH_TRUNCATED`` params, or None when the search ran to the end."""
    if result.budget_kind is None:
        return None
    return {
        "ops_used": result.ops_used,
        "cycles_found": result.candidates_found,
        "budget_kind": result.budget_kind.value,
        "reproducible": result.reproducible,
    }


def multihop_params(result: CycleSearchResult) -> dict[str, int] | None:
    """``MULTIHOP_NOT_ASSESSABLE`` params, or None when the case could be searched."""
    if result.assessable:
        return None
    return {"accounts_in_case": result.accounts_in_case}
