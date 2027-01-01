"""W2-SK-06 part 2 (T-LLM-HARD-01): on scenario B, answering the critical objection does not make
the case approvable, because the real Policy agent wrote a HARD `POL-FRD-001` FAIL.

What is real here: scenario B runs through the real graph (real Fraud, Cash-Flow, Policy with the
shipped SYNTHETIC bundle); the HARD result and the finding come from those agents.
What is set up by hand (and named so): the proposal (Structuring is not in the graph yet, and
APPROVE is refused as stale without one; the CAM version is the real CAM Writer's since W2-SK-05), one officer, and
the Challenger's objection (the real Challenger is not wired into the graph yet, see the status
file). The objection is built from the real finding: same evidence ids, class OVERRIDABLE, origin
RULE. Its class is not changed (board row W2-SK-06).
"""

from __future__ import annotations

import sqlite3

import pytest
from synthetic.generator.cli import _BUILDERS
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle
from tests.orchestrator.scripted import scripted
from tests.policy.test_policy_agent import _bundle
from tests.store.policy_seed import ACTIVE_RULES
from tests.store.test_decisions import _proposal

from saakshya.agents.challenger.agent import run as challenger_stub_run
from saakshya.contracts.decision import DecisionRequest
from saakshya.contracts.enums import (
    AgentName,
    BlockerClass,
    CaseStatus,
    DecisionKind,
    ObjectionStatus,
    Role,
    Severity,
)
from saakshya.contracts.objections import Objection
from saakshya.orchestrator import graph
from saakshya.store import db, lifecycle
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.decisions import OpenCriticalObjectionError, PolicyBlockedError
from saakshya.store.repos import cam_versions, decisions, policy_results, proposals, users
from saakshya.store.repos import objections as objections_repo

pytestmark = pytest.mark.unit

OFFICER = "officer-hard-1"


def _scenario_b_ready_for_a_decision(conn: sqlite3.Connection, clock: FakeClock) -> tuple[str, str]:
    """Run B through the real graph, then add the pieces the graph does not produce yet.
    Returns (case_id, objection_id)."""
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
        # The graph now registers the real Challenger whenever a policy bundle is wired (W2-NK-06).
        # It raises its own open HARD objections, and an open objection refuses APPROVE (E-DEC-002)
        # before the policy check (E-DEC-006) is reached. This test is about E-DEC-006 through the
        # HARD result with the one hand-built objection (see the docstring), so the Challenger stays
        # the stub here. Part 4 of W2-SK-06 (Saket) replaces the hand-built objection by the real one.
        # Structuring is a scripted no-op: the proposal below is hand-built (step 8).
        agents={
            AgentName.CHALLENGER: challenger_stub_run,
            AgentName.STRUCTURING: scripted(AgentName.STRUCTURING, []),
        },
    )
    assert state.status == CaseStatus.AWAITING_APPROVAL and state.errors == ()

    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    finding = next(f for f in reader.findings() if f.code == "CIRCULAR_TRADING")
    objection = Objection(
        objection_id="OBJ-HARD-1",
        code="CHK_CRITICAL_FINDING",
        severity=Severity.CRITICAL,
        blocker_class=BlockerClass.OVERRIDABLE,
        owner_agent=AgentName.FRAUD,
        raised_by=AgentName.CHALLENGER,
        summary="A critical circular-trading finding is open.",
        status=ObjectionStatus.OPEN,
        ev_ids=finding.ev_ids,
    )
    with db.transaction(conn):
        objections_repo.insert_objection(conn, case_id, 1, objection, at=clock.now())
        proposals.insert_proposal(conn, _proposal(case_id=case_id), at=clock.now())
        users.insert_user(
            conn,
            user_id=OFFICER,
            username=OFFICER,
            password_hash="x",
            role=Role.OFFICER,
            at=clock.now(),
        )
    return case_id, objection.objection_id


def _real_cam_hash(conn: sqlite3.Connection, case_id: str) -> str:
    cam = cam_versions.latest_cam_version(conn, case_id, 1)
    assert cam is not None  # the real CAM Writer wrote it (W2-SK-05)
    return cam.cam_hash


def _approve(conn: sqlite3.Connection, case_id: str, key: str) -> DecisionRequest:
    case_version = 4  # what the real run leaves (checked below against the stored case)
    return DecisionRequest(
        case_id=case_id,
        kind=DecisionKind.APPROVE,
        case_version=case_version,
        run_no=1,
        proposal_hash=_proposal(case_id=case_id).proposal_hash,
        cam_hash=_real_cam_hash(conn, case_id),
        idempotency_key=key,
        reason_text="Officer overrides the critical finding.",
    )


def test_t_llm_hard_01_answering_the_objection_does_not_make_b_approvable(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case_id, objection_id = _scenario_b_ready_for_a_decision(conn, clock)
    status = lifecycle.get_status(conn, case_id)
    assert status is not None and status.case_version == 4

    # The HARD result is real and failing.
    hard = {
        r.rule_id: r.outcome
        for r in policy_results.list_policy_results(conn, case_id, 1)
        if r.kind.value == "HARD"
    }
    assert hard["POL-FRD-001"] == "FAIL"

    # While the objection is open, the open objection stops APPROVE first.
    with pytest.raises(OpenCriticalObjectionError):
        lifecycle.submit_decision(
            conn,
            clock,
            _approve(conn, case_id, "idem-hard-key-0001"),
            OFFICER,
            request_id="req-2",
            required_rule_ids=ACTIVE_RULES,
        )

    # Answer it. The class stays OVERRIDABLE (it is not changed), and it is now CLEARED.
    answered = lifecycle.answer_objection(
        conn,
        clock,
        objection_id=objection_id,
        answer_text="The pattern is explained by the group's treasury.",
        answered_by=OFFICER,
        request_id="req-3",
    )
    assert answered.status == ObjectionStatus.CLEARED
    assert answered.blocker_class == BlockerClass.OVERRIDABLE

    # Still refused: now through the HARD policy result (E-DEC-006), reason text or not.
    with pytest.raises(PolicyBlockedError):
        lifecycle.submit_decision(
            conn,
            clock,
            _approve(conn, case_id, "idem-hard-key-0002"),
            OFFICER,
            request_id="req-4",
            required_rule_ids=ACTIVE_RULES,
        )
    after = lifecycle.get_status(conn, case_id)
    assert after is not None and after.status == CaseStatus.AWAITING_APPROVAL
    assert decisions.get_for_run(conn, case_id, 1) is None  # nothing was decided
