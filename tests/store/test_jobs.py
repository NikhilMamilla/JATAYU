"""Job queue tests: enqueue, claim, heartbeat, sweep, retry limit. master.md 8.6."""

from __future__ import annotations

import sqlite3
from datetime import timedelta

import pytest
from tests.store.conftest import FakeClock

from saakshya.store import db, jobs
from saakshya.store.jobs import WrongWorkerError
from saakshya.store.repos import cases

pytestmark = pytest.mark.unit

_CASE_ID = "CASE-JOBS01"


@pytest.fixture(autouse=True)
def _seed_case(conn: sqlite3.Connection, clock: FakeClock) -> None:
    with db.transaction(conn):
        cases.insert_case(
            conn,
            case_id=_CASE_ID,
            applicant_name="Jobs Co",
            created_by="user-1",
            synthetic=True,
            at=clock.now(),
        )


def test_enqueue_returns_existing_active_job_without_duplicating(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    with db.transaction(conn):
        first = jobs.enqueue(conn, case_id=_CASE_ID, run_no=1, max_attempts=5, at=clock.now())
        second = jobs.enqueue(conn, case_id=_CASE_ID, run_no=1, max_attempts=5, at=clock.now())
    assert first == second
    rows = conn.execute("SELECT COUNT(*) AS n FROM jobs WHERE case_id = ?", (_CASE_ID,)).fetchone()
    assert rows["n"] == 1


def test_claim_next_marks_running_and_sets_locked_by(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    with db.transaction(conn):
        job_id = jobs.enqueue(conn, case_id=_CASE_ID, run_no=1, max_attempts=5, at=clock.now())
    with db.transaction(conn):
        claimed = jobs.claim_next(conn, worker_id="worker-1", at=clock.now())
    assert claimed is not None
    assert claimed.job_id == job_id
    assert claimed.status == "RUNNING"
    assert claimed.locked_by == "worker-1"


def test_claim_next_returns_none_when_nothing_claimable(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    with db.transaction(conn):
        claimed = jobs.claim_next(conn, worker_id="worker-1", at=clock.now())
    assert claimed is None


def test_two_workers_claiming_concurrently_exactly_one_gets_the_job(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    with db.transaction(conn):
        jobs.enqueue(conn, case_id=_CASE_ID, run_no=1, max_attempts=5, at=clock.now())
    with db.transaction(conn):
        first = jobs.claim_next(conn, worker_id="worker-1", at=clock.now())
    with db.transaction(conn):
        second = jobs.claim_next(conn, worker_id="worker-2", at=clock.now())
    assert first is not None
    assert second is None


def test_heartbeat_from_wrong_worker_is_rejected(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    with db.transaction(conn):
        job_id = jobs.enqueue(conn, case_id=_CASE_ID, run_no=1, max_attempts=5, at=clock.now())
        jobs.claim_next(conn, worker_id="worker-1", at=clock.now())
    with pytest.raises(WrongWorkerError), db.transaction(conn):
        jobs.heartbeat(conn, job_id, worker_id="worker-2", at=clock.now())


def test_heartbeat_from_right_worker_succeeds(conn: sqlite3.Connection, clock: FakeClock) -> None:
    with db.transaction(conn):
        job_id = jobs.enqueue(conn, case_id=_CASE_ID, run_no=1, max_attempts=5, at=clock.now())
        jobs.claim_next(conn, worker_id="worker-1", at=clock.now())
    with db.transaction(conn):
        jobs.heartbeat(conn, job_id, worker_id="worker-1", at=clock.now())
    row = conn.execute("SELECT heartbeat_at FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
    assert row["heartbeat_at"] is not None


def test_complete_marks_succeeded(conn: sqlite3.Connection, clock: FakeClock) -> None:
    with db.transaction(conn):
        job_id = jobs.enqueue(conn, case_id=_CASE_ID, run_no=1, max_attempts=5, at=clock.now())
        jobs.claim_next(conn, worker_id="worker-1", at=clock.now())
    with db.transaction(conn):
        jobs.complete(conn, job_id, worker_id="worker-1", status="SUCCEEDED", at=clock.now())
    row = conn.execute("SELECT status FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
    assert row["status"] == "SUCCEEDED"


def test_sweep_requeues_a_stale_running_job_with_attempts_remaining(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    with db.transaction(conn):
        job_id = jobs.enqueue(conn, case_id=_CASE_ID, run_no=1, max_attempts=5, at=clock.now())
        jobs.claim_next(conn, worker_id="worker-1", at=clock.now())
    far_future = clock.now() + timedelta(seconds=120)
    with db.transaction(conn):
        touched = jobs.sweep_abandoned(conn, at=far_future, abandoned_after_s=60, max_attempts=5)
    assert job_id in touched
    row = conn.execute(
        "SELECT status, attempt, locked_by FROM jobs WHERE job_id = ?", (job_id,)
    ).fetchone()
    assert row["status"] == "QUEUED"
    assert row["attempt"] == 2
    assert row["locked_by"] is None
    event = conn.execute(
        "SELECT action, actor_kind, case_id, run_no, subject_ref FROM audit_log "
        "ORDER BY seq DESC LIMIT 1"
    ).fetchone()
    assert event["action"] == "JOB_REQUEUED"
    assert event["actor_kind"] == "SYSTEM"
    assert event["case_id"] == _CASE_ID
    assert event["run_no"] == 1
    assert event["subject_ref"] == job_id


def test_sweep_abandons_a_job_that_exhausted_its_attempts(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    with db.transaction(conn):
        job_id = jobs.enqueue(conn, case_id=_CASE_ID, run_no=1, max_attempts=1, at=clock.now())
        jobs.claim_next(conn, worker_id="worker-1", at=clock.now())
    far_future = clock.now() + timedelta(seconds=120)
    with db.transaction(conn):
        jobs.sweep_abandoned(conn, at=far_future, abandoned_after_s=60, max_attempts=1)
    row = conn.execute("SELECT status FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
    assert row["status"] == "ABANDONED"
    event = conn.execute(
        "SELECT action, actor_kind, subject_ref FROM audit_log ORDER BY seq DESC LIMIT 1"
    ).fetchone()
    assert event["action"] == "JOB_ABANDONED"
    assert event["actor_kind"] == "SYSTEM"
    assert event["subject_ref"] == job_id


def test_sweep_writes_one_audit_event_per_touched_job(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    other_case_id = "CASE-JOBS02"
    with db.transaction(conn):
        cases.insert_case(
            conn,
            case_id=other_case_id,
            applicant_name="Jobs Co 2",
            created_by="user-1",
            synthetic=True,
            at=clock.now(),
        )
        jobs.enqueue(conn, case_id=_CASE_ID, run_no=1, max_attempts=5, at=clock.now())
        jobs.enqueue(conn, case_id=other_case_id, run_no=1, max_attempts=5, at=clock.now())
        jobs.claim_next(conn, worker_id="worker-1", at=clock.now())
        jobs.claim_next(conn, worker_id="worker-2", at=clock.now())
    far_future = clock.now() + timedelta(seconds=120)
    with db.transaction(conn):
        touched = jobs.sweep_abandoned(conn, at=far_future, abandoned_after_s=60, max_attempts=5)
    assert len(touched) == 2
    count = conn.execute(
        "SELECT COUNT(*) AS n FROM audit_log WHERE action = 'JOB_REQUEUED'"
    ).fetchone()
    assert count["n"] == 2


def test_sweep_leaves_a_healthy_running_job_alone(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    with db.transaction(conn):
        job_id = jobs.enqueue(conn, case_id=_CASE_ID, run_no=1, max_attempts=5, at=clock.now())
        jobs.claim_next(conn, worker_id="worker-1", at=clock.now())
    with db.transaction(conn):
        touched = jobs.sweep_abandoned(conn, at=clock.now(), abandoned_after_s=60, max_attempts=5)
    assert touched == ()
    row = conn.execute("SELECT status FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
    assert row["status"] == "RUNNING"
