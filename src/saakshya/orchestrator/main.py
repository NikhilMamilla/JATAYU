"""The worker process entry point (W2-NK-12): start-up gate, claim loop, `python -m` process.

Owner: Nikhil. Allowed imports: contracts, store, llm, kernel, ingestion, agents.

`prepare()` runs before the worker claims anything. It loads the one active policy bundle, the pinned
scorecard and the heartbeat setting; if one is invalid, missing or changed it raises `StartupRefused` and the process
must exit without touching the queue or the store. Fail closed: a worker never grades against a guess.
The refusal message is a fixed sentence per code. It carries no policy or scorecard content (the
exception chain is kept for the operator's log, never printed into the message).
"""

from __future__ import annotations

import os
import signal
import sqlite3
import sys
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Final

import structlog

from saakshya.agents.credit_risk.agent import SCORECARD_V1_HASH
from saakshya.contracts.ports import Clock, IngestionPort
from saakshya.kernel.policy import PolicyBundle
from saakshya.kernel.policy.errors import PolicyInvalid
from saakshya.kernel.scoring import ScorecardHashMismatch, ScorecardInvalid
from saakshya.kernel.scoring.safe_yaml import strict_load
from saakshya.orchestrator import ingestion_wiring, policy_wiring, scorecard_wiring, sweeper, worker
from saakshya.store import db
from saakshya.store.clock import SystemClock
from saakshya.store.crash import crash

log = structlog.get_logger(__name__)

POLICY_INVALID: Final = "POLICY_INVALID"
SCORECARD_INVALID: Final = "SCORECARD_INVALID"
SCORECARD_HASH_MISMATCH: Final = "SCORECARD_HASH_MISMATCH"
SETTINGS_INVALID: Final = "SETTINGS_INVALID"
HEARTBEAT_TOO_LONG: Final = "HEARTBEAT_TOO_LONG"

APP_CONFIG_PATH = Path(__file__).resolve().parents[3] / "config" / "app.yaml"
ABANDONED_AFTER_S: Final = 60
"""`config/app.yaml` `worker.abandoned_after_s`; a test keeps them equal."""

_MESSAGES: Final = {
    POLICY_INVALID: "the policy bundle is missing or invalid; the worker did not start",
    SCORECARD_INVALID: "the scorecard is missing or invalid; the worker did not start",
    SCORECARD_HASH_MISMATCH: "the scorecard is not the pinned one; the worker did not start",
    SETTINGS_INVALID: "worker.heartbeat_s is missing or not a whole number above 0; the worker did not start",
    HEARTBEAT_TOO_LONG: "worker.heartbeat_s must be smaller than the abandoned-after time; the worker did not start",
}


class StartupRefused(Exception):
    """The worker must not start. `code` is one of the constants above."""

    def __init__(self, code: str) -> None:
        super().__init__(f"{code}: {_MESSAGES[code]}")
        self.code = code


@dataclass(frozen=True)
class Startup:
    bundle: PolicyBundle
    scorecard: scorecard_wiring.ActiveScorecard
    heartbeat_s: int


