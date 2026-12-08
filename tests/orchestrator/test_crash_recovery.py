"""T-ORC: a worker that claims a job and then crashes (never completes it) leaves the job
`RUNNING`; the sweeper requeues it, and a second worker successfully runs it to completion.
No mid-graph checkpoint is involved — the requeued run starts the graph from scratch, safe
because every store write is idempotent on its own id (D9 condition 2)."""

from __future__ import annotations

import sqlite3

import pytest
from synthetic.scenarios import build_scenario_a
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle

from saakshya.contracts.enums import CaseStatus
from saakshya.orchestrator import sweeper, worker
from saakshya.store import db, jobs, lifecycle

pytestmark = pytest.mark.unit


def test_crashed_worker_job_is_requeued_and_then_completed(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    # A case with its documents (scenario A has the applicant's bank statement): the real Intake
    # (Hansika, #131) stops a case without one at NEEDS_DOCS (R-HK-07), and this test is about a
    # crashed worker, not about missing documents.
    bundle, _ = build_scenario_a(1)
    case_id = seed_case_from_bundle(conn, clock, bundle)
    lifecycle.start_run(conn, clock, case_id, request_id="req-2")

    # Simulate a crash: claim the job (as a real worker would), then never complete it.
    with db.transaction(conn):
        crashed_job = jobs.claim_next(conn, worker_id="worker-crashed", at=clock.now())
    assert crashed_job is not None
    assert crashed_job.case_id == case_id

    # Advance the clock well past the heartbeat/abandon window, then sweep.
    clock.advance(120)
    touched = sweeper.run_once(conn, clock, abandoned_after_s=60, max_attempts=5)
    assert crashed_job.job_id in touched

    row = conn.execute(
        "SELECT status, attempt FROM jobs WHERE job_id = ?", (crashed_job.job_id,)
    ).fetchone()
    assert row["status"] == "QUEUED"
    assert row["attempt"] == 2

    # A (new) worker now claims and actually runs the requeued job to completion.
    claimed = worker.run_one_job(conn, clock, worker_id="worker-recovered")
    assert claimed is True

    final_case = lifecycle.get_status(conn, case_id)
    assert final_case is not None
    assert final_case.status == CaseStatus.AWAITING_APPROVAL

    job_row = conn.execute(
        "SELECT status FROM jobs WHERE job_id = ?", (crashed_job.job_id,)
    ).fetchone()
    assert job_row["status"] == "SUCCEEDED"
