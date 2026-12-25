"""W2-SW-07: the real Fraud agent's findings, messages and re-check loop (T-FRA-20..34, T-LOOP-01).

All data is synthetic. Scenario runs go through the real graph and the real store (in-memory
SQLite); the detector rules go through ``plan`` (pure) and ``run`` with an in-memory reader and
writer that stand in for the orchestrator's re-check rounds (the graph has no re-check edge yet:
R-SW-04). Expected values are derived in the comments from the inputs, not copied from output.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any, cast

import pytest
from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c
from tests.finance import store_case as sc
from tests.orchestrator.conftest import FakeClock as GraphClock
from tests.orchestrator.conftest import seed_case_from_bundle
from tests.recon.test_cycles import _ring
from tests.store.conftest import FakeClock

from saakshya.agents.cash_flow import agent as cash_flow
from saakshya.agents.fraud import agent
from saakshya.contracts.agent_io import AgentContext, Budget
from saakshya.contracts.audit import AuditAction
from saakshya.contracts.enums import (
    AgentName,
    AgentStatus,
    BlockerClass,
    CaseStatus,
    FactBasis,
    MessageKind,
    ObjectionStatus,
    Severity,
)
from saakshya.contracts.findings import Finding
from saakshya.contracts.ids import make_ev_id, parse_ev_id
from saakshya.contracts.messages import AgentMessage
from saakshya.contracts.metrics import Metric
from saakshya.contracts.objections import Objection
from saakshya.contracts.parsed import BankStatement, GstReturn
from saakshya.contracts.review import objection_blocks_approval
from saakshya.contracts.transactions import Transaction
from saakshya.kernel.recon.cycles import CycleLimits
from saakshya.orchestrator import graph, policy_wiring
from saakshya.store import lifecycle
from saakshya.store.agent_writer import StoreAgentWriter
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.db import connect_and_migrate
from saakshya.store.repos import findings as findings_repo
from saakshya.store.repos import objections as objections_repo
from saakshya.store.repos.evidence import StoreEvidenceResolver

pytestmark = pytest.mark.unit
ME = AgentName.FRAUD
LAKH = 1_00_000 * 100  # Rs 1 lakh in paise


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


def _graph_run(conn: sqlite3.Connection, related: bool) -> tuple[str, Any]:
    # the real policy bundle, as the G2b replacement test gives it (tests/orchestrator/
    # test_g2b_gate.py): with it the graph registers the real Policy agent, and the real Challenger
    # turns B's HARD POL-FRD-001 failure and its CRITICAL cycle into open objections (T-FRA-21)
    clock = GraphClock()
    bundle, label = build_scenario_b(1, include_related_statements=related)
    case_id = seed_case_from_bundle(conn, clock, bundle)
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1",
        policy_bundle=policy_wiring.load_active_bundle(),
    )
    return case_id, label


def _fraud(conn: sqlite3.Connection, case_id: str) -> list[Finding]:
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    return [f for f in reader.findings() if f.agent == ME]


# ------------------------------------------------------------------------------ scenarios


def test_t_fra_20_scenario_b_exact_cycle_is_critical_through_the_graph(
    conn: sqlite3.Connection,
) -> None:
    case_id, label = _graph_run(conn, related=True)
    defect = label.planted_defects[0]
    found = {f.code: f for f in _fraud(conn, case_id)}
    # B has its quarterly GST return since W2-SW-13 (generator 0.4.0; before: one MISSING_FILING
    # over its three bank months): bank above GST. No POSSIBLE link between B and C, which each
    # have their own statement (known different parties)
    assert sorted(found) == ["CIRCULAR_TRADING", "GST_BANK_MISMATCH"]
    cycle = found["CIRCULAR_TRADING"]
    assert (cycle.severity, cycle.basis, cycle.status) == (
        Severity.CRITICAL,  # decision Q2: an EXACT cycle, whatever its size
        FactBasis.RISK_INDICATOR,
        ObjectionStatus.OPEN,
    )
    hop_ids = [e for edge in defect.cycle_edges for e in (edge.debit_ev_id, edge.credit_ev_id)]
    assert list(cycle.ev_ids) == hop_ids  # the transaction ids of every edge, in hop order
    assert set(cycle.ev_ids) == set(defect.ev_ids)
    assert all(parse_ev_id(e).kind == "T" for e in cycle.ev_ids)
    assert cycle.params["match_level"] == "EXACT" and cycle.params["cycle_len"] == 3
    # 29,002,022 against 23,600,000: 1863 bp, beyond 1000 but within 2 x 1000 (MEDIUM), one
    # level higher because the cycle's credit into A is in the window: HIGH
    mismatch = found["GST_BANK_MISMATCH"]
    assert (mismatch.severity, mismatch.basis, mismatch.status) == (
        Severity.HIGH,
        FactBasis.RISK_INDICATOR,
        ObjectionStatus.OPEN,
    )
    assert {k: mismatch.params[k] for k in ("period_label", "gst_paise", "bank_paise")} == {
        "period_label": "FY2025-26-Q1",
        "gst_paise": 23_600_000,
        "bank_paise": 29_002_022,
    }
    assert (mismatch.params["ratio_bp"], mismatch.params["direction"]) == (1863, "BANK_ABOVE_GST")


def _names_the_cycle(objection: Objection) -> bool:
    # the Challenger's objection codes are checklist ids, so the circular-trading link is in the
    # text: CHK_CRITICAL_FINDING names the finding code, CHK_POLICY_HARD names the rule id
    return (
        objection.code == "CHK_CRITICAL_FINDING" and "CIRCULAR_TRADING" in objection.summary
    ) or (objection.code == "CHK_POLICY_HARD" and "POL-FRD-001" in objection.summary)


def test_t_fra_21_scenario_b_case_ends_blocked(conn: sqlite3.Connection) -> None:
    case_id, _ = _graph_run(conn, related=True)
    objections = objections_repo.list_objections(conn, case_id, 1)
    blocking = [o for o in objections if objection_blocks_approval(o)]
    assert blocking, "scenario B must refuse APPROVE (E-DEC-002)"
    # every case is blocked today (no proposal, UNKNOWN facts), so "some blocking objection" alone
    # would pass with fraud detection off: the block must come from the cycle itself. Both the
    # critical-finding check and the HARD POL-FRD-001 failure are open, blocking, and carry the
    # transaction ids of the circular-trading finding
    tied = sorted((o for o in blocking if _names_the_cycle(o)), key=lambda o: o.code)
    codes = [o.code for o in tied]
    assert codes == ["CHK_CRITICAL_FINDING", "CHK_POLICY_HARD"], "no cycle objection"
    cycle = next(f for f in _fraud(conn, case_id) if f.code == "CIRCULAR_TRADING")
    for objection in tied:
        assert objection.status is ObjectionStatus.OPEN
        assert set(objection.ev_ids) == set(cycle.ev_ids)
        assert all(parse_ev_id(e).kind == "T" for e in objection.ev_ids)
    assert tied[1].blocker_class is BlockerClass.HARD  # the POL-FRD-001 failure


def test_t_fra_21b_single_account_variant_has_no_circular_trading_objection(
    conn: sqlite3.Connection,
) -> None:
    # negative control for T-FRA-21: the T-FRA-22 case (only A's statement) is blocked for other
    # reasons, but nothing in it objects to circular trading
    case_id, _ = _graph_run(conn, related=False)
    objections = objections_repo.list_objections(conn, case_id, 1)
    assert objections  # the case is still objected to (missing GST, inconclusive metrics)
    assert [o for o in objections if _names_the_cycle(o)] == []
    assert all("CIRCULAR_TRADING" not in o.summary for o in objections)


def test_t_fra_22_b_single_is_not_assessable_never_clean(conn: sqlite3.Connection) -> None:
    case_id, label = _graph_run(conn, related=False)
    assert label.expected_outcome == "MULTIHOP_NOT_ASSESSABLE"
    found = {f.code: f for f in _fraud(conn, case_id)}
    # with only A's statement in the case, B and C are two counterparty names, not known
    # account holders; their names are alike, so the report-only POSSIBLE link (LOW) is right
    assert sorted(found) == ["MISSING_FILING", "MULTIHOP_NOT_ASSESSABLE", "POSSIBLE_SAME_PARTY"]
    assert found["POSSIBLE_SAME_PARTY"].severity is Severity.LOW
    assert "CIRCULAR_TRADING" not in found
    multihop = found["MULTIHOP_NOT_ASSESSABLE"]
    assert (multihop.basis, multihop.params["accounts_in_case"]) == (FactBasis.MISSING, 1)


@pytest.mark.parametrize("builder", [build_scenario_a, build_scenario_c], ids=["A", "C"])
def test_t_fra_23_a_and_c_raise_the_single_account_limitation_and_three_low_possible_links(
    conn: sqlite3.Connection, builder: Any
) -> None:
    # One applicant statement; GST within tolerance (ratio 1.0169: 169 bp); no round-trip pair.
    # Generator 0.7.0 writes buyer names with planted variants (C uses A's schedule). The Fraud path
    # reports each near-spelling pair it does not merge as one LOW POSSIBLE_SAME_PARTY finding
    # citing the two credits: two pairs are spellings of one buyer (QUILLON truncated, ZORVEX
    # reordered against a typo) and one is the planted look-alike pair of two different buyers
    # (VELDORA TEXTILES and VELDORA TEXTURES). LOW: no checklist rule raises an objection on it.
    bundle, label = builder(1)
    out = agent.plan(
        agent.CaseInputs(tuple(bundle.bank_statements), tuple(bundle.gst_returns), frozenset()),
        bundle.case_id,
        1,
    )
    codes = [f.code for f in out.findings]
    assert sorted(codes) == ["MULTIHOP_NOT_ASSESSABLE"] + ["POSSIBLE_SAME_PARTY"] * 3
    txn_ev_ids = {t.ev_id for s in bundle.bank_statements for t in s.transactions}
    buyer_of = {b.ev_id: b.buyer_id for b in label.credit_buyers}
    same_buyer = 0
    for f in (f for f in out.findings if f.code == "POSSIBLE_SAME_PARTY"):
        assert f.severity == Severity.LOW
        assert f.basis == FactBasis.RISK_INDICATOR
        assert len(f.ev_ids) == 2 and set(f.ev_ids) <= txn_ev_ids  # traced to the two credits
        left, right = (buyer_of[e] for e in f.ev_ids)
        same_buyer += left == right
    assert same_buyer == 2  # the third link is the look-alike pair, reported, never merged
    assert out.messages == () and out.withdrawn == ()
    assert out.missing == ("MULTIHOP_NOT_ASSESSABLE",)


# ------------------------------------------------------------------------------ hand-built case

HOLDER = "SYN-PARTY-HAND-A"
DOC = "a1" * 32
ACCT = "b" * 64


NAMES = {"SYN-PARTY-P": "SHAKTI TEXTILES", "SYN-PARTY-Q": "MEHTA STEEL WORKS"}
"""Clearly different names: alike ones (SYN-PARTY-P, SYN-PARTY-Q) would be a POSSIBLE link."""


def _row(k: int, day: int, direction: str, party: str, amount: int) -> Transaction:
    return Transaction(
        ev_id=make_ev_id(DOC, "T", 1, k),
        statement_id="STMT-A1A1A1-01",
        account_holder_key=HOLDER,
        account_no_hash=ACCT,
        seq=k,
        txn_date=date(2026, 4, day),
        direction=cast(Any, direction),
        amount_paise=amount,
        narration=f"NEFT {NAMES[party]}",
        counterparty_raw=NAMES[party],
        party_key=party,
    )


ROUND_TRIP_ROWS = (
    _row(1, 2, "CR", "SYN-PARTY-P", 1 * LAKH),
    _row(2, 5, "DR", "SYN-PARTY-P", 1 * LAKH),
    _row(3, 10, "CR", "SYN-PARTY-P", 2 * LAKH),
    _row(4, 12, "DR", "SYN-PARTY-P", 2 * LAKH),
    _row(5, 20, "CR", "SYN-PARTY-Q", 10 * LAKH),
)
CREDITS_PAIRED = (ROUND_TRIP_ROWS[0].ev_id, ROUND_TRIP_ROWS[2].ev_id)


def _statement(rows: tuple[Transaction, ...] = ROUND_TRIP_ROWS) -> BankStatement:
    return BankStatement(
        statement_id="STMT-A1A1A1-01",
        doc_ev_id=make_ev_id(DOC, "P", 1, 0),
        account_holder_key=HOLDER,
        account_no_hash=ACCT,
        holder_role="APPLICANT",
        account_type="CURRENT",
        period_start=date(2026, 4, 1),
        period_end=date(2026, 4, 30),
        transactions=rows,
    )


def _gst(taxable: int = 5 * LAKH) -> GstReturn:
    return sc.gst_return().model_copy(update={"taxable_outward_paise": taxable})


def _inputs(*, rows: tuple[Transaction, ...] = ROUND_TRIP_ROWS, **kw: Any) -> agent.CaseInputs:
    return agent.CaseInputs((_statement(rows),), (_gst(),), frozenset(), **kw)


def test_t_fra_24_round_trip_raises_the_mismatch_and_asks_for_a_recheck() -> None:
    built = agent.plan(_inputs(), "CASE-HAND-01", 1)
    found = {f.code: f for f in built.findings}
    assert sorted(found) == ["GST_BANK_MISMATCH", "MULTIHOP_NOT_ASSESSABLE", "ROUND_TRIPPING"]
    trip = found["ROUND_TRIPPING"]
    # 2 pairs with P; paired credits 3 lakh of 13 lakh turnover = 2307.69 -> 2308 bp >= 1500: HIGH
    assert (trip.severity, trip.params["pair_count"], trip.params["share_of_turnover_bp"]) == (
        Severity.HIGH,
        2,
        2308,
    )
    assert trip.params["total_paise"] == 3 * LAKH and trip.params["match_level"] == "EXACT"
    mismatch = found["GST_BANK_MISMATCH"]
    # bank 13 lakh against GST 5 lakh: 8/13 = 6153.85 -> 6154 bp, beyond 2 x 1000 bp: HIGH, and
    # one level higher because the window's credits include the round-trip ones: CRITICAL
    assert (mismatch.severity, mismatch.params["ratio_bp"], mismatch.params["direction"]) == (
        Severity.CRITICAL,
        6154,
        "BANK_ABOVE_GST",
    )
    assert (mismatch.params["gst_paise"], mismatch.params["bank_paise"]) == (5 * LAKH, 13 * LAKH)
    (message,) = built.messages
    assert (message.kind, message.to, message.code) == (
        MessageKind.REQUEST_RECHECK,
        AgentName.CASH_FLOW,
        "RECHECK_INFLOW_EXCLUDING",
    )
    assert message.ev_ids == tuple(sorted(CREDITS_PAIRED))
    assert message.run_id == "RUN-CASE-HAND-01-0001"


def test_t_fra_25_flagged_money_is_rechecked_even_when_the_bank_matches_gst() -> None:
    within = agent.plan(
        agent.CaseInputs((_statement(),), (_gst(13 * LAKH),), frozenset()), "CASE-HAND-01", 1
    )
    assert "GST_BANK_MISMATCH" not in {f.code for f in within.findings}
    (message,) = within.messages  # decision 96: money that only went round is no sale
    assert message.kind is MessageKind.REQUEST_RECHECK and "GST" not in message.text


def test_t_fra_26_unit_anomaly_replaces_the_mismatch() -> None:
    # bank 123,457 against GST 1,235: 99.96x, within 5 % of 100: a unit slip, not fraud
    inputs = agent.CaseInputs(
        (sc.statement(),),
        (sc.gst_return().model_copy(update={"taxable_outward_paise": 1_235}),),
        frozenset(),
    )
    found = {f.code: f for f in agent.plan(inputs, sc.CASE_ID, 1).findings}
    assert "GST_BANK_MISMATCH" not in found
    anomaly = found["UNIT_ANOMALY"]
    assert (anomaly.severity, anomaly.basis, anomaly.params["suspected_factor"]) == (
        Severity.LOW,
        FactBasis.CONTRADICTION,
        100,
    )
    assert anomaly.params["ratio_bp"] == 999_652  # 123,457 / 1,235 = 99.9652 -> 999,652 bp


def test_t_fra_27_truncated_cycle_search_is_reported_never_clean() -> None:
    bundle, _ = build_scenario_b(1, include_related_statements=True)
    cfg = agent.FraudConfig(cycle_limits=CycleLimits(max_ops=2))
    built = agent.plan(
        agent.CaseInputs(tuple(bundle.bank_statements), (), frozenset()), bundle.case_id, 1, cfg
    )
    found = {f.code: f for f in built.findings}
    assert "CIRCULAR_TRADING" not in found
    truncated = found["CYCLE_SEARCH_TRUNCATED"]
    assert (truncated.basis, truncated.params["budget_kind"], truncated.params["ops_used"]) == (
        FactBasis.MISSING,
        "OPS",
        2,
    )
    assert "CYCLE_SEARCH_TRUNCATED" in built.missing


# ------------------------------------------------------------------------------ integrity summary


def _intake_finding(code: str, fid: str, status: ObjectionStatus = ObjectionStatus.OPEN) -> Finding:
    return Finding(
        finding_id=fid,
        code=code,
        severity=Severity.HIGH,
        basis=FactBasis.RISK_INDICATOR,
        agent=AgentName.INTAKE,
        run_no=1,
        summary="synthetic scan signal",
        params={"signal_kind": "WHITE_TEXT", "signal_count": 2},
        ev_ids=(make_ev_id(DOC, "S", 1, 1),),
        status=status,
    )


def test_t_fra_28_intake_integrity_findings_are_passed_through_by_id_not_re_detected() -> None:
    hidden = _intake_finding("HIDDEN_TEXT", "FND-INTAKE-0001")
    withdrawn = _intake_finding("TAMPER_METADATA", "FND-INTAKE-0002", ObjectionStatus.SUPERSEDED)
    built = agent.plan(_inputs(findings=(hidden, withdrawn)), "CASE-HAND-01", 1)
    summary = [m for m in built.messages if m.code == "INTEGRITY_SUMMARY"]
    assert len(summary) == 1
    (message,) = summary
    assert (message.to, message.kind, message.severity) == (
        AgentName.CHALLENGER,
        MessageKind.FINDING,
        Severity.HIGH,
    )
    assert "FND-INTAKE-0001" in message.text and "FND-INTAKE-0002" not in message.text
    assert message.ev_ids == hidden.ev_ids
    assert not {f.code for f in built.findings} & agent.INTEGRITY_CODES  # never re-detected


# ------------------------------------------------------------------------------ re-check loop


@dataclass
class FakeStore:
    """The orchestrator's re-check rounds without the graph: the reader sees what was written."""

    statements: tuple[BankStatement, ...]
    gst: tuple[GstReturn, ...]
    findings: dict[str, Finding] = field(default_factory=dict)
    messages: dict[str, AgentMessage] = field(default_factory=dict)
    metrics: dict[str, Metric] = field(default_factory=dict)
    calls: list[str] = field(default_factory=list)

    # reader
    def bank_statements(self) -> tuple[BankStatement, ...]:
        return self.statements

    def gst_returns(self) -> tuple[GstReturn, ...]:
        return self.gst

    def kyc_packs(self) -> tuple[()]:
        return ()

    def findings_view(self) -> tuple[Finding, ...]:
        return tuple(f for f in self.findings.values() if f.status != ObjectionStatus.SUPERSEDED)

    # writer
    def write_message(self, message: AgentMessage) -> None:
        self.calls.append(f"message:{message.code}")
        self.messages.setdefault(message.msg_id, message)

    def write_finding(self, finding: Finding) -> None:
        self.calls.append(f"finding:{finding.code}:{finding.status.value}")
        self.findings[finding.finding_id] = finding

    def write_metric(self, metric: Metric) -> None:
        self.calls.append(f"metric:{metric.code}")
        self.metrics[metric.metric_id] = metric


