"""The recovery sweeper: requeue or abandon stale `RUNNING` jobs (architecture.md L4 file
list). A thin, timing-free wrapper around `store.jobs.sweep_abandoned` — every timing value
(`abandoned_after_s`, `max_attempts`) is passed in by the caller, matching that module's own
convention of never reading `config/app.yaml` itself.

Owner: Nikhil. Allowed imports: contracts, store, llm, kernel, ingestion, agents.

No interval-loop daemon is built here: running this on `config/app.yaml`'s
`worker.sweeper_interval_s` cadence is a deployment/process concern (the `worker` process in
architecture.md's component diagram), out of scope for the walking skeleton — `run_once` is
what a caller schedules.
"""

from __future__ import annotations

import sqlite3

from saakshya.contracts.ids import JobId
from saakshya.contracts.ports import Clock
from saakshya.store import db, jobs


def run_once(
    conn: sqlite3.Connection, clock: Clock, *, abandoned_after_s: int, max_attempts: int
) -> tuple[JobId, ...]:
    """One sweep: requeue or abandon every stale `RUNNING` job. Returns the ids touched."""
    with db.transaction(conn):
        return jobs.sweep_abandoned(
            conn, at=clock.now(), abandoned_after_s=abandoned_after_s, max_attempts=max_attempts
        )
