"""Gate G2b tests (Tue 15 Dec 18:00), enabled now that their dependencies are on integration.

Dependencies, all merged: the real policy rule `POL-FRD-001` (W2-SK-12), the real Challenger in the
graph (#164), Credit-Risk with its scorecard (#122), the real Intake agent (#131, routing #146).

Which code refuses scenario B. With the real Challenger every HARD policy failure also gets an open
HARD objection, and the decision gate checks open objections (E-DEC-002) before policy results
(E-DEC-006). So through the real graph B is refused with E-DEC-002. E-DEC-006 through POL-FRD-001 is
proven with the Challenger stubbed (T-LLM-HARD-01) and E-DEC-002 on the real graph in
tests/orchestrator/test_hard_rule_real_challenger.py (T-LLM-HARD-07 and 08). The gate is unchanged.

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
from tests.store.policy_seed import ACTIVE_RULES

from saakshya.contracts.enums import AgentName, CaseStatus, ObjectionStatus
from saakshya.contracts.review import objection_blocks_approval
from saakshya.orchestrator import graph, policy_wiring
from saakshya.store import lifecycle
from saakshya.store.decisions import OpenCriticalObjectionError, finalize_decision
from saakshya.store.repos import cases, policy_results
from saakshya.store.repos import objections as objections_repo

pytestmark = pytest.mark.unit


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


def test_t_fra_21_replacement_scenario_b_case_ends_blocked(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case_id = _run_b(conn, clock)
    blocking = [
        o for o in objections_repo.list_objections(conn, case_id, 1) if objection_blocks_approval(o)
    ]
    assert blocking, "scenario B must refuse APPROVE (E-DEC-002)"
    assert _status(conn, case_id) == CaseStatus.AWAITING_APPROVAL


def test_scenario_b_answered_objection_then_approve_is_still_refused(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case_id = _run_b(conn, clock)
    # the real Challenger writes the circular-trading finding as CHK_CRITICAL_FINDING (OVERRIDABLE)
    objection = next(
        o
        for o in objections_repo.list_objections(conn, case_id, 1)
        if o.code == "CHK_CRITICAL_FINDING" and objection_blocks_approval(o)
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
    # Expectation changed from PolicyBlockedError (E-DEC-006) to E-DEC-002 on Nikhil's decision of
    # Wed 9 Dec: the real Challenger leaves HARD objections open, which the gate checks first.
    # E-DEC-006 through POL-FRD-001 is proven in T-LLM-HARD-01 (Challenger stubbed).
    with pytest.raises(OpenCriticalObjectionError):
        finalize_decision(
            conn,
            clock,
            request,
            actor_user_id="officer-1",
            request_id="req-4",
            required_rule_ids=ACTIVE_RULES,
        )
    assert _status(conn, case_id) == CaseStatus.AWAITING_APPROVAL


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
