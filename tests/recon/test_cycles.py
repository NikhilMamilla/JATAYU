"""T-CYC-01..07, P-CYC-01..02 and the W2-SW-06 extras: bounded cycle search (recon_design.md 8.4).

All data is synthetic. Scenario B comes from the generator (dev seed 1); every other case is built
here from a list of transfers between account holders, each leg written in the statement of the
holder it belongs to (payer: a debit, payee: a credit).
"""

from __future__ import annotations

import hashlib
import itertools
import random
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from pathlib import Path
from typing import Literal

import networkx as nx
import pytest
import yaml
from synthetic.scenarios import build_scenario_b

from saakshya.contracts.enums import Severity
from saakshya.contracts.findings import FINDING_CODE_META
from saakshya.contracts.parsed import BankStatement
from saakshya.contracts.transactions import Transaction
from saakshya.kernel.finance.numeric import FinanceInputError
from saakshya.kernel.recon import cycles
from saakshya.kernel.recon.cycles import (
    BudgetKind,
    CycleLimits,
    CycleSearchResult,
    build_graph,
    circular_trading_params,
    cycle_severity,
    find_cycles,
    multihop_params,
    search_cycles,
    truncation_params,
)
from saakshya.kernel.recon.one_account import find_pairs

pytestmark = pytest.mark.unit

REPO_ROOT = Path(__file__).resolve().parents[2]
DAY0 = date(2025, 4, 1)
LEG = 5_000_000  # Rs 50,000
Role = Literal["APPLICANT", "PROMOTER", "RELATED_ENTITY", "OTHER"]
Direction = Literal["CR", "DR"]


# ---------------------------------------------------------------------------- case builder


@dataclass(frozen=True)
class Move:
    payer: str
    payee: str
    amount: int
    day: int
    credit_day: int | None = None  # the payee's credit date, when it differs from the debit's


def _doc(holder: str) -> str:
    return hashlib.sha256(holder.encode()).hexdigest()[:6].upper()


def case(
    moves: Sequence[Move],
    *,
    roles: dict[str, Role] | None = None,
    holders: Sequence[str] | None = None,
) -> tuple[BankStatement, ...]:
    """One statement per holder; a move leaves a debit in the payer's statement and a credit in
    the payee's, for whichever of the two are holders. Other names are outside parties."""
    roles = roles or {}
    names = list(holders) if holders is not None else sorted({m.payer for m in moves})
    names = sorted(set(names) | set(roles))
    rows: dict[str, list[tuple[date, int, Direction, str, int]]] = {h: [] for h in names}
    for index, move in enumerate(moves):
        debit_date = DAY0 + timedelta(days=move.day)
        credit_date = DAY0 + timedelta(
            days=move.day if move.credit_day is None else move.credit_day
        )
        if move.payer in rows:
            rows[move.payer].append((debit_date, index, "DR", move.payee, move.amount))
        if move.payee in rows:
            rows[move.payee].append((credit_date, index, "CR", move.payer, move.amount))
    statements = []
    for number, holder in enumerate(names):
        doc = _doc(holder)
        account = hashlib.sha256(f"acct-{holder}".encode()).hexdigest()
        statement_id = f"STMT-{doc}-01"
        txns = [
            Transaction(
                ev_id=f"ev:{doc}:T:p001:r{seq + 1:03d}",
                statement_id=statement_id,
                account_holder_key=holder,
                account_no_hash=account,
                seq=seq,
                txn_date=when,
                direction=direction,
                amount_paise=amount,
                narration=f"NEFT {party}",
                counterparty_raw=party,
                party_key=party,
            )
            for seq, (when, _, direction, party, amount) in enumerate(sorted(rows[holder]))
        ]
        statements.append(
            BankStatement(
                statement_id=statement_id,
                doc_ev_id=f"ev:{doc}:P:p001:r000",
                account_holder_key=holder,
                account_no_hash=account,
                holder_role=roles.get(holder, "APPLICANT" if number == 0 else "RELATED_ENTITY"),
                account_type="CURRENT",
                period_start=DAY0,
                period_end=DAY0 + timedelta(days=400),
                transactions=tuple(txns),
            )
        )
    return tuple(statements)


