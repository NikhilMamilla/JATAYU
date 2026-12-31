"""CCR-012: the person who opened a case cannot approve it. They may still reject it or send it back."""

from __future__ import annotations

import sqlite3

import pytest
from tests.store.conftest import FakeClock
from tests.store.policy_seed import SEEDED_RULES
from tests.store.test_decisions import _CASE_ID, _EV_ID, _request, _seed_ready_case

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
from saakshya.store import audit_chain, db
from saakshya.store.decisions import (
    CreatorCannotApproveError,
    IdempotencyConflictError,
    StaleApprovalError,
    finalize_decision,
)
from saakshya.store.repos import cases, users
from saakshya.store.repos import objections as objections_repo

pytestmark = pytest.mark.unit
CREATOR, OTHER = "user-1", "officer-1"  # `_seed_ready_case` opens the case as user-1


def _case_of(conn: sqlite3.Connection, clock: FakeClock, role: Role = Role.OFFICER) -> None:
    _seed_ready_case(conn, clock)
    with db.transaction(conn):
        users.insert_user(
            conn, user_id=CREATOR, username=CREATOR, password_hash="x", role=role, at=clock.now()
        )


def _decide(conn: sqlite3.Connection, clock: FakeClock, who: str, **over: object) -> DecisionKind:
    return finalize_decision(
        conn,
        clock,
        _request(**over),
        actor_user_id=who,
        request_id="req-1",
        required_rule_ids=SEEDED_RULES,
    ).kind


def _nothing_happened(conn: sqlite3.Connection, refusals: int = 1) -> None:
    case = cases.get_case(conn, _CASE_ID)
    assert case is not None and case.status == CaseStatus.AWAITING_APPROVAL
    assert conn.execute("SELECT COUNT(*) FROM ledger_drafts").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM decisions").fetchone()[0] == 0
    events = conn.execute("SELECT action, error_code, actor_user_id FROM audit_log").fetchall()
    assert [tuple(e) for e in events] == [("DECISION_REFUSED", "E-DEC-008", CREATOR)] * refusals
    assert audit_chain.verify_chain(conn) is None


@pytest.mark.parametrize("role", [Role.OFFICER, Role.ADMIN])
def test_the_person_who_opened_the_case_cannot_approve_it(
    conn: sqlite3.Connection, clock: FakeClock, role: Role
) -> None:
    _case_of(conn, clock, role)
    with pytest.raises(CreatorCannotApproveError):
        _decide(conn, clock, CREATOR)
    _nothing_happened(conn)


def test_a_new_idempotency_key_does_not_help(conn: sqlite3.Connection, clock: FakeClock) -> None:
    _case_of(conn, clock)
    for key in ("idem-key-0000001", "idem-key-0000002"):
        with pytest.raises(CreatorCannotApproveError):
            _decide(conn, clock, CREATOR, idempotency_key=key)
    _nothing_happened(conn, refusals=2)


def test_another_officer_can_approve_after_the_refusal(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _case_of(conn, clock)
    with pytest.raises(CreatorCannotApproveError):
        _decide(conn, clock, CREATOR)
    assert _decide(conn, clock, OTHER) == DecisionKind.APPROVE


@pytest.mark.parametrize("kind", [DecisionKind.REJECT, DecisionKind.SEND_BACK])
def test_the_person_who_opened_the_case_can_reject_it_and_send_it_back(
    conn: sqlite3.Connection, clock: FakeClock, kind: DecisionKind
) -> None:
    _case_of(conn, clock)
    assert _decide(conn, clock, CREATOR, kind=kind, reason_text="Not enough papers.") == kind


def test_the_order_of_the_checks(conn: sqlite3.Connection, clock: FakeClock) -> None:
    """An old screen is told that it is old. After that, who it is comes before what is wrong with the case."""
    _case_of(conn, clock)
    with pytest.raises(StaleApprovalError):
        _decide(conn, clock, CREATOR, case_version=99)
    with db.transaction(conn):
        objections_repo.insert_objection(
            conn,
            _CASE_ID,
            1,
            Objection(
                objection_id="OBJ-1",
                code="CIRCULAR_TRADING",
                severity=Severity.CRITICAL,
                blocker_class=BlockerClass.HARD,
                owner_agent=AgentName.FRAUD,
                raised_by=AgentName.CHALLENGER,
                summary="SYNTHETIC",
                status=ObjectionStatus.OPEN,
                ev_ids=(_EV_ID,),
            ),
            at=clock.now(),
        )
    with pytest.raises(CreatorCannotApproveError):
        _decide(conn, clock, CREATOR)


def test_an_approval_by_another_officer_is_not_replayed_for_the_creator(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """The creator sends another key after the case was approved: there is still exactly one decision."""
    _case_of(conn, clock)
    _decide(conn, clock, OTHER)
    with pytest.raises((StaleApprovalError, IdempotencyConflictError)):
        _decide(conn, clock, CREATOR, idempotency_key="idem-key-0000009")
    row = conn.execute("SELECT decided_by FROM decisions").fetchall()
    assert [r["decided_by"] for r in row] == [OTHER]