class _Reader:
    def __init__(self, store: FakeStore) -> None:
        self.store = store

    def __getattr__(self, name: str) -> Any:
        return getattr(self.store, name)

    def findings(self) -> tuple[Finding, ...]:
        return self.store.findings_view()

    def metrics(self) -> tuple[Metric, ...]:  # Fraud reads TOTAL_INFLOW_ADJ back (recon 8.6)
        return tuple(self.store.metrics.values())


def _answer(excluded: tuple[str, ...], rows: tuple[Transaction, ...] = ROUND_TRIP_ROWS) -> Metric:
    """Cash-Flow's ``TOTAL_INFLOW_ADJ`` answering a re-check that leaves out ``excluded``."""
    inputs = cash_flow.CaseInputs((_statement(rows),), (), frozenset(), ())
    refs = {
        cash_flow.RECHECK_MESSAGE_ID_KEY: "MSG-1",
        cash_flow.RECHECK_EV_IDS_KEY: ",".join(excluded),
    }
    built = cash_flow.plan(inputs, sc.CASE_ID, 1, recheck=cash_flow.read_recheck(refs))
    (metric,) = [m for m in built.metrics if m.code == "TOTAL_INFLOW_ADJ"]
    return metric


def _round(store: FakeStore) -> Any:
    ctx = AgentContext(
        case=cast(Any, _Reader(store)),
        out=cast(Any, store),
        clock=FakeClock(),
        budget=Budget(max_tokens=0, max_llm_calls=0, max_wall_s=60),
        llm=cast(Any, sc.ExplodingLLM()),
        resolver=cast(Any, None),
        formulas=cast(Any, None),
        policy=cast(Any, None),
    )
    return agent.run(ctx, sc.agent_input(ME))