def triangle(
    a: int = LEG, b: int = LEG, c: int = LEG, days: tuple[int, int, int] = (9, 29, 49)
) -> tuple[BankStatement, ...]:
    """A -> B -> C -> A, all three holders."""
    return case(
        [Move("A", "B", a, days[0]), Move("B", "C", b, days[1]), Move("C", "A", c, days[2])]
    )


def ids(result: CycleSearchResult) -> list[tuple[str, ...]]:
    return [c.party_keys for c in result.cycles]


# ---------------------------------------------------------------------------- T-CYC-01


def test_t_cyc_01_scenario_b_cycle_found_with_the_exact_transaction_ids_on_every_edge() -> None:
    bundle, label = build_scenario_b(1, include_related_statements=True)
    defect = label.planted_defects[0]
    result = search_cycles(bundle.bank_statements)
    assert result.assessable and not result.truncated
    assert len(result.cycles) == 1
    found = result.cycles[0]
    keys = {s.holder_role: s.account_holder_key for s in bundle.bank_statements}
    assert found.party_keys[0] == keys["APPLICANT"]
    assert found.party_keys == (
        "SYN-PARTY-B_circular-A",
        "SYN-PARTY-B_circular-B",
        "SYN-PARTY-B_circular-C",
    )
    hops = [(t.debit_ev_id, t.credit_ev_id, t.amount_paise) for t in found.chains[0]]
    assert hops == [(e.debit_ev_id, e.credit_ev_id, e.amount_paise) for e in defect.cycle_edges]
    assert set(found.ev_ids()) == set(defect.ev_ids)
    assert circular_trading_params(found) == {
        "cycle_len": 3,
        "cycle_party_keys": "SYN-PARTY-B_circular-A>SYN-PARTY-B_circular-B>SYN-PARTY-B_circular-C",
        "cycle_total_paise": LEG,
        "amount_spread_bp": 0,
        "elapsed_days": 40,
        "match_level": "EXACT",
    }
    assert truncation_params(result) is None and multihop_params(result) is None


# ---------------------------------------------------------------------------- T-CYC-02


def test_t_cyc_02_single_statement_is_not_assessable_and_nothing_is_searched() -> None:
    bundle, label = build_scenario_b(1, include_related_statements=False)
    assert label.expected_outcome == "MULTIHOP_NOT_ASSESSABLE"
    result = search_cycles(bundle.bank_statements)
    assert not result.assessable
    assert (result.cycles, result.ops_used, result.budget_kind) == ((), 0, None)
    assert multihop_params(result) == {"accounts_in_case": 1}


def test_two_accounts_of_one_holder_are_still_a_star() -> None:
    one, two = case([Move("A", "X", LEG, 1)]), case([Move("A", "Y", LEG, 2)])
    second = two[0].model_copy(
        update={
            "statement_id": "STMT-0000AA-02",
            "account_no_hash": "f" * 64,
            "transactions": tuple(
                t.model_copy(
                    update={
                        "statement_id": "STMT-0000AA-02",
                        "account_no_hash": "f" * 64,
                        "ev_id": "ev:0000AA:T:p001:r001",
                    }
                )
                for t in two[0].transactions
            ),
        }
    )
    result = search_cycles([one[0], second])
    assert not result.assessable
    assert multihop_params(result) == {"accounts_in_case": 2}


# ---------------------------------------------------------------------------- T-CYC-03..05 (V1-V3)


