"""W2-NK-06 (A and B part): scenarios A and B through the real graph with every agent that is real today
(Cash-Flow, Fraud, Intake, Credit Risk), nothing scripted.

Not here, on purpose: B's cycle blocking the case needs the real Challenger and the policy rule
POL-FRD-001 (G2b, T-FRA-21, tests/orchestrator/test_g2b_gate.py), and C's hidden instruction needs the
scanner (W3-HK-01). A forced agent failure never reaching the human gate is proved in
test_fallback_on_failure.py."""

from __future__ import annotations

import sqlite3

import pytest
from synthetic.scenarios import build_scenario_a, build_scenario_b
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle

from saakshya.contracts.enums import CaseStatus, MetricStatus
from saakshya.orchestrator import graph
from saakshya.store import lifecycle
from saakshya.store.case_reader import StoreCaseReader

pytestmark = pytest.mark.unit


def _run(
    conn: sqlite3.Connection, clock: FakeClock, bundle: object
) -> tuple[str, graph.GraphState]:
    case_id = seed_case_from_bundle(conn, clock, bundle)  # type: ignore[arg-type]
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    state = graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1",
    )
    return case_id, state


def test_a_reaches_the_gate_with_real_metrics_and_a_real_risk_result(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    bundle, _ = build_scenario_a(1)
    case_id, state = _run(conn, clock, bundle)
    assert state.status == CaseStatus.AWAITING_APPROVAL and state.errors == ()
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)

    measured = {m.code: m for m in reader.metrics() if m.status == MetricStatus.OK}
    assert {"TOTAL_INFLOW", "ABB"} <= set(measured)  # real Cash-Flow numbers, not placeholders
    inflow = measured["TOTAL_INFLOW"].value
    assert isinstance(inflow, int) and inflow > 0

    assessment = reader.get_risk_assessment(case_id, 1)
    assert assessment is not None  # the real Credit-Risk agent wrote it
    assert assessment.scorecard_hash  # from the pinned scorecard

    assert not any(f.severity.value == "CRITICAL" for f in reader.findings())  # A is clean


def test_b_single_account_says_multihop_is_not_assessable_and_never_a_clean_bill(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    bundle, _ = build_scenario_b(1, include_related_statements=False)
    case_id, state = _run(conn, clock, bundle)
    assert state.status == CaseStatus.AWAITING_APPROVAL and state.errors == ()
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)

    multihop = [f for f in reader.findings() if f.code == "MULTIHOP_NOT_ASSESSABLE"]
    assert len(multihop) == 1
    assert (
        multihop[0].params["accounts_in_case"] == 1
    )  # one holder: cannot trace money across accounts


def test_b_with_its_related_statements_has_no_multihop_gap(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    bundle, _ = build_scenario_b(1)  # three account holders: the cycle can be traced
    case_id, state = _run(conn, clock, bundle)
    assert state.status == CaseStatus.AWAITING_APPROVAL and state.errors == ()
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    assert [f for f in reader.findings() if f.code == "MULTIHOP_NOT_ASSESSABLE"] == []
