"""W2-NK-12 part 4: a job enqueued the way the API enqueues it (`lifecycle.start_run`) is picked up by
the real worker PROCESS (`python -m saakshya.orchestrator.main`) and the case reaches the human gate,
for scenarios A, B and C. The test process only seeds the case and reads the store afterwards."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pytest
from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle

from saakshya.contracts.enums import CaseStatus
from saakshya.store import db, lifecycle

pytestmark = [
    pytest.mark.unit,
    pytest.mark.skipif(sys.platform == "win32", reason="needs POSIX SIGTERM"),
]

REPO = Path(__file__).resolve().parents[2]
DEADLINE_S = 120.0


@pytest.mark.parametrize(
    "builder",
    [build_scenario_a, build_scenario_b, build_scenario_c],
    ids=["A_clean", "B_circular", "C_hidden_instruction"],
)
def test_an_api_enqueued_job_reaches_the_gate_through_the_real_worker_process(
    tmp_path: Path, builder: Callable[[int], tuple[object, object]]
) -> None:
    database = tmp_path / "case.db"
    conn = db.connect_and_migrate(str(database))
    clock = FakeClock()
    case_id = seed_case_from_bundle(conn, clock, builder(1)[0])  # type: ignore[arg-type]
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")  # what the API does

    proc = subprocess.Popen(
        [sys.executable, "-m", "saakshya.orchestrator.main"],
        cwd=REPO,
        env={**os.environ, "SAAKSHYA_DB_PATH": str(database), "SAAKSHYA_WORKER_ID": "worker-p4"},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        deadline = time.monotonic() + DEADLINE_S
        status = None
        while time.monotonic() < deadline and proc.poll() is None:
            row = lifecycle.get_status(conn, case_id)
            status = row.status if row else None
            if status in (CaseStatus.AWAITING_APPROVAL, CaseStatus.AGENT_FAILED):
                break
            time.sleep(0.5)
        assert status == CaseStatus.AWAITING_APPROVAL, status
    finally:
        if proc.poll() is None:
            proc.send_signal(signal.SIGTERM)
        _, err = proc.communicate(timeout=60)
    assert proc.returncode == 0, err[-2000:]

    job = conn.execute("SELECT status, attempt FROM jobs").fetchone()
    assert (job["status"], job["attempt"]) == ("SUCCEEDED", 1)
    actions = [e.action.value for e in lifecycle.list_audit(conn, case_id)]
    assert "RUN_COMPLETED" in actions
    assert lifecycle.verify_audit_chain(conn) is None
    conn.close()