def _heartbeat_s(path: Path, abandoned_after_s: int) -> int:
    """`worker.heartbeat_s` of the settings file. It must be smaller than `abandoned_after_s`: a slower heartbeat
    would let the sweep take a job away from a worker that is still running it."""
    try:
        value = strict_load(path.read_text(encoding="utf-8"))["worker"]["heartbeat_s"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise StartupRefused(SETTINGS_INVALID) from exc
    if type(value) is not int or value <= 0:  # not isinstance: `true` is an int too
        raise StartupRefused(SETTINGS_INVALID)
    if value >= abandoned_after_s:
        raise StartupRefused(HEARTBEAT_TOO_LONG)
    return value


def prepare(
    *,
    policy_dir: Path | None = None,
    scorecard_path: Path | None = None,
    pinned_hash: str = SCORECARD_V1_HASH,
    app_config: Path | None = None,
    abandoned_after_s: int = ABANDONED_AFTER_S,
) -> Startup:
    """Load and check the policy bundle, the scorecard and the heartbeat. Raises `StartupRefused`."""
    try:
        bundle = policy_wiring.load_active_bundle(policy_dir)
    except PolicyInvalid as exc:
        raise StartupRefused(POLICY_INVALID) from exc
    try:
        scorecard = scorecard_wiring.load_scorecard(scorecard_path, pinned_hash)
    except ScorecardHashMismatch as exc:
        raise StartupRefused(SCORECARD_HASH_MISMATCH) from exc
    except ScorecardInvalid as exc:
        raise StartupRefused(SCORECARD_INVALID) from exc
    heartbeat_s = _heartbeat_s(app_config or APP_CONFIG_PATH, abandoned_after_s)
    return Startup(bundle=bundle, scorecard=scorecard, heartbeat_s=heartbeat_s)


StopFlag = threading.Event
"""Set it (from a signal handler, in part 3) to ask `serve` to stop after the job in hand."""


def _sweep_uploads(conn: sqlite3.Connection, clock: Clock) -> None:
    """Remove the chunks of abandoned uploads (hardening item 23). A failure here is logged, never raised:
    cleaning up uploads must not stop the jobs."""
    try:
        swept = ingestion_wiring.sweep_expired_uploads(lambda: conn, clock)
    except Exception as exc:  # not only sqlite3.Error: a corrupt payload_json raises ValueError or KeyError (item 35)
        # The type only: a message or a traceback can carry the content of the row that failed.
        log.error("worker.upload_sweep_failed", error_type=type(exc).__name__)
        return
    if swept:
        log.info("worker.upload_sweep", sessions=len(swept))


def serve(
    conn: sqlite3.Connection,
    clock: Clock,
    startup: Startup,
    *,
    stop: threading.Event | None = None,
    until_idle: bool = False,
    poll_s: float = 1.0,
    sweep_every_s: float = 30.0,
    abandoned_after_s: int = 120,
    max_attempts: int = 3,
    worker_id: str = "worker-1",
    heartbeat_database: str | None = None,
    ingest: IngestionPort | None = None,
) -> int:
    """Claim and run jobs until `stop` is set (or, with `until_idle`, until the queue is empty).
    Returns how many jobs ran to completion.

    Every `sweep_every_s` the loop requeues jobs whose worker went silent (`sweeper.run_once`), so
    recovery needs no second process. A stop request is honoured between jobs: the job in hand
    finishes, nothing new is claimed. An exception out of one job is logged and the loop goes on:
    `run_one_job` has already marked that job FAILED, and one bad case must not stop the queue."""
    stop = stop if stop is not None else StopFlag()
    ran = 0
    last_sweep: datetime | None = None
    while not stop.is_set():
        now = clock.now()
        if last_sweep is None or (now - last_sweep).total_seconds() >= sweep_every_s:
            last_sweep = now
            try:
                touched = sweeper.run_once(
                    conn, clock, abandoned_after_s=abandoned_after_s, max_attempts=max_attempts
                )
                if touched:
                    log.info("worker.sweep", job_ids=list(touched))
            except Exception as exc:  # a locked database: the next sweep tries again
                log.error("worker.sweep_failed", **crash(exc))
            _sweep_uploads(conn, clock)
        try:
            claimed = worker.run_one_job(
                conn,
                clock,
                worker_id=worker_id,
                policy_bundle=startup.bundle,
                heartbeat_database=heartbeat_database,
                heartbeat_interval_s=startup.heartbeat_s,
                ingest=ingest,
            )
        except Exception as exc:
            log.error("worker.job_raised", **crash(exc))
            if not until_idle:
                stop.wait(poll_s)
            continue
        if claimed:
            ran += 1
            continue
        if until_idle:
            break
        stop.wait(poll_s)
    return ran


EXIT_REFUSED: Final = 2
"""Exit code of a start-up refusal: a configuration or gate problem, never a crash."""


def _refuse(reason: str) -> int:
    sys.stderr.write(reason + "\n")
    sys.stderr.flush()
    return EXIT_REFUSED


def _env_path(name: str) -> Path | None:
    value = os.environ.get(name)
    return Path(value) if value else None


def main() -> int:
    """Run one worker process. Settings come from the environment: `SAAKSHYA_DB_PATH` (required),
    `SAAKSHYA_WORKER_ID` (default `worker-<pid>`), `SAAKSHYA_POLICY_DIR` and
    `SAAKSHYA_SCORECARD_PATH` (default: the repo's `config/`), `SAAKSHYA_APP_CONFIG_PATH` (default:
    `config/app.yaml`, read for `worker.heartbeat_s`), `SAAKSHYA_ABANDONED_AFTER_S` and `SAAKSHYA_SWEEP_EVERY_S`.
    The defaults are the `worker:` block of `config/app.yaml`: abandoned after 60 s, sweep every 30 s, 5 attempts.

    Start-up is refused (exit 2, one line on stderr, nothing claimed, store not opened) when the
    database path is missing or the policy bundle, scorecard or heartbeat fails `prepare()`. SIGTERM or
    SIGINT lets the job in hand finish, then the process exits 0."""
    database = os.environ.get("SAAKSHYA_DB_PATH")
    if not database:
        return _refuse("SAAKSHYA_DB_PATH is not set; the worker did not start")
    abandoned_after_s = int(os.environ.get("SAAKSHYA_ABANDONED_AFTER_S") or ABANDONED_AFTER_S)
    try:
        startup = prepare(
            policy_dir=_env_path("SAAKSHYA_POLICY_DIR"),
            scorecard_path=_env_path("SAAKSHYA_SCORECARD_PATH"),
            app_config=_env_path("SAAKSHYA_APP_CONFIG_PATH"),
            abandoned_after_s=abandoned_after_s,
        )
    except StartupRefused as exc:
        return _refuse(str(exc))

    worker_id = os.environ.get("SAAKSHYA_WORKER_ID") or f"worker-{os.getpid()}"
    conn = db.connect_and_migrate(database)
    stop = StopFlag()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    sys.stdout.write(f"worker started id={worker_id}\n")
    sys.stdout.flush()
    try:
        serve(
            conn,
            SystemClock(),
            startup,
            stop=stop,
            sweep_every_s=float(os.environ.get("SAAKSHYA_SWEEP_EVERY_S", "30")),
            abandoned_after_s=abandoned_after_s,
            max_attempts=5,
            worker_id=worker_id,
            heartbeat_database=database,
            ingest=ingestion_wiring.ingest_port_from_env(conn, SystemClock(), os.environ),
        )
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