def test_t_loop_01_resends_the_same_request_while_unanswered_and_never_after_an_answer() -> None:
    """Hardening 44 (decision 77, ruling A): while Cash-Flow has not answered, every round sends the
    same request again (one message in the store); once it has answered, never again. The bound
    on re-routes is the orchestrator's cap of 2 (`loop.may_reroute`)."""
    store = FakeStore((_statement(),), (_gst(),))
    sent: list[AgentMessage] = []
    for _ in range(10):  # a fake orchestrator that re-routes every time, ignoring its cap
        out = _round(store)  # and Cash-Flow never answers
        assert out.status is AgentStatus.INCONCLUSIVE, out.errors
        sent.extend(m for m in out.messages if m.kind is MessageKind.REQUEST_RECHECK)
    assert len(sent) == 10 and len({m.model_dump_json() for m in sent}) == 1  # the same one
    assert len(store.messages) == 1  # the store keeps one
    assert store.calls[-1] == "metric:BANK_TO_GST_RATIO"  # the ratio is written last
    (ask,) = sent[:1]
    answer = _answer(ask.ev_ids)
    store.metrics[answer.metric_id] = answer  # Cash-Flow answers once
    for _ in range(10):
        out = _round(store)
        assert not [m for m in out.messages if m.kind is MessageKind.REQUEST_RECHECK]
    assert len(store.messages) == 1


