"""The worker job queue (`jobs` table). master.md 8.6; config keys `worker.*` (`config/app.yaml`).

Owner: Nikhil. Allowed imports: contracts, stdlib only.

No contract type exists for "a job" (it is store-internal state, not a shared interface between
members) — `Job` here is this module's own plain data holder, not a pydantic model. Every
timing value (`heartbeat_s`, `abandoned_after_s`, `max_attempts`) is passed in by the caller,
never read from a config file here, matching `db.connect()`'s own `busy_timeout_ms` pattern:
the API/worker process reads `config/app.yaml` once and passes the numbers through.

`claim_next` is the one atomic operation: `UPDATE ... WHERE job_id = (SELECT ...) RETURNING *`
in a single statement, so two workers racing for the same row never both succeed (the dev
image's SQLite is 3.40.1, which supports `RETURNING`, added in 3.35 — master.md 8.1's fallback
path is not needed here).

`sweep_abandoned` appends one `JOB_REQUEUED` or `JOB_ABANDONED` audit event per job it touches,
in the same transaction as the status change (`actor_kind=SYSTEM`, no human actor). It has no
caller-supplied `request_id` (a sweep is not an API request); it synthesises one per job from
the job's own id so the audit row still carries a non-empty, job-identifying value.
"""

from __future__ import annotations

import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime

from saakshya.contracts.audit import ActorKind, AuditAction
from saakshya.contracts.ids import CaseId, JobId
from saakshya.store import audit_chain


class WrongWorkerError(ValueError):
    """Raised when a heartbeat or completion is reported by a `worker_id` that does not hold
    the job's current lock."""


@dataclass(frozen=True)
class Job:
    """One `jobs` row. Store-internal; not a contract type (see module docstring)."""

    job_id: JobId
    case_id: CaseId
    run_no: int
    kind: str
    status: str
    attempt: int
    max_attempts: int
    heartbeat_at: datetime | None
    locked_by: str | None
    available_at: datetime
    last_error_code: str | None


def _row_to_job(row: sqlite3.Row) -> Job:
    return Job(
        job_id=row["job_id"],
        case_id=row["case_id"],
        run_no=row["run_no"],
        kind=row["kind"],
        status=row["status"],
        attempt=row["attempt"],
        max_attempts=row["max_attempts"],
        heartbeat_at=datetime.fromisoformat(row["heartbeat_at"]) if row["heartbeat_at"] else None,
        locked_by=row["locked_by"],
        available_at=datetime.fromisoformat(row["available_at"]),
        last_error_code=row["last_error_code"],
    )


def enqueue(
    conn: sqlite3.Connection,
    *,
    case_id: CaseId,
    run_no: int,
    kind: str = "RUN",
    max_attempts: int,
    at: datetime,
) -> JobId:
    """Return the existing active job's id if one is already `QUEUED`/`RUNNING` for this
    `(case_id, run_no)`; otherwise insert a new `QUEUED` job and return its id. Never creates a
    duplicate active job for the same run (the table's own partial unique index backs this up).
    Must run inside the caller's transaction."""
    existing = conn.execute(
        "SELECT job_id FROM jobs WHERE case_id = ? AND run_no = ? AND status IN ('QUEUED', 'RUNNING')",
        (case_id, run_no),
    ).fetchone()
    if existing is not None:
        job_id_value: JobId = existing["job_id"]
        return job_id_value
    job_id = f"JOB-{uuid.uuid4().hex[:10].upper()}"
    conn.execute(
        "INSERT INTO jobs (job_id, case_id, run_no, kind, status, attempt, max_attempts, "
        "heartbeat_at, locked_by, available_at, last_error_code, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, 'QUEUED', 1, ?, NULL, NULL, ?, NULL, ?, ?)",
        (
            job_id,
            case_id,
            run_no,
            kind,
            max_attempts,
            at.isoformat(),
            at.isoformat(),
            at.isoformat(),
        ),
    )
    return job_id