def test_t_cyc_03_amounts_11_percent_apart_are_dropped() -> None:
    assert search_cycles(triangle(c=LEG * 89 // 100)).cycles == ()


def test_v1_boundary_exactly_1000_bp_kept_one_paisa_more_dropped() -> None:
    kept = search_cycles(triangle(c=9_000_000, a=10_000_000, b=10_000_000))
    assert [c.amount_spread_bp for c in kept.cycles] == [1000]
    assert search_cycles(triangle(c=8_999_999, a=10_000_000, b=10_000_000)).cycles == ()


def test_t_cyc_04_91_days_dropped_90_kept() -> None:
    assert [c.elapsed_days for c in search_cycles(triangle(days=(0, 45, 90))).cycles] == [90]
    assert search_cycles(triangle(days=(0, 45, 91))).cycles == ()


def test_t_cyc_05_out_of_order_dates_are_dropped() -> None:
    assert search_cycles(triangle(days=(10, 5, 20))).cycles == ()


def test_money_can_start_anywhere_on_the_cycle() -> None:
    # B pays C first, then C pays A, then A pays B: the cycle is rooted at A in the search
    # but the chain starts at B.
    found = search_cycles(triangle(days=(30, 1, 10))).cycles
    assert [c.party_keys for c in found] == [("B", "C", "A")]
    assert found[0].elapsed_days == 29


def test_v4_a_cycle_through_no_declared_party_is_dropped() -> None:
    others: dict[str, Role] = {"A": "OTHER", "B": "OTHER", "C": "OTHER"}
    moves = [Move("A", "B", LEG, 1), Move("B", "C", LEG, 2), Move("C", "A", LEG, 3)]
    assert search_cycles(case(moves, roles=others)).cycles == ()
    promoter: dict[str, Role] = {**others, "B": "PROMOTER"}
    assert len(search_cycles(case(moves, roles=promoter)).cycles) == 1


# ---------------------------------------------------------------------------- T-CYC-06 budgets


def _complete(n: int) -> list[tuple[str, str]]:
    return [(f"N{u:02d}", f"N{v:02d}") for u in range(n) for v in range(n) if u != v]


def test_t_cyc_06_ops_budget_truncates_identically_on_replay() -> None:
    first = find_cycles(_complete(8), max_ops=1000)
    assert first.budget_kind == BudgetKind.OPS and first.ops_used == 1000
    assert first == find_cycles(list(reversed(_complete(8))), max_ops=1000)
    assert 0 < len(first.cycles) < len(find_cycles(_complete(8)).cycles)


def test_cycles_budget_truncates() -> None:
    out = find_cycles(_complete(6), max_cycles=5)
    assert (out.budget_kind, len(out.cycles)) == (BudgetKind.CYCLES, 5)


def test_wall_time_stop_is_marked_not_reproducible() -> None:
    out = find_cycles(_complete(10), should_stop=lambda: True)
    assert (out.budget_kind, out.ops_used) == (BudgetKind.WALL_TIME, cycles.STOP_POLL_OPS)
    bundle, _ = build_scenario_b(1, include_related_statements=True)
    result = search_cycles(bundle.bank_statements, CycleLimits(max_ops=2))
    assert result.truncated and result.cycles == ()  # truncated: never read as clean
    assert truncation_params(result) == {
        "ops_used": 2,
        "cycles_found": 0,
        "budget_kind": "OPS",
        "reproducible": True,
    }


def test_a_truncated_search_still_returns_the_cycles_it_found() -> None:
    bundle, _ = build_scenario_b(1, include_related_statements=True)
    result = search_cycles(bundle.bank_statements, CycleLimits(max_cycles=1))
    assert result.budget_kind == BudgetKind.CYCLES
    assert len(result.cycles) == 1 and result.truncated


def test_validation_budget_is_counted_and_truncates() -> None:
    # One cycle with many parallel transfers per edge, none of which close within 90 days.
    moves = [Move("A", "B", LEG, d) for d in range(0, 300, 3)]
    moves += [Move("B", "C", LEG, 200), Move("C", "A", LEG, 399)]
    statements = case(moves)
    full = search_cycles(statements)
    assert full.cycles == () and not full.truncated
    search_ops = find_cycles(build_graph(statements).edges).ops_used
    assert search_ops < 10 < 100 < full.ops_used  # validation is counted
    cut = search_cycles(statements, CycleLimits(max_ops=50))  # enough to search, not to check
    assert (cut.budget_kind, cut.candidates_found, cut.cycles) == (BudgetKind.OPS, 1, ())


# ---------------------------------------------------------------------------- T-CYC-07 graph size


def test_t_cyc_07_oversized_graph_is_refused_before_any_search() -> None:
    bundle, _ = build_scenario_b(1, include_related_statements=True)
    for limits in (CycleLimits(max_nodes=2), CycleLimits(max_edges=2)):
        result = search_cycles(bundle.bank_statements, limits)
        assert (result.budget_kind, result.ops_used, result.cycles) == (
            BudgetKind.GRAPH_SIZE,
            0,
            (),
        )
        assert truncation_params(result) == {
            "ops_used": 0,
            "cycles_found": 0,
            "budget_kind": "GRAPH_SIZE",
            "reproducible": True,
        }


# ---------------------------------------------------------------------------- P-CYC-01 order


def _shuffled(statements: Sequence[BankStatement], rng: random.Random) -> list[BankStatement]:
    out = []
    for stmt in statements:
        rows = list(stmt.transactions)
        rng.shuffle(rows)
        out.append(stmt.model_copy(update={"transactions": tuple(rows)}))
    rng.shuffle(out)
    return out


def test_p_cyc_01_any_insertion_order_gives_the_same_result() -> None:
    bundle, _ = build_scenario_b(1, include_related_statements=True)
    busy = case(
        [
            Move("A", "B", LEG, 1),
            Move("B", "C", LEG, 2),
            Move("C", "A", LEG, 3),
            Move("A", "D", LEG, 4),
            Move("D", "A", LEG, 5),
            Move("B", "D", LEG, 6),
            Move("D", "C", LEG, 7),
            Move("C", "B", LEG, 8),
            Move("A", "B", LEG, 9),
        ]
    )
    for statements in (bundle.bank_statements, busy):
        expected = search_cycles(statements)
        assert expected.cycles
        rng = random.Random(7)
        for _ in range(50):
            assert search_cycles(_shuffled(statements, rng)) == expected


# ---------------------------------------------------------------------------- P-CYC-02 oracles


def _brute_force(edges: set[tuple[str, str]], max_len: int) -> set[tuple[str, ...]]:
    nodes = sorted({x for e in edges for x in e})
    found = set()
    for k in range(2, max_len + 1):
        for combo in itertools.permutations(nodes, k):
            if combo[0] == min(combo) and all(
                (combo[i], combo[(i + 1) % k]) in edges for i in range(k)
            ):
                found.add(combo)
    return found


def _random_edges(rng: random.Random, n: int, m: int) -> list[tuple[str, str]]:
    edges: set[tuple[str, str]] = set()
    while len(edges) < m:
        u, v = rng.randrange(n), rng.randrange(n)
        if u != v:
            edges.add((f"N{u:02d}", f"N{v:02d}"))
    out = sorted(edges)
    rng.shuffle(out)
    return out


def _rooted(cycle: Sequence[str]) -> tuple[str, ...]:
    k = list(cycle).index(min(cycle))
    return tuple(cycle[k:]) + tuple(cycle[:k])


def test_p_cyc_02_matches_brute_force_on_200_random_graphs() -> None:
    rng = random.Random(2026)
    for _ in range(200):
        edges = _random_edges(rng, 7, rng.randint(4, 20))
        out = find_cycles(edges, max_len=5)
        assert out.budget_kind is None
        assert len(out.cycles) == len(set(out.cycles))  # each cycle once
        assert set(out.cycles) == _brute_force(set(edges), 5)


def test_p_cyc_02_matches_networkx_on_larger_random_graphs() -> None:
    rng = random.Random(11)
    for _ in range(30):
        edges = _random_edges(rng, 30, 90)
        for max_len in (5, cycles.DEEP_MAX_LEN):
            graph = nx.DiGraph(edges)
            expected = {
                _rooted(c) for c in nx.simple_cycles(graph, length_bound=max_len) if len(c) >= 2
            }
            assert set(find_cycles(edges, max_len=max_len).cycles) == expected


def test_strongly_connected_prefilter_skips_acyclic_parts() -> None:
    dag = [(f"N{u:02d}", f"N{v:02d}") for u in range(12) for v in range(u + 1, 12)]
    assert find_cycles(dag) == cycles.SearchOutcome(cycles=(), ops_used=0, budget_kind=None)


# ---------------------------------------------------------------------------- graph


def test_a_transfer_seen_in_both_statements_is_one_observation() -> None:
    graph = build_graph(triangle())
    assert sorted(graph.edges) == [("A", "B"), ("B", "C"), ("C", "A")]
    for transfers in graph.edges.values():
        assert len(transfers) == 1
        assert transfers[0].debit_ev_id and transfers[0].credit_ev_id


def test_legs_link_within_3_days_and_not_beyond() -> None:
    linked = build_graph(case([Move("A", "B", LEG, 10, credit_day=13)], holders=["A", "B"]))
    assert [len(t) for t in linked.edges.values()] == [1]
    apart = build_graph(case([Move("A", "B", LEG, 10, credit_day=14)], holders=["A", "B"]))
    (transfers,) = apart.edges.values()
    assert [(t.debit_ev_id is None, t.credit_ev_id is None) for t in transfers] == [
        (False, True),
        (True, False),
    ]


def test_outside_party_legs_are_observed_once_from_the_holder_side() -> None:
    graph = build_graph(case([Move("X", "A", LEG, 1), Move("A", "X", LEG, 2)], holders=["A"]))
    assert {k: [t.ev_ids for t in v] for k, v in graph.edges.items()} == {
        ("A", "X"): [(graph.edges[("A", "X")][0].debit_ev_id,)],
        ("X", "A"): [(graph.edges[("X", "A")][0].credit_ev_id,)],
    }


def test_rows_without_a_counterparty_or_to_self_are_not_edges() -> None:
    statements = case([Move("A", "B", LEG, 1), Move("B", "A", LEG, 2)])
    blank = (
        statements[0]
        .transactions[0]
        .model_copy(update={"party_key": None, "ev_id": "ev:AAAAAA:T:p001:r900", "seq": 90})
    )
    own = (
        statements[0]
        .transactions[0]
        .model_copy(update={"party_key": "A", "ev_id": "ev:AAAAAA:T:p001:r901", "seq": 91})
    )
    stmt = statements[0].model_copy(
        update={"transactions": (*statements[0].transactions, blank, own)}
    )
    assert build_graph([stmt, statements[1]]).edges == build_graph(statements).edges


# ---------------------------------------------------------------------------- severity, evidence


def test_repeats_count_disjoint_trips() -> None:
    moves = []
    for start in (0, 100, 200):
        moves += [
            Move("A", "B", LEG, start),
            Move("B", "C", LEG, start + 5),
            Move("C", "A", LEG, start + 10),
        ]
    (found,) = search_cycles(case(moves)).cycles
    assert found.repeats == 3 and found.total_paise == 3 * LEG


def test_decision_q2_an_exact_cycle_is_critical_whatever_its_size() -> None:
    bundle, _ = build_scenario_b(1, include_related_statements=True)
    (planted,) = search_cycles(bundle.bank_statements).cycles
    assert cycle_severity(planted) == Severity.CRITICAL  # scenario B: grade caps at E
    (tiny,) = search_cycles(triangle(a=100, b=100, c=100)).cycles
    assert cycle_severity(tiny) == Severity.CRITICAL
    assert circular_trading_params(tiny)["match_level"] == "EXACT"


def test_decision_q2_a_possible_match_is_capped_at_medium() -> None:
    (found,) = search_cycles(triangle()).cycles
    assert cycle_severity(found, "POSSIBLE") == Severity.MEDIUM
    with pytest.raises(FinanceInputError):
        cycle_severity(found, "DIFFERENT")


def test_evidence_lists_the_chosen_hops_first_then_the_rest_up_to_the_cap() -> None:
    moves = [Move("A", "B", LEG, 1), Move("B", "C", LEG, 2), Move("C", "A", LEG, 3)]
    moves += [Move("A", "B", 7, d) for d in range(200, 260)]
    (found,) = search_cycles(case(moves)).cycles
    chosen = [e for t in found.chains[0] for e in t.ev_ids]
    evidence = found.ev_ids()
    assert list(evidence[:6]) == chosen
    assert len(evidence) == cycles.EV_IDS_CAP == len(set(evidence))
    assert all(":T:" in e for e in evidence)


def test_params_match_the_finding_contract() -> None:
    bundle, _ = build_scenario_b(1, include_related_statements=True)
    result = search_cycles(bundle.bank_statements)
    single = search_cycles(build_scenario_b(1, include_related_statements=False)[0].bank_statements)
    truncated = search_cycles(bundle.bank_statements, CycleLimits(max_ops=1))
    produced = {
        "CIRCULAR_TRADING": circular_trading_params(result.cycles[0]),
        "MULTIHOP_NOT_ASSESSABLE": multihop_params(single),
        "CYCLE_SEARCH_TRUNCATED": truncation_params(truncated),
    }
    for code, params in produced.items():
        assert params is not None
        required = FINDING_CODE_META[code].required_params
        assert set(params) == set(required)
        assert all(type(params[k]) is required[k] for k in required), code


# ---------------------------------------------------------------------------- limits


def test_default_limits_equal_config_app_yaml() -> None:
    config = yaml.safe_load((REPO_ROOT / "config" / "app.yaml").read_text(encoding="utf-8"))
    graph, recon = config["graph"], config["recon"]
    assert CycleLimits() == CycleLimits(
        max_len=graph["cycle_max_len"],
        max_ops=recon["cycle_max_ops"],
        max_cycles=recon["cycle_max_cycles"],
        max_nodes=recon["max_graph_nodes"],
        max_edges=recon["max_graph_edges"],
        window_days=graph["cycle_window_days"],
        amount_tolerance_bp=recon["round_trip_amount_tolerance_bp"],
    )
    assert graph["cycle_max_len_deep"] == cycles.DEEP_MAX_LEN
    assert recon["finding_ev_ids_cap"] == cycles.EV_IDS_CAP


@pytest.mark.parametrize(
    "bad",
    [
        {"max_len": 1},
        {"max_ops": 0},
        {"max_cycles": 0},
        {"window_days": -1},
        {"amount_tolerance_bp": 10_001},
        {"max_ops": True},
    ],
)
def test_bad_limits_are_rejected(bad: dict[str, int]) -> None:
    with pytest.raises(FinanceInputError):
        replace(CycleLimits(), **bad)


def test_deep_check_finds_a_six_cycle_the_default_does_not() -> None:
    ring = ["A", "B", "C", "D", "E", "F"]
    moves = [Move(ring[i], ring[(i + 1) % 6], LEG, i) for i in range(6)]
    assert search_cycles(case(moves)).cycles == ()
    deep = search_cycles(case(moves), CycleLimits(max_len=cycles.DEEP_MAX_LEN))
    assert ids(deep) == [tuple(ring)]


def test_self_loops_are_not_cycles() -> None:
    assert find_cycles([("N01", "N01"), ("N01", "N02"), ("N02", "N01")]).cycles == (("N01", "N02"),)


def test_a_used_transfer_is_skipped_and_an_unfinished_trip_is_not_a_repeat() -> None:
    moves = [Move("A", "B", LEG, 0), Move("A", "B", LEG, 1), Move("B", "C", LEG, 5)]
    moves += [Move("C", "A", LEG, 10), Move("C", "A", LEG, 11)]
    (found,) = search_cycles(case(moves)).cycles
    assert found.repeats == 1  # the second A -> B has no unused B -> C after it


def test_every_ops_budget_gives_the_full_answer_or_a_truncated_one() -> None:
    moves = [Move("A", "B", LEG, 0), Move("A", "B", LEG, 1), Move("B", "C", LEG, 5)]
    moves += [Move("C", "A", LEG, 10), Move("C", "A", LEG, 11)]
    statements = case(moves)
    full = search_cycles(statements)
    kinds = set()
    for max_ops in range(1, full.ops_used + 1):
        result = search_cycles(statements, CycleLimits(max_ops=max_ops))
        assert result == full or result.budget_kind == BudgetKind.OPS
        kinds.add(result.budget_kind)
    assert kinds == {BudgetKind.OPS, None}


# ---------------------------------------------------------------------------- decision 97


def _ring(
    cut_pct: int, *, pieces: int = 1, gap: int = 8, holders: Sequence[str] = "ABC"
) -> tuple[BankStatement, ...]:
    """3 lakh A -> B -> C -> A. Each company keeps ``cut_pct`` percent; the last hop comes in ``pieces``."""
    moves, day, sent = [], 30, 30_000_000
    for payer, payee in (("A", "B"), ("B", "C"), ("C", "A")):
        count = pieces if payee == "A" else 1
        moves += [Move(payer, payee, sent // count, day + i) for i in range(count)]
        sent, day = sent * (100 - cut_pct) // 100, day + gap
    return case(moves, holders=holders)


@pytest.mark.parametrize("pieces", [1, 5, 8])
@pytest.mark.parametrize("cut_pct", [8, 15, 20])
def test_a_circle_where_each_company_keeps_a_part_is_found_as_high(
    cut_pct: int, pieces: int
) -> None:
    (cycle,) = search_cycles(_ring(cut_pct, pieces=pieces)).cycles
    assert cycle.shrinks and cycle.party_keys[0] == "A" and cycle_severity(cycle) is Severity.HIGH
    assert len(cycle.chains[0][-1].parts) == (0 if pieces == 1 else pieces)


def test_a_shrinking_circle_has_limits() -> None:
    assert search_cycles(_ring(25)).cycles == ()  # more than a fifth is kept at a hop
    assert search_cycles(_ring(15, gap=16)).cycles == ()  # paid on after more than 15 days
    grows = case([Move("A", "B", LEG, 0), Move("B", "C", LEG * 5 // 4, 5), Move("C", "A", LEG, 9)])
    assert search_cycles(grows).cycles == ()  # money that grows on the way is not one trip


@pytest.mark.parametrize("pieces", [4, 5, 8])
def test_money_that_comes_back_in_many_pieces_stays_critical(pieces: int) -> None:
    (cycle,) = search_cycles(_ring(0, pieces=pieces)).cycles
    assert not cycle.shrinks and cycle_severity(cycle) is Severity.CRITICAL
    assert len(cycle.chains[0][-1].ev_ids) >= pieces


def test_nine_equal_pieces_are_found_through_eight_of_them_as_high() -> None:
    (cycle,) = search_cycles(_ring(0, pieces=9)).cycles
    assert cycle.shrinks and len(cycle.chains[0][-1].parts) == 8


def test_with_one_account_the_two_payments_are_named_but_a_usual_partner_is_not() -> None:
    (only,) = _ring(8, pieces=5, holders="A")
    (pair,) = find_pairs(only.transactions, frozenset({"A"}))
    assert pair.out.party_key == "B" and {t.party_key for t in pair.back} == {"C"}
    assert len(pair.back) == 5
    often = [Move("A", "B", LEG, d) for d in (0, 60, 120, 180)] + [Move("C", "A", LEG, 10)]
    (usual,) = case(often, holders="A")
    assert find_pairs(usual.transactions, frozenset({"A"})) == ()