def test_t_fra_29_a_strictly_larger_flagged_set_asks_again() -> None:
    store = FakeStore((_statement(),), (_gst(),))
    first = _round(store).messages
    more: tuple[Transaction, ...] = (
        *ROUND_TRIP_ROWS,
        _row(6, 22, "CR", "SYN-PARTY-P", 4 * LAKH),
        _row(7, 24, "DR", "SYN-PARTY-P", 4 * LAKH),
    )
    store.statements = (_statement(more),)
    second = [m for m in _round(store).messages if m.kind is MessageKind.REQUEST_RECHECK]
    (old,) = [m for m in first if m.kind is MessageKind.REQUEST_RECHECK]
    (new,) = second
    assert set(new.ev_ids) > set(old.ev_ids) and new.msg_id != old.msg_id
    # Hardening 44 (ruling A): unanswered, a third identical round sends the same request again;
    # once Cash-Flow has answered the larger set, a further identical round asks nothing
    (again,) = [m for m in _round(store).messages if m.kind is MessageKind.REQUEST_RECHECK]
    assert again == new
    answer = _answer(new.ev_ids, more)
    store.metrics[answer.metric_id] = answer
    assert not [m for m in _round(store).messages if m.kind is MessageKind.REQUEST_RECHECK]


def test_t_fra_30_a_withdrawn_finding_is_superseded_with_the_same_id() -> None:
    store = FakeStore((_statement(),), (_gst(),))
    _round(store)
    trip = next(f for f in store.findings.values() if f.code == "ROUND_TRIPPING")
    store.statements = (_statement(ROUND_TRIP_ROWS[4:]),)  # the pairs are gone this round
    out = _round(store)
    stored = store.findings[trip.finding_id]
    assert stored.status is ObjectionStatus.SUPERSEDED
    assert stored == trip.model_copy(update={"status": ObjectionStatus.SUPERSEDED})
    assert stored in out.findings
    assert "ROUND_TRIPPING" not in {f.code for f in store.findings_view()}


