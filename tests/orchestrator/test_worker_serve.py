"""W2-NK-12 part 2: the claim loop. `serve` claims and runs jobs with the start-up bundle, sweeps stale
jobs on its own cadence, idles when the queue is empty, and stops cleanly: a stop request finishes
the job in hand and claims nothing more. No threads: the clock and the loop's own `until_idle` switch
make every case deterministic."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta

import pytest
from synthetic.scenarios import build_scenario_a, build_scenario_c
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle

from saakshya.contracts.enums import CaseStatus
from saakshya.orchestrator import main, worker
from saakshya.store import db, jobs, lifecycle

pytestmark = pytest.mark.unit

START = datetime(2026, 12, 2, 20, 0, 0, tzinfo=UTC)


def _two_queued(conn: sqlite3.Connection, clock: FakeClock) -> tuple[str, str]:
    ids = []
    for build in (build_scenario_a, build_scenario_c):
        case_id = seed_case_from_bundle(conn, clock, build(1)[0])
        lifecycle.start_run(conn, clock, case_id, request_id=f"req-{case_id}")
        ids.append(case_id)
    return ids[0], ids[1]


def _statuses(conn: sqlite3.Connection) -> list[str]:
    return [r["status"] for r in conn.execute("SELECT status FROM jobs ORDER BY created_at")]


def test_two_queued_jobs_both_run_to_the_gate_and_the_loop_stops_when_idle(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    a, c = _two_queued(conn, clock)
    started = main.prepare()
    ran = main.serve(conn, clock, started, until_idle=True, sweep_every_s=3600)
    assert ran == 2
    assert _statuses(conn) == ["SUCCEEDED", "SUCCEEDED"]
    for case_id in (a, c):
        case = lifecycle.get_status(conn, case_id)
        assert case is not None and case.status == CaseStatus.AWAITING_APPROVAL


def test_an_empty_queue_runs_nothing_and_returns_when_idle(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    assert main.serve(conn, clock, main.prepare(), until_idle=True) == 0


def test_a_stop_request_before_the_first_claim_claims_nothing(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _two_queued(conn, clock)
    stop = main.StopFlag()
    stop.set()
    assert main.serve(conn, clock, main.prepare(), stop=stop) == 0
    assert _statuses(conn) == ["QUEUED", "QUEUED"]


def test_a_stop_that_arrives_while_a_job_runs_lets_it_finish_then_exits(
    conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = FakeClock(START)
    _two_queued(conn, clock)
    stop = main.StopFlag()
    real = worker.run_one_job

    def run_then_ask_to_stop(*args: object, **kwargs: object) -> bool:
        stop.set()  # the request arrives while the first job is being run
        return real(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(worker, "run_one_job", run_then_ask_to_stop)
    assert main.serve(conn, clock, main.prepare(), stop=stop) == 1
    assert _statuses(conn) == ["SUCCEEDED", "QUEUED"]  # the second job is left for the next worker


def test_a_stale_running_job_is_requeued_by_the_loops_own_sweep_and_then_run(
    conn: sqlite3.Connection,
) -> None:
    seed_clock = FakeClock(START)
    case_id = seed_case_from_bundle(conn, seed_clock, build_scenario_a(1)[0])
    lifecycle.start_run(conn, seed_clock, case_id, request_id="req-1")
    with db.transaction(conn):  # a worker that claimed the job and then died
        jobs.claim_next(conn, worker_id="worker-dead", at=seed_clock.now())
    assert _statuses(conn) == ["RUNNING"]

    later = FakeClock(START + timedelta(hours=1))
    ran = main.serve(
        conn,
        later,
        main.prepare(),
        until_idle=True,
        sweep_every_s=60,
        abandoned_after_s=60,
        max_attempts=5,
    )
    assert ran == 1
    row = conn.execute("SELECT status, attempt FROM jobs").fetchone()
    assert (row["status"], row["attempt"]) == ("SUCCEEDED", 2)
    case = lifecycle.get_status(conn, case_id)
    assert case is not None and case.status == CaseStatus.AWAITING_APPROVAL


def test_a_job_that_raises_does_not_kill_the_loop(
    conn: sqlite3.Connection, clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    _two_queued(conn, clock)
    real = worker.run_one_job
    calls = {"n": 0}

    def flaky(*args: object, **kwargs: object) -> bool:
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("a bug in one job")
        return real(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(worker, "run_one_job", flaky)
    ran = main.serve(conn, clock, main.prepare(), until_idle=True, sweep_every_s=3600)
    assert ran == 2  # the failed attempt is not counted as a run; both jobs ran after it
    assert calls["n"] == 4  # raise, job 1, job 2, then the empty queue
    assert _statuses(conn) == ["SUCCEEDED", "SUCCEEDED"]
