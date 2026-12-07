"""Gate G2b tests (Tue 15 Dec 18:00), written ahead of their dependencies and NOT enabled.

Each test is skipped with the exact reason. The PR that completes the last dependency removes the
skip mark (and nothing else) from the test it unblocks.

Dependencies:
- W2-SK-12: the real policy rule `POL-FRD-001` (HARD, `FRAUD_CRITICAL_COUNT == 0`), Saket.
- The real Challenger registered in the graph (W2-SK-03/04, PR #95), Saket.
- Credit-Risk registered with its scorecard in the graph (PR #122), Rishith.
- The real Intake agent (W2-HK-06), Hansika.

`tests/fraud/test_fraud_findings.py::test_t_fra_21_scenario_b_case_ends_blocked` stays a strict xfail
with its assertions untouched. `test_t_fra_21_replacement` here makes the same claim through the real
graph with the real policy bundle; when the dependencies are in, T-FRA-21 starts passing (its strict
xfail then fails the build), and the mark is removed from that one test and from this one's skip, in
the same PR."""

from __future__ import annotations

import sqlite3
from typing import Any

import pytest
from synthetic.scenarios import build_scenario_a, build_scenario_b
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle
from tests.orchestrator.scripted import scripted
from tests.orchestrator.test_gate_scripted import (
    _cam_writer,
    _officer_request,
    _status,
    _structuring,
)

from saakshya.contracts.enums import AgentName, CaseStatus, ObjectionStatus
from saakshya.contracts.review import objection_blocks_approval
from saakshya.orchestrator import graph, policy_wiring
from saakshya.store import lifecycle
from saakshya.store.decisions import PolicyBlockedError, finalize_decision
from saakshya.store.repos import cases, policy_results
from saakshya.store.repos import objections as objections_repo

pytestmark = pytest.mark.unit

NEEDS_RULE_AND_CHALLENGER = (
    "G2b: needs POL-FRD-001 in the real policy bundle (W2-SK-12), the real Challenger registered "
    "in the graph (PR #95) and Credit-Risk registered (PR #122)"
)
NEEDS_REAL_INTAKE = (
    "G2b: needs the real Intake agent (W2-HK-06): a case with no applicant statement"
)


def _structuring_and_cam() -> dict[AgentName, Any]:
    """Structuring and the CAM Writer are not part of these proofs; scripted agents give the run
    the proposal and the CAM the approval check needs. Every other agent is the real one."""
    calls: list[Any] = []
    return {
        AgentName.STRUCTURING: scripted(AgentName.STRUCTURING, calls, act=_structuring),
        AgentName.CAM_WRITER: scripted(AgentName.CAM_WRITER, calls, act=_cam_writer),
    }


def _run_b(conn: sqlite3.Connection, clock: FakeClock) -> str:
    bundle, _ = build_scenario_b(1, include_related_statements=True)
    case_id = seed_case_from_bundle(conn, clock, bundle)
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    state = graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1",
        policy_bundle=policy_wiring.load_active_bundle(),
        agents=_structuring_and_cam(),
    )
    assert state.status == CaseStatus.AWAITING_APPROVAL and state.errors == ()
    return case_id


@pytest.mark.skip(reason=NEEDS_RULE_AND_CHALLENGER)
def test_t_fra_21_replacement_scenario_b_case_ends_blocked(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case_id = _run_b(conn, clock)
    blocking = [
        o for o in objections_repo.list_objections(conn, case_id, 1) if objection_blocks_approval(o)
    ]
    assert blocking, "scenario B must refuse APPROVE (E-DEC-002)"
    assert _status(conn, case_id) == CaseStatus.AWAITING_APPROVAL


@pytest.mark.skip(reason=NEEDS_RULE_AND_CHALLENGER)
def test_scenario_b_answered_objection_then_approve_is_refused_by_pol_frd_001(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case_id = _run_b(conn, clock)
    objection = next(
        o
        for o in objections_repo.list_objections(conn, case_id, 1)
        if o.code == "CIRCULAR_TRADING" and objection_blocks_approval(o)
    )
    request = _officer_request(conn, clock, case_id)
    answered = lifecycle.answer_objection(
        conn,
        clock,
        objection_id=objection.objection_id,
        answer_text="reviewed with the applicant",
        answered_by="officer-1",
        request_id="req-3",
    )
    assert answered.status == ObjectionStatus.CLEARED
    # the objection's class is not changed: it stays what the Challenger wrote
    assert answered.blocker_class == objection.blocker_class

    stored = {r.rule_id: r for r in policy_results.list_policy_results(conn, case_id, 1)}
    hard = stored["POL-FRD-001"]
    assert (hard.kind.value, hard.outcome) == ("HARD", "FAIL")

    case = cases.get_case(conn, case_id)
    assert case is not None
    request = request.model_copy(
        update={"case_version": case.case_version, "reason_text": "accepted after review"}
    )
    with pytest.raises(PolicyBlockedError):  # E-DEC-006, through the HARD policy result
        finalize_decision(conn, clock, request, actor_user_id="officer-1", request_id="req-4")
    assert _status(conn, case_id) == CaseStatus.AWAITING_APPROVAL


@pytest.mark.skip(reason=NEEDS_REAL_INTAKE)
def test_a_case_with_no_applicant_bank_statement_never_reaches_awaiting_approval(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    bundle, _ = build_scenario_a(1)
    bundle.bank_statements = []  # no applicant bank statement was uploaded
    case_id = seed_case_from_bundle(conn, clock, bundle)
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    state = graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1",
        policy_bundle=policy_wiring.load_active_bundle(),
        agents=_structuring_and_cam(),
    )
    assert state.status != CaseStatus.AWAITING_APPROVAL
    assert _status(conn, case_id) != CaseStatus.AWAITING_APPROVAL
