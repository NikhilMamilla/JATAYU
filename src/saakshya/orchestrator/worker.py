"""The worker: claim one job, run the graph to completion, mark the job done or failed.

Owner: Nikhil. Allowed imports: contracts, store, llm, kernel, ingestion, agents.

A crash mid-run leaves the job `RUNNING`: there is no mid-graph checkpoint to resume from
(`graph.py`'s module docstring), so recovery is `jobs.sweep_abandoned` requeuing the job from
scratch, safe because every write along the way is idempotent on its own id (D9 condition 2).
"""

from __future__ import annotations

import sqlite3

from saakshya.contracts.ports import Clock
from saakshya.orchestrator import graph
from saakshya.store import db, jobs
from saakshya.store.repos import cases


def run_one_job(
    conn: sqlite3.Connection,
    clock: Clock,
    *,
    worker_id: str,
    agents_timeout_s: dict[str, int] | None = None,
) -> bool:
    """Claim and run the oldest claimable job. Returns `False` if nothing was claimable.
    The JOB's own `SUCCEEDED`/`FAILED` tracks whether the graph *ran to completion*, not the
    business outcome it reached: a case ending at `AGENT_FAILED` (an agent itself failed,
    `graph.py`'s `run_failed` node) is still a job that ran to completion, so it is marked
    `SUCCEEDED` here. Only an exception escaping the graph call itself (a bug, a store error)
    marks the job `FAILED`, and is re-raised — the job queue's own retry/abandon policy decides
    what happens next, this function does not retry."""
    with db.transaction(conn):
        job = jobs.claim_next(conn, worker_id=worker_id, at=clock.now())
    if job is None:
        return False
    run = cases.get_run(conn, job.case_id, job.run_no)
    if run is None:  # pragma: no cover - defensive: a claimed job always names a real run
        raise RuntimeError(f"claimed job {job.job_id!r} names a run that does not exist")
    correlation_id = f"job-{job.job_id}"
    try:
        graph.run_once(
            conn,
            clock,
            case_id=job.case_id,
            run_no=job.run_no,
            run_id=run.run_id,
            correlation_id=correlation_id,
            agents_timeout_s=agents_timeout_s,
        )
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
    with db.transaction(conn):
        jobs.complete(conn, job.job_id, worker_id=worker_id, status="SUCCEEDED", at=clock.now())
    return True
