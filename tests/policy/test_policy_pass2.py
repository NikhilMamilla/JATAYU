"""T-PAG-10..: Policy pass 2 (PROPOSAL-stage rules), policy findings and the exceptions list,
against the real in-memory store with synthetic scenario A.

Expected outcomes are worked out by hand from the shipped SYNTHETIC policy v1:
- POL-AMT-001: proposed amount at most 500,000,000 paise (Rs 5,000,000);
- POL-TEN-001: proposed tenure at most 60 months;
- POL-DSCR-001: DSCR_PROFORMA at least 1.25 (HARD, UNKNOWN blocks like FAIL).
A proposal exists in the run, so the agent runs pass 2: only those three rules, never the 11 of
pass 1.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from tests.orchestrator.conftest import FakeClock
from tests.policy.test_policy_agent import RUN_NO, _bundle, _setup, _stored

from saakshya.agents.policy import agent as policy_agent
from saakshya.agents.structuring.contract_adapter import build_proposal
from saakshya.contracts.agent_io import AgentContext, AgentInput
from saakshya.contracts.enums import AgentName, AgentStatus, MetricStatus, ObjectionStatus
from saakshya.contracts.metrics import Metric
from saakshya.contracts.period import Period
from saakshya.contracts.proposal import BindingConstraint
from saakshya.contracts.risk import RiskGrade
from saakshya.store import db, lifecycle
from saakshya.store.agent_writer import StoreAgentWriter
from saakshya.store.db import connect_and_migrate
from saakshya.store.repos import findings as findings_repo
from saakshya.store.repos import metrics
from saakshya.store.repos.evidence import StoreEvidenceResolver

pytestmark = pytest.mark.unit

PASS2_RULES = ("POL-AMT-001", "POL-TEN-001", "POL-DSCR-001")


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


def _write_proposal(
    conn: sqlite3.Connection,
    clock: FakeClock,
    inp: AgentInput,
    *,
    amount: int,
    tenure: int = 36,
    binding: BindingConstraint = "REQUESTED",
    sanctionable: bool = True,
) -> None:
    proposal = build_proposal(
        case_id=inp.case_id,
        run_no=RUN_NO,
        amount_paise=amount,
        tenure_months=tenure,
        emi_paise=0 if amount == 0 else 6_000_000,
        rate_bps=1100,
        binding_constraint=binding,
        risk_grade=RiskGrade.A,
        sanctionable=sanctionable,
        rounding_unit_paise=1_000_000,
    )
    writer = StoreAgentWriter(
        conn,
        clock,
        StoreEvidenceResolver(conn),
        case_id=inp.case_id,
        run_no=RUN_NO,
        agent=AgentName.STRUCTURING,
    )
    writer.write_proposal(proposal)


def _write_proforma(
    conn: sqlite3.Connection, clock: FakeClock, inp: AgentInput, ev: str, value: str
) -> None:
    period = Period(kind="FY", start="2025-04-01", end="2026-03-31", label="FY2025-26")
    metric = Metric(
        metric_id="METRIC-PAG-PF",
        code="DSCR_PROFORMA",
        value=Decimal(value),
        unit="RATIO",
        formula_id="DSCR_PROFORMA",
        formula_version=1,
        input_ev_ids=(ev,),
        period=period,
        status=MetricStatus.OK,
        agent=AgentName.STRUCTURING,
        run_no=RUN_NO,
    )
    with db.transaction(conn):
        metrics.insert_metric(conn, inp.case_id, metric, at=clock.now())


def _events(conn: sqlite3.Connection, action: str) -> list[str | None]:
    rows = conn.execute("SELECT subject_ref FROM audit_log WHERE action = ?", (action,)).fetchall()
    return [r[0] for r in rows]


def _pass1_then_proposal(
    conn: sqlite3.Connection, clock: FakeClock, *, amount: int = 200_000_000, **kw: Any
) -> tuple[AgentContext, AgentInput, Any]:
    ctx, inp, bundle = _setup(conn, clock)
    lifecycle.start_run(conn, clock, inp.case_id, request_id="REQ-PAG-START")
    lifecycle.begin_run(
        conn, clock, inp.case_id, RUN_NO, policy_hash="H" * 64, request_id="REQ-PAG-BEGIN"
    )  # replace paths need a RUNNING run, as in production
    policy_agent.make_run(_bundle())(ctx, inp)  # pass 1: no proposal yet
    _write_proposal(conn, clock, inp, amount=amount, **kw)
    return ctx, inp, bundle


def test_t_pag_10_pass_2_judges_only_the_three_proposal_rules_and_keeps_pass_1(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    ctx, inp, bundle = _pass1_then_proposal(conn, clock)
    before = _stored(conn, inp.case_id)
    assert len(before) == 11
    ev = bundle.bank_statements[0].transactions[0].ev_id
    _write_proforma(conn, clock, inp, ev, "1.4315")  # DSCR_PROFORMA 1.4315 is at least 1.25

    out = policy_agent.make_run(_bundle())(ctx, inp)

    assert out.status is AgentStatus.OK and out.errors == () and out.llm_calls == ()
    assert out.missing == ()  # pass 2 has nothing left to do
    after = _stored(conn, inp.case_id)
    assert len(after) == 14  # 11 from pass 1 plus the 3 PROPOSAL rules
    for rule in PASS2_RULES:
        assert after[rule][0] == "PASS", rule
    assert after["POL-AMT-001"][1] == "200000000"
    assert after["POL-TEN-001"][1] == "36"
    assert after["POL-DSCR-001"][1] == "1.4315"
    assert {k: v for k, v in after.items() if k not in PASS2_RULES} == before  # pass 1 untouched
    assert _events(conn, "POLICY_RESULTS_REPLACED") == []  # nothing was rewritten


def test_t_pag_11_missing_dscr_proforma_is_unknown_and_blocks(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    ctx, inp, _ = _pass1_then_proposal(conn, clock)  # no DSCR_PROFORMA metric written
    out = policy_agent.make_run(_bundle())(ctx, inp)
    assert _stored(conn, inp.case_id)["POL-DSCR-001"][0] == "UNKNOWN"  # HARD UNKNOWN blocks
    unknown = [f for f in out.findings if f.code == "POLICY_UNKNOWN_FACT"]
    assert [f.params["rule_id"] for f in unknown] == ["POL-DSCR-001"]
    assert unknown[0].params["fact_code"] == "DSCR_PROFORMA"
    assert unknown[0].severity.value == "CRITICAL"  # the rule's own severity_on_fail


def test_t_pag_12_amount_over_the_cap_is_a_hard_fail_finding(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    ctx, inp, bundle = _pass1_then_proposal(conn, clock, amount=500_000_001)  # one paisa over
    ev = bundle.bank_statements[0].transactions[0].ev_id
    _write_proforma(conn, clock, inp, ev, "1.4315")
    out = policy_agent.make_run(_bundle())(ctx, inp)
    assert _stored(conn, inp.case_id)["POL-AMT-001"] == ("FAIL", "500000001")
    fails = [f for f in out.findings if f.code == "POLICY_HARD_FAIL"]
    assert [f.params["rule_id"] for f in fails] == ["POL-AMT-001"]
    assert fails[0].params["clause_ref"] == "POL-4.1"
    assert fails[0].severity.value == "CRITICAL"
    # a proposal has no evidence id of its own: the contract wants MISSING plus a reason
    assert fails[0].basis.value == "MISSING" and "no_txn_reason" in fails[0].params
    boundary = _write_and_run_amount(conn, clock, inp, 500_000_000)
    assert boundary["POL-AMT-001"][0] == "PASS"  # exactly the cap passes


def _write_and_run_amount(
    conn: sqlite3.Connection, clock: FakeClock, inp: AgentInput, amount: int
) -> dict[str, tuple[str, str]]:
    _write_proposal(conn, clock, inp, amount=amount)
    ctx, _, _ = _setup_ctx(conn, clock, inp)
    policy_agent.make_run(_bundle())(ctx, inp)
    return _stored(conn, inp.case_id)


def _setup_ctx(
    conn: sqlite3.Connection, clock: FakeClock, inp: AgentInput
) -> tuple[AgentContext, AgentInput, None]:
    """A fresh Policy context on the already-seeded case."""
    from dataclasses import replace

    from saakshya.store.case_reader import StoreCaseReader

    resolver = StoreEvidenceResolver(conn)
    ctx, _, _ = _fresh_ctx_template(conn, clock)
    ctx = replace(
        ctx,
        case=StoreCaseReader(conn, case_id=inp.case_id, run_no=RUN_NO),
        out=StoreAgentWriter(
            conn, clock, resolver, case_id=inp.case_id, run_no=RUN_NO, agent=AgentName.POLICY
        ),
    )
    return ctx, inp, None


def _fresh_ctx_template(
    conn: sqlite3.Connection, clock: FakeClock
) -> tuple[AgentContext, AgentInput, Any]:
    other = connect_and_migrate(":memory:")
    try:
        return _setup(other, clock)
    finally:
        other.close()


def test_t_pag_13_tenure_over_the_cap_fails_and_boundary_passes(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    ctx, inp, _ = _pass1_then_proposal(conn, clock, tenure=61)
    policy_agent.make_run(_bundle())(ctx, inp)
    assert _stored(conn, inp.case_id)["POL-TEN-001"] == ("FAIL", "61")
    _write_proposal(conn, clock, inp, amount=200_000_000, tenure=60)  # replaces the proposal
    policy_agent.make_run(_bundle())(ctx, inp)
    assert _stored(conn, inp.case_id)["POL-TEN-001"] == ("PASS", "60")


def test_t_pag_14_changed_proposal_replaces_one_row_per_rule_and_audits_it(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    ctx, inp, bundle = _pass1_then_proposal(conn, clock, amount=600_000_000)  # over the cap
    ev = bundle.bank_statements[0].transactions[0].ev_id
    _write_proforma(conn, clock, inp, ev, "1.4315")
    first = policy_agent.make_run(_bundle())(ctx, inp)
    assert _stored(conn, inp.case_id)["POL-AMT-001"][0] == "FAIL"
    assert [f.code for f in first.findings] == ["POLICY_HARD_FAIL"]

    _write_proposal(conn, clock, inp, amount=300_000_000)  # a Challenger round changed it
    second = policy_agent.make_run(_bundle())(ctx, inp)

    stored = _stored(conn, inp.case_id)
    assert len(stored) == 14  # still one row per rule
    assert stored["POL-AMT-001"] == ("PASS", "300000000")  # the latest pass 2 wins
    assert second.findings == ()  # nothing failed this time
    # NOTE: the store audits every re-written policy row, identical or not (it does not compare
    # content, contrary to its docstring; flagged to Nikhil), so all three rules are logged.
    assert sorted(_events(conn, "POLICY_RESULTS_REPLACED")) == sorted(PASS2_RULES)
    # CaseReader.findings() hides SUPERSEDED findings (W2-NK-02), so the stale row is read from the
    # raw listing, the way the store's own tests do
    raw = findings_repo.list_findings(conn, inp.case_id, inp.run_no)
    old = next(f for f in raw if f.params.get("rule_id") == "POL-AMT-001")
    assert old.status is ObjectionStatus.SUPERSEDED  # the stale finding no longer stands
    # and the reader's current view no longer shows it (the rule passes now, so nothing replaces it)
    assert all(f.params.get("rule_id") != "POL-AMT-001" for f in ctx.case.findings())


def test_t_pag_15_same_pass_twice_changes_nothing_stored(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    ctx, inp, bundle = _pass1_then_proposal(conn, clock, amount=600_000_000)
    ev = bundle.bank_statements[0].transactions[0].ev_id
    _write_proforma(conn, clock, inp, ev, "1.4315")
    first = policy_agent.make_run(_bundle())(ctx, inp)
    rows_before = _stored(conn, inp.case_id)
    findings_before = ctx.case.findings()
    second = policy_agent.make_run(_bundle())(ctx, inp)
    assert second.findings == first.findings  # same ids, same content: a deterministic agent
    assert _stored(conn, inp.case_id) == rows_before  # same rows
    assert ctx.case.findings() == findings_before  # no duplicate, no change


def test_t_pag_16_no_feasible_structure_blocks_and_raises_the_finding(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    ctx, inp, _ = _pass1_then_proposal(
        conn, clock, amount=0, binding="NONE_FEASIBLE", sanctionable=False
    )
    out = policy_agent.make_run(_bundle())(ctx, inp)
    stored = _stored(conn, inp.case_id)
    assert stored["POL-AMT-001"] == ("PASS", "0")  # zero is within the cap
    assert stored["POL-DSCR-001"][0] == "UNKNOWN"  # no pro-forma DSCR: HARD UNKNOWN blocks
    codes = sorted(f.code for f in out.findings)
    assert codes == ["NO_FEASIBLE_STRUCTURE", "POLICY_UNKNOWN_FACT"]


def test_t_pag_17_findings_in_pass_1_match_the_non_pass_results(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    ctx, inp, _ = _setup(conn, clock)
    out = policy_agent.make_run(_bundle())(ctx, inp)  # scenario A, no proposal: pass 1
    stored = _stored(conn, inp.case_id)
    not_pass = {rule for rule, (outcome, _) in stored.items() if outcome != "PASS"}
    assert {str(f.params["rule_id"]) for f in out.findings} == not_pass
    by_rule = {str(f.params["rule_id"]): f for f in out.findings}
    assert by_rule["POL-RSK-001"].code == "POLICY_HARD_FAIL"
    assert by_rule["POL-BUR-002"].code == "POLICY_SOFT_FAIL"  # SOFT FAIL (stale bureau report)
    assert by_rule["POL-BNC-001"].code == "POLICY_UNKNOWN_FACT"
    assert all(f.agent is AgentName.POLICY for f in out.findings)
    assert len({f.finding_id for f in out.findings}) == len(out.findings)  # distinct ids
    # the findings reached the store through the writer
    assert {f.finding_id for f in ctx.case.findings()} == {f.finding_id for f in out.findings}


def test_t_pag_18_a_stage_passed_in_wins_over_the_inference(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """`make_run(bundle, stage=...)` (W2-NK-05): the graph, not the store, can say which pass."""
    from saakshya.kernel.policy.schema import PolicyStage

    ctx, inp, _ = _setup(conn, clock)
    _write_proposal(conn, clock, inp, amount=200_000_000)  # a proposal exists
    out = policy_agent.make_run(_bundle(), PolicyStage.PRE_STRUCTURING)(ctx, inp)
    assert out.missing == ("PROPOSAL_STAGE_RULES",)  # ran pass 1 although a proposal exists
    assert len(_stored(conn, inp.case_id)) == 11


def test_t_pag_19_stage_proposal_runs_pass_2_and_none_keeps_the_inference(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    from saakshya.kernel.policy.schema import PolicyStage

    ctx, inp, _ = _setup(conn, clock)
    out = policy_agent.make_run(_bundle(), PolicyStage.PROPOSAL)(ctx, inp)
    stored = _stored(conn, inp.case_id)
    assert out.missing == () and sorted(stored) == sorted(PASS2_RULES)  # only the 3 rules
    assert all(outcome == "UNKNOWN" for outcome, _ in stored.values())  # no proposal yet
    policy_agent.make_run(_bundle(), None)(ctx, inp)  # inferred: no proposal, so pass 1
    assert len(_stored(conn, inp.case_id)) == 14