def test_t_fra_31_superseded_through_the_real_store(conn: sqlite3.Connection) -> None:
    clock = FakeClock()
    sc.seed(
        conn, clock, statements=(sc.statement(),), gst=(sc.gst_return(),), statement_evidence=True
    )
    lifecycle.start_run(conn, clock, sc.CASE_ID, request_id="req-1")
    lifecycle.begin_run(conn, clock, sc.CASE_ID, 1, policy_hash="a" * 64, request_id="req-1")
    resolver = StoreEvidenceResolver(conn)
    writer = StoreAgentWriter(conn, clock, resolver, case_id=sc.CASE_ID, run_no=1, agent=ME)
    stale = Finding(
        finding_id="FND-EARLIER-ROUND-01",
        code="ROUND_TRIPPING",
        severity=Severity.MEDIUM,
        basis=FactBasis.RISK_INDICATOR,
        agent=ME,
        run_no=1,
        summary="raised by an earlier round",
        params={
            "party_key": "SYN-PARTY-P",
            "pair_count": 2,
            "total_paise": 2,
            "share_of_turnover_bp": 0,
            "window_days": 30,
            "match_level": "EXACT",
        },
        ev_ids=(make_ev_id(sc.DOC_SHA, "T", 1, 1),),
    )
    writer.write_finding(stale)
    out = agent.run(sc.context(conn, clock, ME), sc.agent_input(ME))
    assert out.status is AgentStatus.INCONCLUSIVE, out.errors
    (raw,) = [
        f
        for f in findings_repo.list_findings(conn, sc.CASE_ID, 1)
        if f.finding_id == stale.finding_id
    ]
    assert raw == stale.model_copy(update={"status": ObjectionStatus.SUPERSEDED})
    reader = StoreCaseReader(conn, case_id=sc.CASE_ID, run_no=1)
    assert stale.finding_id not in {f.finding_id for f in reader.findings()}
    replaced = conn.execute(
        "SELECT COUNT(*) FROM audit_log WHERE action = ?", (AuditAction.RECORD_REPLACED.value,)
    ).fetchone()[0]
    assert replaced == 1


