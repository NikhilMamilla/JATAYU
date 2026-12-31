"""CCR-002 D5: the three real "does this objection block approval" sites must agree.

Sites covered: `store.decisions.finalize_decision` (the approval invariant),
`store.lifecycle.get_review_packet` (`ReviewPacket.blocking`), and
`api.lifecycle_services._blocking_view` (the UI's `BlockingSummary`). All three now call the one
shared `contracts.review.objection_blocks_approval`.

`api.dev_services._blocking` is deliberately excluded: it operates on `ObjectionView`, a
demo-only API schema with no `origin` field, and the two hardcoded demo objections it builds are
both rule-like, so it cannot disagree with the other three today (see the comment on
`_blocking` in `api/dev_services.py`).
"""

from __future__ import annotations

import sqlite3

import pytest
from tests.store.conftest import FakeClock
from tests.store.policy_seed import SEEDED_RULES, seed_passing_hard_result
from tests.store.sealed import sealed, stored_hashes

from saakshya.api.lifecycle_services import _blocking_view
from saakshya.contracts.cam import CamSentence, CamVersion
from saakshya.contracts.decision import DecisionKind, DecisionRequest
from saakshya.contracts.enums import AgentName, BlockerClass, CaseStatus, Role, Severity
from saakshya.contracts.objections import Objection
from saakshya.contracts.proposal import LoanProposal
from saakshya.contracts.risk import RiskGrade
from saakshya.store import db, lifecycle
from saakshya.store.decisions import OpenCriticalObjectionError, finalize_decision
from saakshya.store.repos import cam_versions, cases, proposals, users
from saakshya.store.repos import objections as objections_repo

pytestmark = pytest.mark.unit

_CASE_ID = "CASE-BLK01"


def _seed_ready_case(conn: sqlite3.Connection, clock: FakeClock) -> None:
    with db.transaction(conn):
        cases.insert_case(
            conn,
            case_id=_CASE_ID,
            applicant_name="Blocking Consistency Co",
            created_by="user-1",
            synthetic=True,
            at=clock.now(),
        )
        cases.update_case_status(
            conn,
            case_id=_CASE_ID,
            status=CaseStatus.AWAITING_APPROVAL,
            current_run_no=1,
            at=clock.now(),
        )
        proposals.insert_proposal(
            conn,
            sealed(
                LoanProposal(
                    proposal_id="PROP-BLK1",
                    case_id=_CASE_ID,
                    run_no=1,
                    amount_paise=10_00_000,
                    tenure_months=12,
                    emi_paise=90_000,
                    rate_bps=1200,
                    binding_constraint="REQUESTED",
                    risk_grade=RiskGrade.B,
                    sanctionable=True,
                    rounding_unit_paise=1_00_000,
                    proposal_hash="0" * 64,
                )
            ),
            at=clock.now(),
        )
        cam_versions.insert_cam_version(
            conn,
            sealed(
                CamVersion(
                    cam_id="CAM-BLK1",
                    case_id=_CASE_ID,
                    run_no=1,
                    version_no=1,
                    sentences=(
                        CamSentence(
                            sentence_id="SENT-BLK1",
                            section="summary",
                            claim_ids=("CLAIM-1",),
                            template="x",
                            rendered_text="x",
                        ),
                    ),
                    deleted_count=0,
                    cam_hash="0" * 64,
                )
            ),
            at=clock.now(),
        )
        seed_passing_hard_result(conn, _CASE_ID, 1, clock.now())
        users.insert_user(
            conn,
            user_id="officer-1",
            username="officer-1",
            password_hash="x",
            role=Role.OFFICER,
            at=clock.now(),
        )


def _open_rule(obj_id: str) -> Objection:
    return Objection(
        objection_id=obj_id,
        code="AGENT_FAILED",
        severity=Severity.CRITICAL,
        blocker_class=BlockerClass.HARD,
        owner_agent=AgentName.FRAUD,
        raised_by=AgentName.CHALLENGER,
        summary="open rule-origin objection",
        status="OPEN",
    )


def _open_llm(obj_id: str) -> Objection:
    return Objection(
        objection_id=obj_id,
        code="AGENT_FAILED",
        severity=Severity.LOW,
        blocker_class=BlockerClass.OVERRIDABLE,
        owner_agent=AgentName.FRAUD,
        raised_by=AgentName.CHALLENGER,
        origin="LLM",
        basis="INFERRED",
        summary="open llm-origin objection, advisory",
        status="OPEN",
    )


