"""T-ORC: CCR-001 decision Q10 — the worker's heartbeat runs on its own thread and keeps
refreshing `heartbeat_at` while a slow node is still running on the main thread, independent of
whatever that node is doing."""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path

import pytest
from tests.orchestrator.conftest import FakeClock

from saakshya.contracts.enums import AgentName
from saakshya.orchestrator import registry, worker
from saakshya.store import db, jobs, lifecycle

pytestmark = pytest.mark.unit


def _slow_agent(ctx: object, inp: object) -> object:
    from saakshya.contracts.agent_io import AgentOutput
    from saakshya.contracts.enums import AgentStatus

    time.sleep(0.3)
    return AgentOutput(
        case_id=inp.case_id,  # type: ignore[attr-defined]
        run_id=inp.run_id,  # type: ignore[attr-defined]
        agent=inp.agent,  # type: ignore[attr-defined]
        status=AgentStatus.OK,
        duration_ms=300,
    )


def test_heartbeat_thread_refreshes_heartbeat_at_while_a_node_is_still_running(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_resolve = registry.resolve
    monkeypatch.setattr(
        registry,
        "resolve",
        lambda agent: _slow_agent if agent == AgentName.CASH_FLOW else real_resolve(agent),
    )

    db_path = str(tmp_path / "heartbeat.sqlite3")
    conn: sqlite3.Connection = db.connect_and_migrate(db_path)
    try:
        clock = FakeClock()
        case = lifecycle.create_case(
            conn, clock, applicant_name="Heartbeat Co", created_by="user-1", request_id="req-1"
        )
        lifecycle.start_run(conn, clock, case.case_id, request_id="req-2")

        with db.transaction(conn):
            job = jobs.claim_next(conn, worker_id="worker-hb", at=clock.now())
        assert job is not None
        initial_heartbeat_at = job.heartbeat_at
        assert initial_heartbeat_at is not None

        # Requeue the job claim_next already made above, so run_one_job can claim it fresh.
        with db.transaction(conn):
            conn.execute(
                "UPDATE jobs SET status = 'QUEUED', locked_by = NULL WHERE job_id = ?",
                (job.job_id,),
            )

        claimed = worker.run_one_job(
            conn,
            clock,
            worker_id="worker-hb",
            heartbeat_database=db_path,
            heartbeat_interval_s=0.05,
        )
        assert claimed is True

        row = conn.execute(
            "SELECT status, heartbeat_at FROM jobs WHERE job_id = ?", (job.job_id,)
        ).fetchone()
        assert row["status"] == "SUCCEEDED"
        refreshed_heartbeat_at = row["heartbeat_at"]
        assert refreshed_heartbeat_at is not None
        assert refreshed_heartbeat_at != initial_heartbeat_at.isoformat()
    finally:
        conn.close()


def test_no_heartbeat_thread_when_heartbeat_conn_is_omitted(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case = lifecycle.create_case(
        conn, clock, applicant_name="No Heartbeat Co", created_by="user-1", request_id="req-1"
    )
    lifecycle.start_run(conn, clock, case.case_id, request_id="req-2")
    claimed = worker.run_one_job(conn, clock, worker_id="worker-plain")
    assert claimed is True