def test_t_fra_32_a_write_failure_after_messages_and_findings_leaves_no_ratio() -> None:
    store = FakeStore((_statement(),), (_gst(),))

    def broken(metric: Metric) -> None:
        raise sqlite3.OperationalError("database is locked")

    failing = replace(store)
    failing.write_metric = broken  # type: ignore[method-assign]
    out = _round(failing)
    assert out.status is AgentStatus.FAILED
    assert [(e.code, e.retryable) for e in out.errors] == [("STORE_WRITE", True)]
    assert failing.metrics == {} and out.metrics == () and out.findings == ()
    retry = _round(store)  # the retry writes the same ids, now with the ratio last
    assert (
        retry.status is AgentStatus.INCONCLUSIVE and store.calls[-1] == "metric:BANK_TO_GST_RATIO"
    )


def test_t_fra_33_every_finding_is_contract_valid_and_cites_transactions() -> None:
    bundle, _ = build_scenario_b(1, include_related_statements=True)
    for built in (
        agent.plan(_inputs(), "CASE-HAND-01", 1),
        agent.plan(
            agent.CaseInputs(tuple(bundle.bank_statements), (), frozenset()), bundle.case_id, 1
        ),
    ):
        for finding in built.findings:
            assert Finding.model_validate_json(finding.model_dump_json()) == finding
            if finding.basis is FactBasis.RISK_INDICATOR:
                assert any(parse_ev_id(e).kind == "T" for e in finding.ev_ids), finding.code
            assert finding.agent is ME and finding.run_no == 1