def _cleared_rule(obj_id: str, clock: FakeClock) -> Objection:
    return Objection(
        objection_id=obj_id,
        code="AGENT_FAILED",
        severity=Severity.CRITICAL,
        blocker_class=BlockerClass.OVERRIDABLE,
        owner_agent=AgentName.FRAUD,
        raised_by=AgentName.CHALLENGER,
        summary="cleared rule-origin objection",
        status="CLEARED",
        answer_text="resolved",
        answered_by="officer-1",
        answered_at=clock.now(),
    )


def _cleared_llm(obj_id: str, clock: FakeClock) -> Objection:
    return Objection(
        objection_id=obj_id,
        code="AGENT_FAILED",
        severity=Severity.LOW,
        blocker_class=BlockerClass.OVERRIDABLE,
        owner_agent=AgentName.FRAUD,
        raised_by=AgentName.CHALLENGER,
        origin="LLM",
        basis="INFERRED",
        summary="cleared llm-origin objection",
        status="CLEARED",
        answer_text="resolved",
        answered_by="officer-1",
        answered_at=clock.now(),
    )


def _mixed_blocking_cases(
    clock: FakeClock,
) -> list[tuple[str, tuple[Objection, ...], bool]]:
    """Each case: (label, objections, expected `blocked`)."""
    return [
        ("open_rule_only", (_open_rule("OBJ-O1"),), True),
        ("open_llm_only", (_open_llm("OBJ-O1"),), False),
        ("cleared_rule_only", (_cleared_rule("OBJ-O1", clock),), False),
        ("cleared_llm_only", (_cleared_llm("OBJ-O1", clock),), False),
        (
            "open_rule_and_open_llm",
            (_open_rule("OBJ-O1"), _open_llm("OBJ-O2")),
            True,
        ),
        (
            "cleared_rule_and_cleared_llm",
            (_cleared_rule("OBJ-O1", clock), _cleared_llm("OBJ-O2", clock)),
            False,
        ),
        (
            "all_four",
            (
                _open_rule("OBJ-O1"),
                _open_llm("OBJ-O2"),
                _cleared_rule("OBJ-O3", clock),
                _cleared_llm("OBJ-O4", clock),
            ),
            True,
        ),
    ]


@pytest.mark.parametrize(
    "index,label", list(enumerate(c[0] for c in _mixed_blocking_cases(FakeClock())))
)
def test_three_real_sites_agree_on_blocking(
    conn: sqlite3.Connection, clock: FakeClock, index: int, label: str
) -> None:
    case = next(c for c in _mixed_blocking_cases(clock) if c[0] == label)
    _, objections, expected_blocked = case

    _seed_ready_case(conn, clock)
    with db.transaction(conn):
        for objection in objections:
            objections_repo.insert_objection(conn, _CASE_ID, 1, objection, at=clock.now())

    # Site 1: store.decisions.finalize_decision (the approval invariant).
    request = DecisionRequest.model_validate(
        {
            "case_id": _CASE_ID,
            "kind": DecisionKind.APPROVE,
            "case_version": 2,
            "run_no": 1,
            **stored_hashes(conn, _CASE_ID),
            "idempotency_key": f"idem-blocking-test-{index:04d}",
            "reason_text": "test: any cleared OVERRIDABLE objection is answered",
        }
    )
    if expected_blocked:
        with pytest.raises(OpenCriticalObjectionError):
            finalize_decision(
                conn,
                clock,
                request,
                actor_user_id="officer-1",
                request_id="r1",
                required_rule_ids=SEEDED_RULES,
            )
        site1_blocked = True
    else:
        finalize_decision(
            conn,
            clock,
            request,
            actor_user_id="officer-1",
            request_id="r1",
            required_rule_ids=SEEDED_RULES,
        )
        site1_blocked = False

    # Site 2: store.lifecycle.get_review_packet.
    packet = lifecycle.get_review_packet(conn, _CASE_ID)
    assert packet is not None
    site2_blocked = packet.blocking.blocked

    # Site 3: api.lifecycle_services._blocking_view.
    site3_blocked = _blocking_view(objections).blocked

    assert site1_blocked == expected_blocked
    assert site2_blocked == expected_blocked
    assert site3_blocked == expected_blocked
    assert site1_blocked == site2_blocked == site3_blocked
