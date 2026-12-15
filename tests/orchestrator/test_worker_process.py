"""W2-NK-12 part 3: the worker as a real OS process (`python -m saakshya.orchestrator.main`).

A start-up refusal exits with code 2 and one line of reason on stderr, before the process opens the
database or claims anything. SIGTERM finishes the job in hand and exits 0. Linux only (signals).
"""

from __future__ import annotations

import os
import select
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from saakshya.store import db

pytestmark = pytest.mark.unit

REPO = Path(__file__).resolve().parents[2]

WORKER_TIMEOUT_S = 180.0
"""How long to wait for a worker to print its first line or to exit on its own. Importing the worker
module takes about 7 s on an idle machine and more than 60 s on a loaded one (a 30 minute `make check`)."""


def _start(env_extra: dict[str, str], remove: tuple[str, ...] = ()) -> subprocess.Popen[str]:
    env = {k: v for k, v in os.environ.items() if k not in remove} | env_extra
    return subprocess.Popen(
        [sys.executable, "-m", "saakshya.orchestrator.main"],
        cwd=REPO,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def _wait_for_line(
    proc: subprocess.Popen[str], needle: str, timeout_s: float = WORKER_TIMEOUT_S
) -> None:
    """Poll the worker's stdout until `needle` appears; return at once when it does.

    The worker needs about 5 s to start on an idle machine and over 20 s when the machine is busy,
    so the wait is 60 s, not a guess close to the usual time. It reads the raw pipe (not a buffered
    `readline`, which can hold a line that `select` no longer reports). A worker that never starts,
    or exits first, still fails the test, with the elapsed time and what it printed."""
    assert proc.stdout is not None
    fd = proc.stdout.fileno()
    started = time.monotonic()
    seen = b""
    while time.monotonic() - started < timeout_s:
        ready, _, _ = select.select([fd], [], [], 0.5)
        if ready:
            chunk = os.read(fd, 4096)
            if not chunk:  # the worker closed stdout: it is gone
                break
            seen += chunk
            if needle.encode() in seen:
                return
        elif proc.poll() is not None:
            break
    elapsed = time.monotonic() - started
    code = proc.poll()
    proc.kill()
    proc.wait()
    assert proc.stderr is not None
    raise AssertionError(
        f"worker never printed {needle!r} after {elapsed:.1f} s (exit code {code}); "
        f"stdout: {seen.decode(errors='replace')!r}; stderr: {proc.stderr.read()!r}"
    )


def _finish(proc: subprocess.Popen[str], timeout_s: float = WORKER_TIMEOUT_S) -> tuple[str, str]:
    """Wait for the worker to exit and return (stdout, stderr). If it has not exited in time, kill
    it, wait for it, and fail with the elapsed time, the exit code and what it printed."""
    started = time.monotonic()
    try:
        return proc.communicate(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        elapsed = time.monotonic() - started
        code = proc.poll()
        proc.kill()
        out, err = proc.communicate()
        raise AssertionError(
            f"worker did not exit after {elapsed:.1f} s (exit code {code}); "
            f"stdout: {out!r}; stderr: {err!r}"
        ) from None


def test_startup_refusal_exits_2_with_one_line_and_never_opens_the_database(
    tmp_path: Path,
) -> None:
    database = tmp_path / "never.db"
    empty_policy = tmp_path / "no-policy"
    empty_policy.mkdir()
    proc = _start({"SAAKSHYA_DB_PATH": str(database), "SAAKSHYA_POLICY_DIR": str(empty_policy)})
    _, err = _finish(proc)
    assert proc.returncode == 2
    lines = err.strip().splitlines()
    assert len(lines) == 1 and lines[0].startswith("POLICY_INVALID")
    assert not database.exists()  # refused before the store was touched


def test_missing_database_path_is_a_startup_refusal(tmp_path: Path) -> None:
    proc = _start({}, remove=("SAAKSHYA_DB_PATH",))
    _, err = _finish(proc)
    assert proc.returncode == 2
    assert "SAAKSHYA_DB_PATH" in err and len(err.strip().splitlines()) == 1


def test_sigterm_on_an_idle_worker_exits_0(tmp_path: Path) -> None:
    database = tmp_path / "idle.db"
    db.connect_and_migrate(str(database)).close()
    proc = _start({"SAAKSHYA_DB_PATH": str(database), "SAAKSHYA_WORKER_ID": "worker-proc-test"})
    _wait_for_line(proc, "worker started")
    proc.send_signal(signal.SIGTERM)
    assert proc.wait(timeout=20) == 0