def test_t_fra_34_finding_ids_are_deterministic_and_input_order_free() -> None:
    first = agent.plan(_inputs(), "CASE-HAND-01", 1)
    rows = tuple(reversed(ROUND_TRIP_ROWS))
    statement = _statement().model_copy(update={"transactions": rows})
    again = agent.plan(agent.CaseInputs((statement,), (_gst(),), frozenset()), "CASE-HAND-01", 1)
    assert again == first
    assert len({f.finding_id for f in first.findings}) == len(first.findings)


def test_t_fra_35_a_failing_fraud_agent_fails_the_run_never_a_silent_pass(
    conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*_args: object, **_kwargs: object) -> object:
        raise RuntimeError("bug")

    monkeypatch.setattr(agent, "search_cycles", boom)
    clock = GraphClock()
    bundle, _ = build_scenario_b(1, include_related_statements=True)
    case_id = seed_case_from_bundle(conn, clock, bundle)
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    state = graph.run_once(
        conn, clock, case_id=case_id, run_no=1, run_id=f"RUN-{case_id}-0001", correlation_id="c"
    )
    assert state.status is CaseStatus.AGENT_FAILED
    assert _fraud(conn, case_id) == []  # nothing half-written
    codes = [o.code for o in objections_repo.list_objections(conn, case_id, 1)]
    assert "AGENT_FAILED" in codes


