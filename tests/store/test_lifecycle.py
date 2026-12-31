"""Lifecycle happy-path tests."""

from __future__ import annotations

import sqlite3
import tempfile
import threading
from pathlib import Path

import pytest
from tests.store.conftest import FakeClock
from tests.store.policy_seed import SEEDED_RULES, seed_passing_hard_result
from tests.store.sealed import sealed, stored_hashes

from saakshya.contracts.audit import ActorKind, AuditAction
from saakshya.contracts.cam import CamSentence, CamVersion
from saakshya.contracts.case import CaseRecord
from saakshya.contracts.decision import DecisionRequest
from saakshya.contracts.documents import Document
from saakshya.contracts.enums import AgentName as _AgentName
from saakshya.contracts.enums import (
    BlockerClass,
    CaseStatus,
    DocType,
    ObjectionStatus,
    Role,
    Severity,
)
from saakshya.contracts.objections import Objection
from saakshya.contracts.proposal import LoanProposal
from saakshya.contracts.risk import RiskGrade
from saakshya.store import db, lifecycle
from saakshya.store.repos import audit_log, cam_versions, proposals, users
from saakshya.store.repos import cases as cases_repo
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


def test_start_run_unknown_case_raises(conn: sqlite3.Connection, clock: FakeClock) -> None:
    with pytest.raises(ValueError, match="no such case"):
        lifecycle.start_run(conn, clock, "CASE-DOES-NOT-EXIST", request_id="req-1")


@pytest.mark.parametrize(
    "status",
    [
        CaseStatus.QUEUED,
        CaseStatus.RUNNING,
        CaseStatus.AWAITING_APPROVAL,
        CaseStatus.APPROVED,
        CaseStatus.REJECTED,
    ],
)
def test_start_run_refuses_a_non_startable_status(
    conn: sqlite3.Connection, clock: FakeClock, status: CaseStatus
) -> None:
    """Request 5d: `start_run` must refuse any status not in `RUN_STARTABLE` (DRAFT, UPLOADED,
    SENT_BACK, AGENT_FAILED, NEEDS_DOCS, INTERRUPTED), checked inside its own transaction."""
    case = lifecycle.create_case(
        conn, clock, applicant_name="Run Co", created_by="user-1", request_id="req-1"
    )
    with db.transaction(conn):
        cases_repo.update_case_status(
            conn, case_id=case.case_id, status=status, current_run_no=None, at=clock.now()
        )
    with pytest.raises(lifecycle.RunNotStartableError):
        lifecycle.start_run(conn, clock, case.case_id, request_id="req-2")


@pytest.mark.parametrize(
    "status",
    [
        CaseStatus.DRAFT,
        CaseStatus.UPLOADED,
        CaseStatus.SENT_BACK,
        CaseStatus.AGENT_FAILED,
        CaseStatus.NEEDS_DOCS,
        CaseStatus.INTERRUPTED,
    ],
)
def test_start_run_allows_every_run_startable_status(
    conn: sqlite3.Connection, clock: FakeClock, status: CaseStatus
) -> None:
    case = lifecycle.create_case(
        conn, clock, applicant_name="Run Co", created_by="user-1", request_id="req-1"
    )
    with db.transaction(conn):
        cases_repo.update_case_status(
            conn, case_id=case.case_id, status=status, current_run_no=None, at=clock.now()
        )
    updated = lifecycle.start_run(conn, clock, case.case_id, request_id="req-2")
    assert updated.status.value == "QUEUED"


