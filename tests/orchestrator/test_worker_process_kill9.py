"""W2-NK-12 part 5: the real worker PROCESS is killed with SIGKILL in the middle of the graph. A second
worker process, started afterwards on the same database, requeues the abandoned job through its own
sweep and finishes it. The store ends with exactly what an uninterrupted worker process gives.

The kill point is placed from outside: a `sitecustomize.py` in a temp directory (on PYTHONPATH of the
FIRST worker only) makes the process SIGKILL itself when the graph asks for Credit Risk, after Intake,
Cash-Flow and Fraud have written. The worker code itself is untouched."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest
from synthetic.scenarios import build_scenario_a
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle
from tests.orchestrator.test_kill9_recovery import _store_content

from saakshya.contracts.enums import CaseStatus
from saakshya.store import db, lifecycle

pytestmark = [
    pytest.mark.unit,
    pytest.mark.skipif(sys.platform == "win32", reason="needs POSIX SIGKILL"),
]

REPO = Path(__file__).resolve().parents[2]

KILL_AT_CREDIT_RISK = """
import os, signal
from saakshya.contracts.enums import AgentName
from saakshya.orchestrator import registry

_real = registry.resolve


def _resolve(agent):
    if agent is AgentName.CREDIT_RISK:
        os.kill(os.getpid(), signal.SIGKILL)
    return _real(agent)


registry.resolve = _resolve
"""


def _worker(
    database: Path, worker_id: str, extra_path: Path | None = None
) -> subprocess.Popen[str]:
    path = os.pathsep.join(p for p in ([str(extra_path)] if extra_path else []) + sys.path if p)
    settings = database.with_suffix(
        ".yaml"
    )  # the shipped 10 s is not smaller than the 2 s used here
    settings.write_text("worker: {heartbeat_s: 1}\n", encoding="utf-8")
    env = {
        **os.environ,
        "PYTHONPATH": path,
        "SAAKSHYA_DB_PATH": str(database),
        "SAAKSHYA_WORKER_ID": worker_id,
        "SAAKSHYA_APP_CONFIG_PATH": str(settings),
        "SAAKSHYA_ABANDONED_AFTER_S": "2",
        "SAAKSHYA_SWEEP_EVERY_S": "1",
    }
    return subprocess.Popen(
        [sys.executable, "-m", "saakshya.orchestrator.main"],
        cwd=REPO,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )


def _wait_for_gate(database: Path, case_id: str, proc: subprocess.Popen[str]) -> None:
    conn = db.connect_and_migrate(str(database))
    try:
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline and proc.poll() is None:
            row = lifecycle.get_status(conn, case_id)
            if row is not None and row.status == CaseStatus.AWAITING_APPROVAL:
                return
            time.sleep(0.5)
        raise AssertionError("the case never reached AWAITING_APPROVAL")
    finally:
        conn.close()


def _stop(proc: subprocess.Popen[str]) -> None:
    proc.send_signal(signal.SIGTERM)
    _, err = proc.communicate(timeout=60)
    assert proc.returncode == 0, err[-2000:]


def test_a_killed_worker_process_is_recovered_by_a_second_process_to_the_clean_result(
    tmp_path: Path,
) -> None:
    hook = tmp_path / "hook"
    hook.mkdir()
    (hook / "sitecustomize.py").write_text(KILL_AT_CREDIT_RISK)
    killed_db, clean_db = tmp_path / "killed.db", tmp_path / "clean.db"

    bundle = build_scenario_a(1)[0]
    for database in (killed_db, clean_db):
        conn = db.connect_and_migrate(str(database))
        clock = FakeClock()
        case_id = seed_case_from_bundle(conn, clock, bundle)
        lifecycle.start_run(conn, clock, case_id, request_id="req-1")
        conn.close()

    first = _worker(killed_db, "worker-doomed", extra_path=hook)
    _, err = first.communicate(timeout=120)
    assert first.returncode == -signal.SIGKILL, err[-2000:]
    conn = db.connect_and_migrate(str(killed_db))
    stuck = conn.execute("SELECT status, attempt FROM jobs").fetchone()
    assert (stuck["status"], stuck["attempt"]) == ("RUNNING", 1)
    conn.close()

    second = _worker(killed_db, "worker-recovery")
    _wait_for_gate(killed_db, case_id, second)
    _stop(second)
    conn = db.connect_and_migrate(str(killed_db))
    job = conn.execute("SELECT status, attempt FROM jobs").fetchone()
    assert (job["status"], job["attempt"]) == ("SUCCEEDED", 2)
    assert lifecycle.verify_audit_chain(conn) is None
    conn.close()

    clean = _worker(clean_db, "worker-clean")
    _wait_for_gate(clean_db, case_id, clean)
    _stop(clean)

    assert _store_content(killed_db, case_id) == _store_content(clean_db, case_id)
