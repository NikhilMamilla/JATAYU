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
chain uses its transfers once, so ``repeats`` counts disjoint trips round the same cycle.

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
from dataclasses import dataclass, fields
from datetime import date
from enum import StrEnum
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
STOP_POLL_OPS: Final = 1024
HIGH_SHARE_BP: Final = 1000
CRITICAL_SHARE_BP: Final = 2500
CRITICAL_REPEATS: Final = 3
EV_IDS_CAP: Final = 60
MATCH_LEVEL: Final = "EXACT"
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

    @property
    def ev_ids(self) -> tuple[str, ...]:
        """The debit leg first, then the credit leg, whichever are in the case."""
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
    """Nodes in cycle order, starting with the payer of the first chosen hop."""
    chains: tuple[tuple[Transfer, ...], ...]
    """Disjoint trips round the cycle, first by date; ``chains[0]`` is the chosen one."""
    edge_transfers: tuple[tuple[Transfer, ...], ...]
    """Every transfer on each hop's edge, aligned with ``party_keys``."""
    amount_spread_bp: int
    """(max hop - min hop) / max hop of the chosen chain, half-even."""
    elapsed_days: int
    """Last hop date - first hop date of the chosen chain."""

    @property
    def repeats(self) -> int:
        return len(self.chains)

    @property
    def total_paise(self) -> int:
        """Money sent round the cycle: the first hop's amount, summed over every trip."""
        return sum(chain[0].amount_paise for chain in self.chains)

    def ev_ids(self, cap: int = EV_IDS_CAP) -> tuple[str, ...]:
        """The chosen transaction of every hop first, then the other transactions on the
        cycle's edges (in hop order, then date order), at most ``cap``."""
        out: list[str] = []
        seen: set[str] = set()
        ordered = [*self.chains[0], *(t for hop in self.edge_transfers for t in hop)]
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


def _starts(
    hops: Sequence[tuple[Transfer, ...]],
) -> Iterator[tuple[date, int, tuple[date, str, str], Transfer]]:
    """Every (rotation, starting transfer) in date order, then rotation, then transfer key."""
    keyed = [[(t.txn_date, r, t.sort_key, t) for t in hop] for r, hop in enumerate(hops)]
    return heapq.merge(*keyed, key=lambda item: item[:3])


def _validate(
    cycle: Cycle, graph: TransferGraph, limits: CycleLimits, meter: _Meter
) -> CircularCycle | BudgetKind | None:
    """The cycle if it passes V1 to V5, None if not, or the budget kind if the budget ran out."""
    if not any(graph.holder_roles.get(node) in RELEVANT_ROLES for node in cycle):  # V4
        return None
    k = len(cycle)
    hops = [graph.edges[(cycle[i], cycle[(i + 1) % k])] for i in range(k)]
    hop_dates = [[t.txn_date for t in hop] for hop in hops]
    used: set[Transfer] = set()
    chains: list[tuple[int, tuple[Transfer, ...]]] = []
    for _, rotation, _, first in _starts(hops):
        if not meter.step():
            return meter.kind if meter.kind is not None else BudgetKind.OPS
        if first in used:
            continue
        chain = [first]
        for j in range(1, k):
            hop_no = (rotation + j) % k
            hop = hops[hop_no]
            position = bisect.bisect_left(hop_dates[hop_no], chain[-1].txn_date)
            chosen: Transfer | None = None
            while position < len(hop):
                if not meter.step():
                    return meter.kind if meter.kind is not None else BudgetKind.OPS
                if hop[position] not in used:
                    chosen = hop[position]
                    break
                position += 1
            if chosen is None or (chosen.txn_date - first.txn_date).days > limits.window_days:
                break  # V2 cannot hold: every later transfer on this hop is later still
            chain.append(chosen)
        if len(chain) < k:
            continue
        dates_in_order = all(chain[i].txn_date <= chain[i + 1].txn_date for i in range(k - 1))  # V3
        amounts = [t.amount_paise for t in chain]
        if dates_in_order and _within_tolerance(amounts, limits.amount_tolerance_bp):  # V1, V5
            chains.append((rotation, tuple(chain)))
            used.update(chain)
    if not chains:
        return None
    rotation, chosen_chain = chains[0]
    order = tuple(cycle[(rotation + i) % k] for i in range(k))
    return CircularCycle(
        party_keys=order,
        chains=tuple(chain for _, chain in chains),
        edge_transfers=tuple(hops[(rotation + i) % k] for i in range(k)),
        amount_spread_bp=spread_bp([t.amount_paise for t in chosen_chain]),
        elapsed_days=(chosen_chain[-1].txn_date - chosen_chain[0].txn_date).days,
    )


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
    found: list[CircularCycle] = []
    for cycle in candidates:
        outcome = _validate(cycle, graph, limits, check_meter)
        if isinstance(outcome, BudgetKind):
            kind = kind or outcome
            break
        if outcome is not None:
            found.append(outcome)
    ops_used = search_meter.ops + check_meter.ops
    return CycleSearchResult(
        True, graph.accounts_in_case, tuple(found), len(candidates), ops_used, kind, applicants
    )


# ---------------------------------------------------------------------------- finding inputs


def cycle_severity(
    cycle: CircularCycle, applicant_keys: frozenset[str], applicant_turnover_paise: int | None
) -> Severity:
    """8.4 "Severity": MEDIUM; HIGH when the cycle passes through the applicant and carries at
    least ``HIGH_SHARE_BP`` of its turnover; CRITICAL at ``CRITICAL_SHARE_BP`` (through the
    applicant) or at ``CRITICAL_REPEATS`` disjoint trips. Only EXACT keys meet in the graph, so
    the POSSIBLE cap at MEDIUM does not arise here. Boundaries are exact integer comparisons;
    no turnover (None or 0) gives no share, so MEDIUM unless the repeats make it CRITICAL."""
    if cycle.repeats >= CRITICAL_REPEATS:
        return Severity.CRITICAL
    turnover = applicant_turnover_paise
    if applicant_keys.isdisjoint(cycle.party_keys) or turnover is None or turnover <= 0:
        return Severity.MEDIUM
    moved = cycle.total_paise * BPS_PER_UNIT  # exact: moved / turnover >= band / 10000
    if moved >= CRITICAL_SHARE_BP * turnover:
        return Severity.CRITICAL
    if moved >= HIGH_SHARE_BP * turnover:
        return Severity.HIGH
    return Severity.MEDIUM


def circular_trading_params(cycle: CircularCycle) -> dict[str, int | str]:
    return {
        "cycle_len": len(cycle.party_keys),
        "cycle_party_keys": PARTY_KEYS_SEPARATOR.join(cycle.party_keys),
        "cycle_total_paise": cycle.total_paise,
        "amount_spread_bp": cycle.amount_spread_bp,
        "elapsed_days": cycle.elapsed_days,
        "match_level": MATCH_LEVEL,
    }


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