def test_start_run_concurrent_calls_exactly_one_wins() -> None:
    """Request 5d's race case: 8 threads call `start_run` for the same DRAFT case at once.
    `BEGIN IMMEDIATE` serialises them, so exactly 1 sees DRAFT and succeeds; the other 7 see
    QUEUED (once the first commits) and raise `RunNotStartableError` — never two `RUN` rows."""
    with tempfile.TemporaryDirectory() as tmp:
        path = str(Path(tmp) / "start_run_race.sqlite3")
        conn_a = db.connect_and_migrate(path, busy_timeout_ms=5000)
        case = lifecycle.create_case(
            conn_a, FakeClock(), applicant_name="Race Co", created_by="user-1", request_id="req-1"
        )
        conn_a.close()

        results: list[object] = []

        def _attempt(worker: str) -> None:
            conn = db.connect(path, busy_timeout_ms=5000)
            try:
                record = lifecycle.start_run(
                    conn, FakeClock(), case.case_id, request_id=f"req-{worker}"
                )
                results.append(record)
            except Exception as exc:
                results.append(exc)
            finally:
                conn.close()

        workers = [f"w{i}" for i in range(8)]
        threads = [threading.Thread(target=_attempt, args=(w,)) for w in workers]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        successes = [r for r in results if isinstance(r, CaseRecord)]
        errors = [r for r in results if isinstance(r, lifecycle.RunNotStartableError)]
        assert len(successes) == 1
        assert len(errors) == 7


def test_list_cases_returns_created_cases(conn: sqlite3.Connection, clock: FakeClock) -> None:
    lifecycle.create_case(conn, clock, applicant_name="A", created_by="user-1", request_id="req-1")
    lifecycle.create_case(conn, clock, applicant_name="B", created_by="user-1", request_id="req-2")
    assert len(lifecycle.list_cases(conn)) == 2