def claim_next(conn: sqlite3.Connection, *, worker_id: str, at: datetime) -> Job | None:
    """Atomically claim the oldest claimable `QUEUED` job (`available_at <= at`) and return it
    as `RUNNING`, or `None` if nothing is claimable. Must run inside the caller's transaction
    (a `BEGIN IMMEDIATE` transaction makes two concurrent claims serialise rather than race)."""
    row = conn.execute(
        "UPDATE jobs SET status = 'RUNNING', locked_by = ?, heartbeat_at = ?, updated_at = ? "
        "WHERE job_id = ("
        "  SELECT job_id FROM jobs WHERE status = 'QUEUED' AND available_at <= ? "
        "  ORDER BY created_at LIMIT 1"
        ") "
        "RETURNING *",
        (worker_id, at.isoformat(), at.isoformat(), at.isoformat()),
    ).fetchone()
    return _row_to_job(row) if row is not None else None


def heartbeat(conn: sqlite3.Connection, job_id: JobId, *, worker_id: str, at: datetime) -> None:
    """Refresh a claimed job's `heartbeat_at`. Raises `WrongWorkerError` if `worker_id` does
    not hold the job's current lock, or the job is not `RUNNING`. Must run inside the caller's
    transaction."""
    cursor = conn.execute(
        "UPDATE jobs SET heartbeat_at = ? WHERE job_id = ? AND locked_by = ? AND status = 'RUNNING'",
        (at.isoformat(), job_id, worker_id),
    )
    if cursor.rowcount == 0:
        raise WrongWorkerError(
            f"heartbeat for job {job_id!r} rejected: worker {worker_id!r} does not hold the lock"
        )


def complete(
    conn: sqlite3.Connection,
    job_id: JobId,
    *,
    worker_id: str,
    status: str,
    error_code: str | None = None,
    at: datetime,
) -> None:
    """Mark a claimed job `SUCCEEDED` or `FAILED`. Raises `WrongWorkerError` if `worker_id`
    does not hold the job's current lock. Must run inside the caller's transaction."""
    if status not in ("SUCCEEDED", "FAILED"):
        raise ValueError(f"complete() status must be SUCCEEDED or FAILED, got {status!r}")
    cursor = conn.execute(
        "UPDATE jobs SET status = ?, last_error_code = ?, updated_at = ? "
        "WHERE job_id = ? AND locked_by = ? AND status = 'RUNNING'",
        (status, error_code, at.isoformat(), job_id, worker_id),
    )
    if cursor.rowcount == 0:
        raise WrongWorkerError(
            f"complete for job {job_id!r} rejected: worker {worker_id!r} does not hold the lock"
        )


def sweep_abandoned(
    conn: sqlite3.Connection, *, at: datetime, abandoned_after_s: int, max_attempts: int
) -> tuple[JobId, ...]:
    """Requeue any `RUNNING` job whose `heartbeat_at` is older than `abandoned_after_s`, or
    mark it `ABANDONED` if `attempt` has already reached `max_attempts`. Returns the ids of
    every job touched. Must run inside the caller's transaction."""
    cutoff = at.timestamp() - abandoned_after_s
    stale = conn.execute("SELECT * FROM jobs WHERE status = 'RUNNING'").fetchall()
    touched: list[JobId] = []
    for row in stale:
        job = _row_to_job(row)
        if job.heartbeat_at is None or job.heartbeat_at.timestamp() > cutoff:
            continue
        if job.attempt >= max_attempts:
            conn.execute(
                "UPDATE jobs SET status = 'ABANDONED', updated_at = ? WHERE job_id = ?",
                (at.isoformat(), job.job_id),
            )
            action = AuditAction.JOB_ABANDONED
        else:
            conn.execute(
                "UPDATE jobs SET status = 'QUEUED', attempt = attempt + 1, locked_by = NULL, "
                "available_at = ?, updated_at = ? WHERE job_id = ?",
                (at.isoformat(), at.isoformat(), job.job_id),
            )
            action = AuditAction.JOB_REQUEUED
        audit_chain.append_event(
            conn,
            action=action,
            actor_kind=ActorKind.SYSTEM,
            case_id=job.case_id,
            run_no=job.run_no,
            subject_ref=job.job_id,
            request_id=f"sweep-{job.job_id}",
            at=at,
        )
        touched.append(job.job_id)
    return tuple(touched)
