"""Lifecycle happy-path tests, scoped to Task B (no `submit_decision`, no job queue)."""

from __future__ import annotations

import sqlite3

import pytest
from tests.store.conftest import FakeClock

from saakshya.contracts.audit import ActorKind, AuditAction
from saakshya.contracts.documents import Document
from saakshya.contracts.enums import AgentName as _AgentName
from saakshya.contracts.enums import BlockerClass, DocType, ObjectionStatus, Severity
from saakshya.contracts.objections import Objection
from saakshya.store import db, lifecycle
from saakshya.store.repos import objections as objections_repo

pytestmark = pytest.mark.unit


def test_create_case_then_get_status(conn: sqlite3.Connection, clock: FakeClock) -> None:
    case = lifecycle.create_case(
        conn, clock, applicant_name="Happy Path Co", created_by="user-1", request_id="req-1"
    )
    assert case.status.value == "DRAFT"
    fetched = lifecycle.get_status(conn, case.case_id)
    assert fetched == case
    events = lifecycle.list_audit(conn, case.case_id)
    assert [e.action for e in events] == [AuditAction.CASE_CREATED]


def test_register_document_is_idempotent_and_audited_once(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case = lifecycle.create_case(
        conn, clock, applicant_name="Doc Co", created_by="user-1", request_id="req-1"
    )
    document = Document(
        doc_id="DOC-LC1",
        case_id=case.case_id,
        sha256="e" * 64,
        doc_type=DocType.BANK_STATEMENT,
        page_count=1,
        size_bytes=1,
    )
    lifecycle.register_document(conn, clock, document, actor_user_id="user-1", request_id="req-2")
    lifecycle.register_document(conn, clock, document, actor_user_id="user-1", request_id="req-3")
    events = lifecycle.list_audit(conn, case.case_id)
    assert [e.action for e in events] == [AuditAction.DOCUMENT_REGISTERED, AuditAction.CASE_CREATED]


def test_start_run_creates_run_and_sets_queued(conn: sqlite3.Connection, clock: FakeClock) -> None:
    case = lifecycle.create_case(
        conn, clock, applicant_name="Run Co", created_by="user-1", request_id="req-1"
    )
    updated = lifecycle.start_run(conn, clock, case.case_id, request_id="req-2")
    assert updated.status.value == "QUEUED"
    assert updated.current_run_no == 1
    second = lifecycle.start_run(conn, clock, case.case_id, request_id="req-3")
    assert second.current_run_no == 2


def test_start_run_unknown_case_raises(conn: sqlite3.Connection, clock: FakeClock) -> None:
    with pytest.raises(ValueError, match="no such case"):
        lifecycle.start_run(conn, clock, "CASE-DOES-NOT-EXIST", request_id="req-1")


def test_list_cases_returns_created_cases(conn: sqlite3.Connection, clock: FakeClock) -> None:
    lifecycle.create_case(conn, clock, applicant_name="A", created_by="user-1", request_id="req-1")
    lifecycle.create_case(conn, clock, applicant_name="B", created_by="user-1", request_id="req-2")
    assert len(lifecycle.list_cases(conn)) == 2


def test_get_review_packet_is_none_without_a_proposal(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case = lifecycle.create_case(
        conn, clock, applicant_name="No Proposal Co", created_by="user-1", request_id="req-1"
    )
    lifecycle.start_run(conn, clock, case.case_id, request_id="req-2")
    assert lifecycle.get_review_packet(conn, case.case_id) is None


def test_answer_objection_clears_an_overridable_objection(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case = lifecycle.create_case(
        conn, clock, applicant_name="Objection Co", created_by="user-1", request_id="req-1"
    )
    lifecycle.start_run(conn, clock, case.case_id, request_id="req-2")
    objection = Objection(
        objection_id="OBJ-LC1",
        code="AGENT_FAILED",
        severity=Severity.MEDIUM,
        blocker_class=BlockerClass.OVERRIDABLE,
        owner_agent=_AgentName.FRAUD,
        raised_by=_AgentName.CHALLENGER,
        summary="agent failed, needs review",
        status=ObjectionStatus.OPEN,
    )
    with db.transaction(conn):
        objections_repo.insert_objection(conn, case.case_id, 1, objection, at=clock.now())
    updated = lifecycle.answer_objection(
        conn,
        clock,
        objection_id="OBJ-LC1",
        answer_text="reviewed, ok",
        answered_by="officer-1",
        request_id="req-3",
    )
    assert updated.status == ObjectionStatus.CLEARED
    assert updated.answered_by == "officer-1"


def test_answer_objection_rejects_hard_objection(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case = lifecycle.create_case(
        conn, clock, applicant_name="Hard Co", created_by="user-1", request_id="req-1"
    )
    lifecycle.start_run(conn, clock, case.case_id, request_id="req-2")
    objection = Objection(
        objection_id="OBJ-LC2",
        code="AGENT_FAILED",
        severity=Severity.CRITICAL,
        blocker_class=BlockerClass.HARD,
        owner_agent=_AgentName.FRAUD,
        raised_by=_AgentName.CHALLENGER,
        summary="hard failure",
        status=ObjectionStatus.OPEN,
    )
    with db.transaction(conn):
        objections_repo.insert_objection(conn, case.case_id, 1, objection, at=clock.now())
    with pytest.raises(ValueError, match="CLEARED"):
        lifecycle.answer_objection(
            conn,
            clock,
            objection_id="OBJ-LC2",
            answer_text="trying anyway",
            answered_by="officer-1",
            request_id="req-3",
        )


def test_verify_audit_chain_ok_through_lifecycle_calls(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    lifecycle.create_case(
        conn, clock, applicant_name="Chain Co", created_by="user-1", request_id="req-1"
    )
    assert lifecycle.verify_audit_chain(conn) is None


def test_audit_auth_event_records_login(conn: sqlite3.Connection, clock: FakeClock) -> None:
    event = lifecycle.audit_auth_event(
        conn,
        clock,
        action=AuditAction.AUTH_LOGIN_SUCCEEDED,
        actor_kind=ActorKind.USER,
        actor_user_id="user-1",
        subject_ref=None,
        request_id="req-1",
        client_ip="127.0.0.1",
    )
    assert event.action == AuditAction.AUTH_LOGIN_SUCCEEDED
    assert lifecycle.verify_audit_chain(conn) is None