def test_the_list_and_the_count_agree_for_every_status(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    made = [
        lifecycle.create_case(
            conn, clock, applicant_name="A", created_by="user-1", request_id=f"req-{n}"
        ).case_id
        for n in range(5)
    ]
    conn.execute("UPDATE cases SET status = 'APPROVED' WHERE case_id IN (?, ?)", made[:2])
    conn.execute("UPDATE cases SET removed_at = 'x' WHERE case_id = ?", (made[4],))
    assert lifecycle.count_cases(conn) == len(lifecycle.list_cases(conn)) == 4
    for status, count in ((CaseStatus.APPROVED, 2), (CaseStatus.DRAFT, 2), (CaseStatus.RUNNING, 0)):
        listed = lifecycle.list_cases(conn, status=status)
        assert lifecycle.count_cases(conn, status=status) == len(listed) == count
        assert all(c.status is status for c in listed)
    assert len(lifecycle.list_cases(conn, status=CaseStatus.APPROVED, limit=1, offset=1)) == 1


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


def test_start_run_enqueues_a_job(conn: sqlite3.Connection, clock: FakeClock) -> None:
    case = lifecycle.create_case(
        conn, clock, applicant_name="Queue Co", created_by="user-1", request_id="req-1"
    )
    lifecycle.start_run(conn, clock, case.case_id, request_id="req-2")
    row = conn.execute(
        "SELECT status FROM jobs WHERE case_id = ? AND run_no = 1", (case.case_id,)
    ).fetchone()
    assert row is not None
    assert row["status"] == "QUEUED"


def test_begin_run_pins_policy_hash_and_sets_running(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case = lifecycle.create_case(
        conn, clock, applicant_name="Begin Co", created_by="user-1", request_id="req-1"
    )
    lifecycle.start_run(conn, clock, case.case_id, request_id="req-2")
    updated = lifecycle.begin_run(
        conn, clock, case.case_id, 1, policy_hash="a" * 64, request_id="req-3"
    )
    assert updated.status == CaseStatus.RUNNING
    run = cases_repo.get_run(conn, case.case_id, 1)
    assert run is not None
    assert run.status == "RUNNING"
    assert run.policy_hash == "a" * 64


def _status_changes(conn: sqlite3.Connection, case_id: str) -> int:
    return sum(
        e.action == AuditAction.CASE_STATUS_CHANGED for e in lifecycle.list_audit(conn, case_id)
    )


def test_begin_run_audits_the_move_to_running_once(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """Hardening 42: the event records a change of status, so a second call for a case that is
    already RUNNING (a requeued job) writes nothing new, and the run row and the case row stay
    as they were."""
    case = lifecycle.create_case(
        conn, clock, applicant_name="Twice Co", created_by="user-1", request_id="req-1"
    )
    lifecycle.start_run(conn, clock, case.case_id, request_id="req-2")
    first = lifecycle.begin_run(
        conn, clock, case.case_id, 1, policy_hash="a" * 64, request_id="req-3"
    )
    assert _status_changes(conn, case.case_id) == 1
    again = lifecycle.begin_run(
        conn, clock, case.case_id, 1, policy_hash="a" * 64, request_id="req-4"
    )
    assert _status_changes(conn, case.case_id) == 1
    assert again.status == CaseStatus.RUNNING
    assert again.current_run_no == first.current_run_no == 1
    assert lifecycle.verify_audit_chain(conn) is None


def test_reach_human_gate_sets_awaiting_approval_and_finishes_run(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case = lifecycle.create_case(
        conn, clock, applicant_name="Gate Co", created_by="user-1", request_id="req-1"
    )
    lifecycle.start_run(conn, clock, case.case_id, request_id="req-2")
    lifecycle.begin_run(conn, clock, case.case_id, 1, policy_hash="a" * 64, request_id="req-3")
    updated = lifecycle.reach_human_gate(conn, clock, case.case_id, 1, request_id="req-4")
    assert updated.status == CaseStatus.AWAITING_APPROVAL
    run = cases_repo.get_run(conn, case.case_id, 1)
    assert run is not None
    assert run.status == "SUCCEEDED"
    assert run.finished_at is not None
    events = lifecycle.list_audit(conn, case.case_id)
    assert events[0].action == AuditAction.RUN_COMPLETED


def test_fail_run_writes_hard_objection_and_sets_agent_failed(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case = lifecycle.create_case(
        conn, clock, applicant_name="Fail Co", created_by="user-1", request_id="req-1"
    )
    lifecycle.start_run(conn, clock, case.case_id, request_id="req-2")
    lifecycle.begin_run(conn, clock, case.case_id, 1, policy_hash="a" * 64, request_id="req-3")
    updated = lifecycle.fail_run(
        conn, clock, case.case_id, 1, failed_agent=_AgentName.CASH_FLOW, request_id="req-4"
    )
    assert updated.status == CaseStatus.AGENT_FAILED
    run = cases_repo.get_run(conn, case.case_id, 1)
    assert run is not None
    assert run.status == "FAILED"
    objection = objections_repo.get_objection(
        conn, "OBJ-AGENT-FAILED-" + case.case_id + "-1-cash_flow"
    )
    assert objection is not None
    assert objection.blocker_class == BlockerClass.HARD
    assert objection.status == ObjectionStatus.OPEN
    # The run is no longer live (case.status is now AGENT_FAILED, not RUNNING): a second call
    # for the same run is a stale/duplicate call, refused by the transition guard
    # (tests/store/test_run_transition_guards.py) rather than silently replayed. Nothing new is
    # written — the objection count stays at 1.
    with pytest.raises(lifecycle.StaleRunError):
        lifecycle.fail_run(
            conn, clock, case.case_id, 1, failed_agent=_AgentName.CASH_FLOW, request_id="req-5"
        )
    rows = conn.execute("SELECT COUNT(*) AS n FROM objections").fetchone()
    assert rows["n"] == 1


def test_submit_decision_calls_finalize_decision(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case = lifecycle.create_case(
        conn, clock, applicant_name="Submit Co", created_by="user-1", request_id="req-1"
    )
    with db.transaction(conn):
        cases_repo.update_case_status(
            conn,
            case_id=case.case_id,
            status=CaseStatus.AWAITING_APPROVAL,
            current_run_no=1,
            at=clock.now(),
        )
        proposals.insert_proposal(
            conn,
            sealed(
                LoanProposal(
                    proposal_id="PROP-LC1",
                    case_id=case.case_id,
                    run_no=1,
                    amount_paise=5_00_000,
                    tenure_months=6,
                    emi_paise=90_000,
                    rate_bps=1100,
                    binding_constraint="REQUESTED",
                    risk_grade=RiskGrade.A,
                    sanctionable=True,
                    rounding_unit_paise=1_00_000,
                    proposal_hash="d" * 64,
                )
            ),
            at=clock.now(),
        )
        cam_versions.insert_cam_version(
            conn,
            sealed(
                CamVersion(
                    cam_id="CAM-LC1",
                    case_id=case.case_id,
                    run_no=1,
                    version_no=1,
                    sentences=(
                        CamSentence(
                            sentence_id="SENT-LC1",
                            section="summary",
                            claim_ids=("CLAIM-1",),
                            template="x",
                            rendered_text="x",
                        ),
                    ),
                    deleted_count=0,
                    cam_hash="e" * 64,
                )
            ),
            at=clock.now(),
        )
        seed_passing_hard_result(conn, case.case_id, 1, clock.now())
        users.insert_user(
            conn,
            user_id="officer-lc1",
            username="officer-lc1",
            password_hash="x",
            role=Role.OFFICER,
            at=clock.now(),
        )
    request = DecisionRequest(
        case_id=case.case_id,
        kind="APPROVE",
        case_version=2,
        run_no=1,
        **stored_hashes(conn, case.case_id),
        idempotency_key="idem-key-submit-001",
    )
    decision = lifecycle.submit_decision(
        conn, clock, request, "officer-lc1", request_id="req-2", required_rule_ids=SEEDED_RULES
    )
    assert decision.kind.value == "APPROVE"
    updated = lifecycle.get_status(conn, case.case_id)
    assert updated is not None
    assert updated.status.value == "APPROVED"


def test_create_user_writes_user_and_audit_event_together(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    user_id = lifecycle.create_user(
        conn,
        clock,
        username="first-admin",
        password_hash="hashed-secret",
        role=Role.ADMIN,
        created_by=None,
        request_id="req-create-user-1",
    )
    stored = users.get_by_id(conn, user_id)
    assert stored is not None and stored.username == "first-admin"
    (event,) = [
        e for e in audit_log.list_recent(conn, limit=50) if e.action == AuditAction.USER_CREATED
    ]
    assert event.subject_ref == user_id
    assert event.actor_kind == ActorKind.SYSTEM
    assert lifecycle.verify_audit_chain(conn) is None


def test_create_user_payload_never_carries_password_or_hash(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    lifecycle.create_user(
        conn,
        clock,
        username="no-leak-admin",
        password_hash="super-secret-hash",
        role=Role.ADMIN,
        created_by=None,
        request_id="req-create-user-2",
    )
    (event,) = [
        e for e in audit_log.list_recent(conn, limit=50) if e.action == AuditAction.USER_CREATED
    ]
    dumped = event.model_dump_json()
    assert "super-secret-hash" not in dumped
    assert "password" not in dumped


def test_create_user_duplicate_username_leaves_no_row_or_audit_event(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    lifecycle.create_user(
        conn,
        clock,
        username="dup-user",
        password_hash="x",
        role=Role.OFFICER,
        created_by=None,
        request_id="req-create-user-3",
    )
    before = len(audit_log.list_recent(conn, limit=50))
    with pytest.raises(lifecycle.DuplicateUsernameError):
        lifecycle.create_user(
            conn,
            clock,
            username="dup-user",
            password_hash="y",
            role=Role.OFFICER,
            created_by="some-admin",
            request_id="req-create-user-4",
        )
    after = len(audit_log.list_recent(conn, limit=50))
    assert after == before
    assert lifecycle.verify_audit_chain(conn) is None


def test_create_user_requires_created_by_after_the_first_user(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    lifecycle.create_user(
        conn,
        clock,
        username="bootstrap-admin",
        password_hash="x",
        role=Role.ADMIN,
        created_by=None,
        request_id="req-create-user-5",
    )
    with pytest.raises(lifecycle.CreatedByRequiredError):
        lifecycle.create_user(
            conn,
            clock,
            username="second-user",
            password_hash="y",
            role=Role.OFFICER,
            created_by=None,
            request_id="req-create-user-6",
        )
    second = lifecycle.create_user(
        conn,
        clock,
        username="second-user",
        password_hash="y",
        role=Role.OFFICER,
        created_by="bootstrap-admin",
        request_id="req-create-user-7",
    )
    assert users.get_by_id(conn, second) is not None
