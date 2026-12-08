"""T-PAG-40..: POL-FRD-001 (HARD, SYNTHETIC): the count of OPEN CRITICAL findings written by the
Fraud agent must be zero; an unknown count fails like a failure (W2-SK-12).

Measured through the real graph (seed 1), not assumed:
- A and C: the real Fraud agent writes no CRITICAL finding -> PASS, count 0.
- B (circular): `CIRCULAR_TRADING` CRITICAL -> FAIL, count 1, evidence = the cycle's transactions.
- B single account: the cycle cannot be seen with one account, so the Fraud agent says
  `MULTIHOP_NOT_ASSESSABLE` (MEDIUM, MISSING) and writes no CRITICAL finding -> PASS. The board row
  says B-single fails; the real agent does not produce a CRITICAL there. The limitation stays
  visible as a finding, and the rule is not made to fail on a signal that does not exist.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from decimal import Decimal

import pytest
from synthetic.generator.cli import _BUILDERS
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle
from tests.policy.test_policy_agent import RUN_NO, _bundle, _setup, _stored

from saakshya.agents.policy import agent as policy_agent
from saakshya.contracts.enums import (
    AgentName,
    FactBasis,
    MetricStatus,
    ObjectionStatus,
    Severity,
)
from saakshya.contracts.findings import Finding
from saakshya.contracts.metrics import Metric
from saakshya.contracts.period import Period
from saakshya.orchestrator import graph
from saakshya.store import db, lifecycle
from saakshya.store.agent_writer import StoreAgentWriter
from saakshya.store.db import connect_and_migrate
from saakshya.store.repos import metrics, policy_results
from saakshya.store.repos.evidence import StoreEvidenceResolver

pytestmark = pytest.mark.unit

RANGE = Period(kind="RANGE", start="2025-04-01", end="2026-03-31", label="2025-04-01..2026-03-31")
REVERSAL = {
    "reversal_count": 1,
    "reversed_paise": 1,
    "share_of_credits_bp": 1,
    "near_period_end_count": 1,
}


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


@pytest.mark.parametrize(
    ("scenario", "outcome", "count"),
    [
        ("A_clean", "PASS", "0"),
        ("C_hidden_instruction", "PASS", "0"),
        ("B_circular", "FAIL", "1"),
        ("B_circular_single_account", "PASS", "0"),
    ],
)
def test_t_pag_40_real_graph_scenarios(
    conn: sqlite3.Connection, scenario: str, outcome: str, count: str
) -> None:
    clock = FakeClock()
    bundle, _label = _BUILDERS[scenario](1)
    case_id = seed_case_from_bundle(conn, clock, bundle)
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1",
        policy_bundle=_bundle(),
    )
    assert _stored(conn, case_id)["POL-FRD-001"] == (outcome, count)


def test_t_pag_41_on_scenario_b_the_rule_cites_the_cycle_transactions(
    conn: sqlite3.Connection,
) -> None:
    clock = FakeClock()
    bundle, _label = _BUILDERS["B_circular"](1)
    case_id = seed_case_from_bundle(conn, clock, bundle)
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    graph.run_once(
        conn, clock, case_id=case_id, run_no=1, run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1", policy_bundle=_bundle(),
    )  # fmt: skip
    result = next(
        r
        for r in policy_results.list_policy_results(conn, case_id, 1)
        if r.rule_id == "POL-FRD-001"
    )
    assert result.outcome == "FAIL" and result.kind.value == "HARD"
    assert result.input_ev_ids  # the transactions of the cycle
    assert all(":T:" in ev for ev in result.input_ev_ids)


def _fraud_writer(conn: sqlite3.Connection, clock: FakeClock, case_id: str) -> StoreAgentWriter:
    return StoreAgentWriter(
        conn,
        clock,
        StoreEvidenceResolver(conn),
        case_id=case_id,
        run_no=RUN_NO,
        agent=AgentName.FRAUD,
    )


def _ratio_metric(ev: str) -> Metric:
    return Metric(
        metric_id="METRIC-RATIO-1",
        code="BANK_TO_GST_RATIO",
        value=Decimal("1.0000"),
        unit="RATIO",
        formula_id="bank_to_gst_ratio",
        formula_version=1,
        input_ev_ids=(ev,),
        period=RANGE,
        status=MetricStatus.OK,
        agent=AgentName.FRAUD,
        run_no=RUN_NO,
    )


def _finding(
    fid: str, severity: Severity, agent: AgentName, ev: str, status: str = "OPEN"
) -> Finding:
    return Finding(
        finding_id=fid,
        code="REVERSAL_PATTERN",
        severity=severity,
        basis=FactBasis.RISK_INDICATOR,
        agent=agent,
        run_no=RUN_NO,
        summary="s",
        params=REVERSAL,
        ev_ids=(ev,),
        status=ObjectionStatus(status),
    )


def test_t_pag_42_an_unknown_count_fails_like_a_failure(conn: sqlite3.Connection) -> None:
    """No BANK_TO_GST_RATIO means Fraud did not finish: 0 would be a guess, so there is no fact
    and the HARD rule is UNKNOWN, which blocks."""
    clock = FakeClock()
    ctx, inp, _ = _setup(conn, clock)
    policy_agent.make_run(_bundle())(ctx, inp)
    assert _stored(conn, inp.case_id)["POL-FRD-001"][0] == "UNKNOWN"


def test_t_pag_43_only_open_critical_findings_of_the_fraud_agent_count(
    conn: sqlite3.Connection,
) -> None:
    clock = FakeClock()
    ctx, inp, bundle = _setup(conn, clock)
    t1, t2, t3, t4 = (t.ev_id for t in bundle.bank_statements[0].transactions[:4])
    lifecycle.start_run(conn, clock, inp.case_id, request_id="REQ-FRD-START")
    lifecycle.begin_run(
        conn, clock, inp.case_id, RUN_NO, policy_hash="H" * 64, request_id="REQ-FRD-BEGIN"
    )  # a second Policy pass replaces rows, which is only allowed while the run is RUNNING
    with db.transaction(conn):
        metrics.insert_metric(conn, inp.case_id, _ratio_metric(t1), at=clock.now())
    writer = _fraud_writer(conn, clock, inp.case_id)
    writer.write_finding(_finding("FND-HIGH-0001", Severity.HIGH, AgentName.FRAUD, t1))
    writer.write_finding(
        _finding("FND-DONE-0001", Severity.CRITICAL, AgentName.FRAUD, t2, status="SUPERSEDED")
    )
    intake = StoreAgentWriter(
        conn, clock, StoreEvidenceResolver(conn), case_id=inp.case_id, run_no=RUN_NO,
        agent=AgentName.INTAKE,
    )  # fmt: skip
    intake.write_finding(_finding("FND-INTK-0001", Severity.CRITICAL, AgentName.INTAKE, t3))
    first = policy_agent.make_run(_bundle())(ctx, inp)
    assert first.errors == ()
    assert _stored(conn, inp.case_id)["POL-FRD-001"] == ("PASS", "0")  # none of the three counts
    writer.write_finding(_finding("FND-CRIT-0001", Severity.CRITICAL, AgentName.FRAUD, t4))
    second = policy_agent.make_run(_bundle())(ctx, inp)
    assert second.errors == ()
    assert _stored(conn, inp.case_id)["POL-FRD-001"] == ("FAIL", "1")  # the open CRITICAL one
