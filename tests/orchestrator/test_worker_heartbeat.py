"""T-ORC: CCR-001 decision Q10 — the worker's heartbeat runs on its own thread and keeps
refreshing `heartbeat_at` while a slow node is still running on the main thread, independent of
whatever that node is doing. Also Part 3 of the approval-invariant hole fix (2026-12-03): a
`StaleRunError` from `graph.run_once` completes the job as SUPERSEDED rather than FAILED, and a
heartbeat that loses ownership or a hung node past its lifetime cap must never let the job be
marked complete once another owner may have reclaimed it."""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path

import pytest
from synthetic.scenarios import build_scenario_a
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle

from saakshya.contracts.enums import AgentName, CaseStatus
from saakshya.orchestrator import registry, worker
from saakshya.store import db, jobs, lifecycle
from saakshya.store.repos import cases as cases_repo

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
        # A case with its documents (scenario A has the applicant's bank statement): the real Intake
        # (Hansika, #131) stops a case without one at NEEDS_DOCS (R-HK-07) before Cash-Flow runs, and
        # this test needs the slow Cash-Flow stand-in to actually run.
        bundle, _ = build_scenario_a(1)
        case_id = seed_case_from_bundle(conn, clock, bundle)
        lifecycle.start_run(conn, clock, case_id, request_id="req-2")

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


def test_stale_run_from_graph_completes_the_job_as_superseded_not_failed(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """The late-worker repro, through `run_one_job`: the case was already decided (or
    otherwise moved on) before this worker got to claim and run its job."""
    case = lifecycle.create_case(
        conn, clock, applicant_name="Superseded Co", created_by="user-1", request_id="req-1"
    )
    lifecycle.start_run(conn, clock, case.case_id, request_id="req-2")
    with db.transaction(conn):
        cases_repo.update_case_status(
            conn, case_id=case.case_id, status=CaseStatus.APPROVED, current_run_no=1, at=clock.now()
        )
    claimed = worker.run_one_job(conn, clock, worker_id="worker-late")
    assert claimed is True
    row = conn.execute(
        "SELECT status, last_error_code FROM jobs WHERE case_id = ?", (case.case_id,)
    ).fetchone()
    assert row["status"] == "SUCCEEDED"
    assert row["last_error_code"] == "SUPERSEDED"
    # The case itself is untouched: still APPROVED, not resurrected.
    final = lifecycle.get_status(conn, case.case_id)
    assert final is not None
    assert final.status == CaseStatus.APPROVED


def test_heartbeat_rejection_sets_lost_ownership_and_run_one_job_returns_false(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_resolve = registry.resolve
    monkeypatch.setattr(
        registry,
        "resolve",
        lambda agent: _slow_agent if agent == AgentName.CASH_FLOW else real_resolve(agent),
    )

    def _raise_wrong_worker(*args: object, **kwargs: object) -> None:
        raise jobs.WrongWorkerError("lost the lock")

    monkeypatch.setattr(jobs, "heartbeat", _raise_wrong_worker)

    db_path = str(tmp_path / "lost.sqlite3")
    conn = db.connect_and_migrate(db_path)
    try:
        clock = FakeClock()
        # A case with its documents (scenario A has the applicant's bank statement): the real Intake
        # (Hansika, #131) stops a case without one at NEEDS_DOCS (R-HK-07) before Cash-Flow runs, and
        # this test needs the slow Cash-Flow stand-in to actually run.
        bundle, _ = build_scenario_a(1)
        case_id = seed_case_from_bundle(conn, clock, bundle)
        lifecycle.start_run(conn, clock, case_id, request_id="req-2")
        claimed = worker.run_one_job(
            conn,
            clock,
            worker_id="worker-lost",
            heartbeat_database=db_path,
            heartbeat_interval_s=0.02,
        )
        assert claimed is False
        row = conn.execute("SELECT status FROM jobs WHERE case_id = ?", (case_id,)).fetchone()
        # Never marked complete — the row is left exactly as claim_next set it, for whoever
        # (the sweeper, then another worker) actually owns it now to deal with.
        assert row["status"] == "RUNNING"
    finally:
        conn.close()


def test_heartbeat_lifetime_cap_stops_beating_for_a_hung_node(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_resolve = registry.resolve
    monkeypatch.setattr(
        registry,
        "resolve",
        lambda agent: _slow_agent if agent == AgentName.CASH_FLOW else real_resolve(agent),
    )

    call_times: list[float] = []
    real_heartbeat = jobs.heartbeat

    def _counting_heartbeat(
        conn: sqlite3.Connection, job_id: object, *, worker_id: str, at: object
    ) -> None:
        call_times.append(time.monotonic())
        real_heartbeat(conn, job_id, worker_id=worker_id, at=at)  # type: ignore[arg-type]

    monkeypatch.setattr(jobs, "heartbeat", _counting_heartbeat)

    db_path = str(tmp_path / "cap.sqlite3")
    conn = db.connect_and_migrate(db_path)
    try:
        clock = FakeClock()
        # A case with its documents (scenario A has the applicant's bank statement): the real Intake
        # (Hansika, #131) stops a case without one at NEEDS_DOCS (R-HK-07) before Cash-Flow runs, and
        # this test needs the slow Cash-Flow stand-in to actually run.
        bundle, _ = build_scenario_a(1)
        case_id = seed_case_from_bundle(conn, clock, bundle)
        lifecycle.start_run(conn, clock, case_id, request_id="req-2")
        claimed = worker.run_one_job(
            conn,
            clock,
            worker_id="worker-cap",
            heartbeat_database=db_path,
            heartbeat_interval_s=0.02,
            heartbeat_max_total_s=0.05,
        )
        assert claimed is True
        # _slow_agent blocks for 0.3s; without the cap that is ~15 beats at a 0.02s interval.
        # The 0.05s cap must stop it well short of that.
        assert len(call_times) < 5
    finally:
        conn.close()
