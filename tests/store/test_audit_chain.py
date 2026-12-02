"""Audit hash chain: append, verify, and a tamper test (master.md 8.4)."""

from __future__ import annotations

import sqlite3

import pytest
from tests.store.conftest import FakeClock

from saakshya.contracts.audit import ActorKind, AuditAction, compute_audit_hash
from saakshya.store import audit_chain, db

pytestmark = pytest.mark.unit


def test_append_event_chains_to_previous_hash(conn: sqlite3.Connection, clock: FakeClock) -> None:
    with db.transaction(conn):
        first = audit_chain.append_event(
            conn,
            action=AuditAction.CASE_CREATED,
            actor_kind=ActorKind.USER,
            actor_user_id="user-1",
            case_id="CASE-1",
            request_id="req-1",
            at=clock.now(),
        )
    assert first.seq == 1
    assert first.prev_hash is None

    with db.transaction(conn):
        second = audit_chain.append_event(
            conn,
            action=AuditAction.RUN_STARTED,
            actor_kind=ActorKind.SYSTEM,
            case_id="CASE-1",
            run_no=1,
            request_id="req-2",
            at=clock.now(),
        )
    assert second.seq == 2
    assert second.prev_hash == first.hash
    assert second.hash == compute_audit_hash(
        first.hash,
        {
            "seq": 2,
            "action": "RUN_STARTED",
            "actor_kind": "SYSTEM",
            "actor_user_id": None,
            "case_id": "CASE-1",
            "run_no": 1,
            "subject_ref": None,
            "error_code": None,
            "request_id": "req-2",
            "client_ip": None,
            "at": second.at.isoformat(),
        },
    )


def test_verify_chain_ok_on_untampered_log(conn: sqlite3.Connection, clock: FakeClock) -> None:
    with db.transaction(conn):
        for i in range(5):
            audit_chain.append_event(
                conn,
                action=AuditAction.CASE_CREATED,
                actor_kind=ActorKind.USER,
                actor_user_id=f"user-{i}",
                request_id=f"req-{i}",
                at=clock.now(),
            )
    assert audit_chain.verify_chain(conn) is None


def test_verify_chain_detects_tampering(conn: sqlite3.Connection, clock: FakeClock) -> None:
    with db.transaction(conn):
        audit_chain.append_event(
            conn,
            action=AuditAction.CASE_CREATED,
            actor_kind=ActorKind.USER,
            actor_user_id="user-1",
            request_id="req-1",
            at=clock.now(),
        )
        audit_chain.append_event(
            conn,
            action=AuditAction.RUN_STARTED,
            actor_kind=ActorKind.SYSTEM,
            request_id="req-2",
            at=clock.now(),
        )
    assert audit_chain.verify_chain(conn) is None

    # The table's own BEFORE UPDATE trigger blocks tampering through normal SQL (proven by
    # test_db.test_audit_log_is_append_only); to prove verify_chain actually detects a break,
    # drop that trigger in this temp database and mutate a row directly, exactly as master.md
    # 8.4 prescribes for the tamper test.
    conn.execute("DROP TRIGGER audit_log_no_update")
    conn.execute("UPDATE audit_log SET actor_user_id = 'attacker' WHERE seq = 1")
    broken_seq = audit_chain.verify_chain(conn)
    assert broken_seq == 1


def test_append_event_rolls_back_with_the_caller(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """An audit write happens inside the caller's transaction, so if anything else in that
    transaction fails, the audit row is rolled back too (master.md 8.4's fault-injection
    requirement, exercised here without mocking: a second statement that violates a
    constraint)."""
    with pytest.raises(sqlite3.IntegrityError), db.transaction(conn):
        audit_chain.append_event(
            conn,
            action=AuditAction.CASE_CREATED,
            actor_kind=ActorKind.USER,
            request_id="req-1",
            at=clock.now(),
        )
        conn.execute("INSERT INTO cases (case_id) VALUES (NULL)")  # violates NOT NULL
    assert audit_chain.verify_chain(conn) is None
    rows = conn.execute("SELECT COUNT(*) AS n FROM audit_log").fetchone()
    assert rows["n"] == 0
