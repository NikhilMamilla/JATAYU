"""The worker: claim one job, run the graph to completion, mark the job done or failed.

Owner: Nikhil. Allowed imports: contracts, store, llm, kernel, ingestion, agents.

A crash mid-run leaves the job `RUNNING`: there is no mid-graph checkpoint to resume from
(`graph.py`'s module docstring), so recovery is `jobs.sweep_abandoned` requeuing the job from
scratch, safe because every write along the way is idempotent on its own id (D9 condition 2).

CCR-001 decision Q10: the heartbeat runs on its own thread and never depends on what the graph
(including, eventually, an ingestion child process) is doing — a slow or stuck node must not
starve the heartbeat and get the job wrongly reclaimed by `sweep_abandoned`. `sqlite3`
connections are bound to the thread that opened them (not just to "one thread at a time" —
`store/db.py`'s own one-connection-per-thread rule), so the heartbeat thread cannot be handed a
connection the caller already opened: it opens its own, against `heartbeat_database`, the same
database path the caller's own `conn` points at. Passing `heartbeat_database=None` (the default)
runs with no heartbeat thread at all, matching this function's behaviour before this change.

The ingestion child process's own hard timeout and `E-ING` timeout code (CCR-001 Q10) are not
wired here: no node in `graph.py` invokes ingestion yet (`registry.py`'s fallback stands in for
every agent, and `AgentContext` carries no ingestion port) — that is Hansika's ingestion module
landing, not an orchestrator change, and is not fabricated as done.

Approval-invariant hole fix, Part 3 (2026-12-03, DECISIONS_LOG): `graph.run_once` can now raise
`lifecycle.StaleRunError` (a late/duplicate job replaying a run the case has already moved past
— Part 1's transition guards). That is not a bug: the job is completed `SUCCEEDED` with
`error_code="SUPERSEDED"`, never retried. The heartbeat loop also now tracks two things of its
own, neither of them this function's business until the loop stops: a rejected heartbeat (the
lock is no longer ours) or a `sqlite3.Error` sets `lost_ownership`, which this function checks
right after `graph.run_once` returns — if set, the job is left exactly as it is (not marked
complete) and `False` is returned, because the sweeper (and possibly another worker already)
owns it now. `heartbeat_max_total_s` (ADR 0003/D9 condition 3's mitigation, since no real
per-agent wall-clock timeout exists — ``guarded.py``'s own docstring) stops the loop renewing
past that long, so a genuinely hung node cannot hold `sweep_abandoned` off forever; it does not
by itself imply lost ownership, since the main thread may still legitimately hold the lock when
the node finally returns.
"""

from __future__ import annotations

import sqlite3
import threading
import time

import structlog

from saakshya.contracts.ids import JobId
from saakshya.contracts.ports import Clock, IngestionPort
from saakshya.kernel.policy import PolicyBundle
from saakshya.orchestrator import graph
from saakshya.store import db, jobs, lifecycle
from saakshya.store.repos import cases

log = structlog.get_logger(__name__)

DEFAULT_HEARTBEAT_INTERVAL_S = 5.0
DEFAULT_HEARTBEAT_MAX_TOTAL_S = 15 * 60.0


def _heartbeat_loop(
    heartbeat_database: str,
    clock: Clock,
    *,
    job_id: JobId,
    worker_id: str,
    interval_s: float,
    max_total_s: float,
    stop: threading.Event,
    lost_ownership: threading.Event,
) -> None:
    heartbeat_conn = db.connect(heartbeat_database)
    started = time.monotonic()
    try:
        while not stop.wait(interval_s):
            if time.monotonic() - started >= max_total_s:
                log.info("worker.heartbeat_cap_reached", job_id=job_id, max_total_s=max_total_s)
                return
            try:
                with db.transaction(heartbeat_conn):
                    jobs.heartbeat(heartbeat_conn, job_id, worker_id=worker_id, at=clock.now())
            except (jobs.WrongWorkerError, sqlite3.Error) as exc:
                log.warning(
                    "worker.heartbeat_lost_ownership", job_id=job_id, error_type=type(exc).__name__
                )
                lost_ownership.set()
                return
    finally:
        heartbeat_conn.close()


