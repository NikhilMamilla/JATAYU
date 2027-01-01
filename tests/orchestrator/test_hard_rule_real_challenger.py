"""W2-SK-06 part 4 (T-LLM-HARD-07..): scenario B through the real graph with the REAL Challenger
(registered by #164). No objection is hand-built here.

What this proves, and what it cannot: the real Challenger raises its own objection for the failing
HARD rule `POL-FRD-001` (class HARD, rule origin, citing the cycle's transactions) and one for the
critical `CIRCULAR_TRADING` finding (class OVERRIDABLE, not changed). The officer can answer every
overridable objection, but a HARD objection can never be answered, so APPROVE is refused with
E-DEC-002 (an open objection) BEFORE the policy check, and `POL-FRD-001` stays FAIL.

The board row's path "answer the objection, then APPROVE is refused with E-DEC-006" is therefore not
reachable with the real Challenger: E-DEC-006 is only reached when no objection is open. It is still
proven, with a stubbed Challenger, in `test_hard_rule_not_overridable.py` (T-LLM-HARD-01). The
hand-set parts are the proposal (Structuring is a stub) and the officer; the CAM is the real one."""

from __future__ import annotations

import sqlite3

import pytest
from synthetic.generator.cli import _BUILDERS
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle
from tests.orchestrator.scripted import scripted
from tests.policy.test_policy_agent import _bundle
from tests.store.policy_seed import ACTIVE_RULES
from tests.store.test_decisions import _proposal

from saakshya.contracts.decision import DecisionRequest
from saakshya.contracts.enums import (
    AgentName,
    BlockerClass,
    CaseStatus,
    DecisionKind,
    ObjectionStatus,
    Role,
)
from saakshya.orchestrator import graph
from saakshya.store import db, lifecycle
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.decisions import OpenCriticalObjectionError
from saakshya.store.repos import cam_versions, decisions, policy_results, proposals, users

pytestmark = pytest.mark.unit

OFFICER = "officer-real-chk-1"


def _scenario_b(conn: sqlite3.Connection, clock: FakeClock) -> str:
    bundle, _label = _BUILDERS["B_circular"](1)
    case_id = seed_case_from_bundle(conn, clock, bundle)
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    state = graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1",
        policy_bundle=_bundle(),
        # The proposal below is hand-built, so Structuring is a scripted no-op: the real one would
        # store a second proposal for the same run (step 8).
        agents={AgentName.STRUCTURING: scripted(AgentName.STRUCTURING, [])},
    )
    assert state.status == CaseStatus.AWAITING_APPROVAL and state.errors == ()
    with db.transaction(conn):
        proposals.insert_proposal(conn, _proposal(case_id=case_id), at=clock.now())
        users.insert_user(
            conn,
            user_id=OFFICER,
            username=OFFICER,
            password_hash="x",
            role=Role.OFFICER,
            at=clock.now(),
        )
    return case_id


def test_t_llm_hard_07_the_real_challenger_objects_to_the_failing_hard_rule_and_the_cycle(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case_id = _scenario_b(conn, clock)
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    frd = next(
        r
        for r in policy_results.list_policy_results(conn, case_id, 1)
        if r.rule_id == "POL-FRD-001"
    )
    assert frd.outcome == "FAIL" and frd.input_ev_ids
    (rule_obj,) = [
        o for o in reader.objections() if o.code == "CHK_POLICY_HARD" and "POL-FRD-001" in o.summary
    ]
    assert rule_obj.blocker_class == BlockerClass.HARD and rule_obj.origin == "RULE"
    assert set(rule_obj.ev_ids) == set(frd.input_ev_ids)  # the cycle's transactions
    (cycle_obj,) = [o for o in reader.objections() if o.code == "CHK_CRITICAL_FINDING"]
    assert cycle_obj.blocker_class == BlockerClass.OVERRIDABLE  # its class is not changed
    assert cycle_obj.status == ObjectionStatus.OPEN


def test_t_llm_hard_08_answering_every_overridable_objection_still_cannot_approve_b(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case_id = _scenario_b(conn, clock)
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    hard = [o for o in reader.objections() if o.blocker_class == BlockerClass.HARD]
    assert hard  # the real Challenger raised HARD objections
    # a HARD objection can never be answered
    with pytest.raises(ValueError, match="HARD"):
        lifecycle.answer_objection(
            conn,
            clock,
            objection_id=hard[0].objection_id,
            answer_text="Explained.",
            answered_by=OFFICER,
            request_id="req-2",
        )
    for o in reader.objections():  # answer everything that may be answered
        if o.blocker_class == BlockerClass.OVERRIDABLE:
            lifecycle.answer_objection(
                conn,
                clock,
                objection_id=o.objection_id,
                answer_text="Explained by the group's treasury.",
                answered_by=OFFICER,
                request_id=f"req-{o.objection_id}",
            )
    after = reader.objections()
    assert all(
        o.status == ObjectionStatus.CLEARED for o in after if o.blocker_class != BlockerClass.HARD
    )
    assert all(
        o.status == ObjectionStatus.OPEN for o in after if o.blocker_class == BlockerClass.HARD
    )

    cam = cam_versions.latest_cam_version(conn, case_id, 1)
    assert cam is not None  # the real CAM Writer's
    case = lifecycle.get_status(conn, case_id)
    assert case is not None
    request = DecisionRequest(
        case_id=case_id,
        kind=DecisionKind.APPROVE,
        case_version=case.case_version,
        run_no=1,
        proposal_hash=_proposal(case_id=case_id).proposal_hash,
        cam_hash=cam.cam_hash,
        idempotency_key="idem-real-chk-key-01",
        reason_text="Officer overrides the critical finding.",
    )
    with pytest.raises(OpenCriticalObjectionError):  # E-DEC-002, before the policy check
        lifecycle.submit_decision(
            conn, clock, request, OFFICER, request_id="req-final", required_rule_ids=ACTIVE_RULES
        )
    frd = next(
        r
        for r in policy_results.list_policy_results(conn, case_id, 1)
        if r.rule_id == "POL-FRD-001"
    )
    assert frd.outcome == "FAIL"  # the HARD result is untouched
    assert decisions.get_for_run(conn, case_id, 1) is None
