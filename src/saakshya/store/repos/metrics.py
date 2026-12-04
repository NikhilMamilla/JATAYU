"""The `metrics` repository.

Owner: Nikhil. Allowed imports: contracts, stdlib only.

`Metric` carries no `case_id` field (only `run_no`): the writer's bound case context is passed
in separately and stored as its own column, exactly as `agent_writer.py` stamps it.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from saakshya.contracts.ids import CaseId
from saakshya.contracts.metrics import Metric
from saakshya.store.repos._blobstore import (
    fetch_payload_by_id,
    fetch_payloads,
    insert_blob,
    replace_payload,
)


def insert_metric(
    conn: sqlite3.Connection, case_id: CaseId, metric: Metric, *, at: datetime
) -> bool:
    """Idempotent on `metric_id` (callers are responsible for a deterministic id across
    replays, the same convention as `Finding`/`Objection`). Must run inside the caller's
    transaction."""
    return insert_blob(
        conn,
        "metrics",
        "metric_id",
        metric.metric_id,
        extra_columns={
            "case_id": case_id,
            "run_no": metric.run_no,
            "agent": metric.agent.value,
            "code": metric.code,
        },
        payload_json=metric.model_dump_json(),
        created_at=at.isoformat(),
    )


def list_metrics(conn: sqlite3.Connection, case_id: CaseId, run_no: int) -> tuple[Metric, ...]:
    payloads = fetch_payloads(conn, "metrics", where={"case_id": case_id, "run_no": run_no})
    return tuple(Metric.model_validate_json(p) for p in payloads)


def get_metric_payload(conn: sqlite3.Connection, metric_id: str) -> str | None:
    """The stored canonical JSON for `metric_id`, or `None` (used by the writer to classify a
    second write as no-op or replace)."""
    return fetch_payload_by_id(conn, "metrics", "metric_id", metric_id)


def replace_metric(conn: sqlite3.Connection, metric: Metric, *, at: datetime) -> None:
    """Overwrite the existing row for `metric.metric_id`. Must run inside the caller's
    transaction."""
    replace_payload(
        conn,
        "metrics",
        "metric_id",
        metric.metric_id,
        payload_json=metric.model_dump_json(),
        created_at=at.isoformat(),
    )