def run_one_job(
    conn: sqlite3.Connection,
    clock: Clock,
    *,
    worker_id: str,
    agents_timeout_s: dict[str, int] | None = None,
    heartbeat_database: str | None = None,
    heartbeat_interval_s: float = DEFAULT_HEARTBEAT_INTERVAL_S,
    heartbeat_max_total_s: float = DEFAULT_HEARTBEAT_MAX_TOTAL_S,
    policy_bundle: PolicyBundle | None = None,
    ingest: IngestionPort | None = None,
) -> bool:
    """Claim and run the oldest claimable job. Returns `False` if nothing was claimable, or if
    the heartbeat thread lost ownership of the job while the graph was running. The JOB's own
    `SUCCEEDED`/`FAILED` tracks whether the graph *ran to completion*, not the business outcome
    it reached: a case ending at `AGENT_FAILED` (an agent itself failed, `graph.py`'s
    `run_failed` node) is still a job that ran to completion, so it is marked `SUCCEEDED` here.
    A `lifecycle.StaleRunError` (the job was superseded by a decision or a newer run) is also
    marked `SUCCEEDED`, with `error_code="SUPERSEDED"`. Only an exception escaping the graph
    call for any other reason (a bug, a store error) marks the job `FAILED`, and is re-raised —
    the job queue's own retry/abandon policy decides what happens next, this function does not
    retry.

    `policy_bundle` is the one bundle `policy_wiring.load_active_bundle()` returned at worker
    start (it raises before any job is claimed if the policy file is invalid).

    `ingest` is the ingestion port handed to the Intake node only (`graph.run_once`); `None` (the
    default) leaves Intake without one, as before.

    `heartbeat_database`, when given, is the same database path `conn` was opened against
    (`:memory:` cannot be shared this way — a second `:memory:` connection is a separate, empty
    database). A background thread opens its own connection against it and refreshes the job's
    `heartbeat_at` every `heartbeat_interval_s` seconds while the graph runs on this thread, for
    up to `heartbeat_max_total_s` in total."""
    with db.transaction(conn):
        job = jobs.claim_next(conn, worker_id=worker_id, at=clock.now())
    if job is None:
        return False
    run = cases.get_run(conn, job.case_id, job.run_no)
    if run is None:  # pragma: no cover - defensive: a claimed job always names a real run
        raise RuntimeError(f"claimed job {job.job_id!r} names a run that does not exist")
    correlation_id = f"job-{job.job_id}"

    stop = threading.Event()
    lost_ownership = threading.Event()
    heartbeat_thread: threading.Thread | None = None
    if heartbeat_database is not None:
        heartbeat_thread = threading.Thread(
            target=_heartbeat_loop,
            kwargs={
                "heartbeat_database": heartbeat_database,
                "clock": clock,
                "job_id": job.job_id,
                "worker_id": worker_id,
                "interval_s": heartbeat_interval_s,
                "max_total_s": heartbeat_max_total_s,
                "stop": stop,
                "lost_ownership": lost_ownership,
            },
            daemon=True,
        )
        heartbeat_thread.start()

    try:
        try:
            graph.run_once(
                conn,
                clock,
                case_id=job.case_id,
                run_no=job.run_no,
                run_id=run.run_id,
                correlation_id=correlation_id,
                agents_timeout_s=agents_timeout_s,
                policy_bundle=policy_bundle,
                ingest=ingest,
            )
        except lifecycle.StaleRunError:
            if lost_ownership.is_set():
                return False
            with db.transaction(conn):
                jobs.complete(
                    conn,
                    job.job_id,
                    worker_id=worker_id,
                    status="SUCCEEDED",
                    error_code="SUPERSEDED",
                    at=clock.now(),
                )
            return True
        except Exception as exc:
            with db.transaction(conn):
                jobs.complete(
                    conn,
                    job.job_id,
                    worker_id=worker_id,
                    status="FAILED",
                    error_code=type(exc).__name__,
                    at=clock.now(),
                )
            raise
        if lost_ownership.is_set():
            return False
        with db.transaction(conn):
            jobs.complete(conn, job.job_id, worker_id=worker_id, status="SUCCEEDED", at=clock.now())
        return True
    finally:
        if heartbeat_thread is not None:
            stop.set()
            heartbeat_thread.join()
