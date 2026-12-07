"""W2-NK-05 part 6: a worker process killed with SIGKILL in the MIDDLE of the graph (after Intake,
Cash-Flow and Fraud have written, before Credit Risk) leaves its job RUNNING. The sweeper requeues it
and a second worker runs the whole graph again to the human gate. The store ends with exactly the
metrics and findings an uninterrupted run gives: no duplicate, no missing row (every write is
idempotent on its own id, D9 condition 2). No mid-graph checkpoint is involved."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest
from synthetic.scenarios import build_scenario_a
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle

from saakshya.contracts.enums import CaseStatus
from saakshya.orchestrator import sweeper, worker
from saakshya.store import db, lifecycle
from saakshya.store.case_reader import StoreCaseReader

pytestmark = [
    pytest.mark.unit,
    pytest.mark.skipif(sys.platform == "win32", reason="needs POSIX SIGKILL"),
]

REPO = Path(__file__).resolve().parents[2]

CHILD = """
import os, signal, sys
from synthetic.scenarios import build_scenario_a
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle
from saakshya.contracts.enums import AgentName
from saakshya.orchestrator import registry, worker
from saakshya.store import db, lifecycle

real = registry.resolve


def resolve(agent):
    if agent is AgentName.CREDIT_RISK:  # Intake, Cash-Flow and Fraud have already written
        os.kill(os.getpid(), signal.SIGKILL)
    return real(agent)


registry.resolve = resolve
conn = db.connect_and_migrate(sys.argv[1])
clock = FakeClock()
case_id = seed_case_from_bundle(conn, clock, build_scenario_a(1)[0])
lifecycle.start_run(conn, clock, case_id, request_id="req-1")
worker.run_one_job(conn, clock, worker_id="worker-killed")
"""


def _store_content(database: Path, case_id: str) -> tuple[list[tuple[str, str]], list[str]]:
    conn = db.connect_and_migrate(str(database))
    try:
        reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
        metrics = sorted((m.code, str(m.period)) for m in reader.metrics())
        findings = sorted(f.finding_id for f in reader.findings())
        return metrics, findings
    finally:
        conn.close()


def test_a_worker_killed_mid_graph_is_requeued_and_the_second_run_ends_as_a_clean_run_would(
    tmp_path: Path,
) -> None:
    killed_db, clean_db = tmp_path / "killed.db", tmp_path / "clean.db"
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}
    child = subprocess.run(
        [sys.executable, "-c", CHILD, str(killed_db)],
        cwd=REPO,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert child.returncode == -signal.SIGKILL, child.stderr[-2000:]

    # A second worker, an hour later, on the same database file.
    clock = FakeClock(datetime(2026, 12, 2, 21, 0, 0, tzinfo=UTC))
    conn = db.connect_and_migrate(str(killed_db))
    try:
        stuck = conn.execute("SELECT job_id, case_id, status, attempt FROM jobs").fetchone()
        assert stuck["status"] == "RUNNING" and stuck["attempt"] == 1
        case_id = stuck["case_id"]
        assert lifecycle.get_status(conn, case_id).status == CaseStatus.RUNNING  # type: ignore[union-attr]
        touched = sweeper.run_once(conn, clock, abandoned_after_s=60, max_attempts=5)
        assert stuck["job_id"] in touched
        assert worker.run_one_job(conn, clock, worker_id="worker-recovered") is True
        final = lifecycle.get_status(conn, case_id)
        assert final is not None and final.status == CaseStatus.AWAITING_APPROVAL
        job = conn.execute("SELECT status, attempt FROM jobs").fetchone()
        assert (job["status"], job["attempt"]) == ("SUCCEEDED", 2)
    finally:
        conn.close()

    # The same case, never interrupted, in its own database.
    conn = db.connect_and_migrate(str(clean_db))
    try:
        clean_clock = FakeClock()
        seed_case_from_bundle(conn, clean_clock, build_scenario_a(1)[0])
        lifecycle.start_run(conn, clean_clock, case_id, request_id="req-1")
        assert worker.run_one_job(conn, clean_clock, worker_id="worker-clean") is True
    finally:
        conn.close()

    assert _store_content(killed_db, case_id) == _store_content(clean_db, case_id)