def test_every_piece_of_money_that_came_back_is_left_out_of_the_recount() -> None:
    statements = _ring(0, pieces=5)
    built = agent.plan(agent.CaseInputs(statements, (), frozenset()), "CASE-HAND-01", 1)
    (circle,) = [f for f in built.findings if f.code == "CIRCULAR_TRADING"]
    assert circle.severity is Severity.CRITICAL
    applicant = next(s for s in statements if s.holder_role == "APPLICANT")
    credits = {t.ev_id for t in applicant.transactions if t.direction == "CR"}
    assert len(credits) == 5 and credits <= set(circle.ev_ids)
    bank = agent.applicant_bank(statements, frozenset())
    assert agent._flagged_credits(bank, None, agent.search_cycles(statements)) == credits


def test_a_circle_that_shrinks_is_high_and_says_so() -> None:
    built = agent.plan(agent.CaseInputs(_ring(10), (), frozenset()), "CASE-HAND-01", 1)
    (circle,) = [f for f in built.findings if f.code == "CIRCULAR_TRADING"]
    assert circle.severity is Severity.HIGH
    assert "Each party kept a part of it." in circle.summary


def test_one_account_names_the_pair_to_ask_about_and_accuses_nobody() -> None:
    built = agent.plan(agent.CaseInputs(_ring(8, holders="A"), (), frozenset()), "CASE-HAND-01", 1)
    (limit,) = [f for f in built.findings if f.code == "MULTIHOP_NOT_ASSESSABLE"]
    assert limit.severity is Severity.MEDIUM and len(limit.ev_ids) == 2
    assert "Ask for the bank statements of both." in limit.summary
    assert "CIRCULAR_TRADING" not in {f.code for f in built.findings}
