"""The `findings` repository.

Owner: Nikhil. Allowed imports: contracts, stdlib only.

`Finding` carries no `case_id` field (only `run_no`): the writer's bound case context is passed
in separately and stored as its own column.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from saakshya.contracts.findings import Finding
from saakshya.contracts.ids import CaseId
from saakshya.store.repos._blobstore import (
    fetch_payload_by_id,
    fetch_payloads,
    insert_blob,
    replace_payload,
)


def insert_finding(
    conn: sqlite3.Connection, case_id: CaseId, finding: Finding, *, at: datetime
) -> bool:
    """Idempotent on `finding_id` (master.md 8.2: a deterministic id so replays do not
    duplicate). Must run inside the caller's transaction."""
    return insert_blob(
        conn,
        "findings",
        "finding_id",
        finding.finding_id,
        extra_columns={
            "case_id": case_id,
            "run_no": finding.run_no,
            "agent": finding.agent.value,
            "code": finding.code,
            "severity": finding.severity.value,
        },
        payload_json=finding.model_dump_json(),
        created_at=at.isoformat(),
    )


def list_findings(conn: sqlite3.Connection, case_id: CaseId, run_no: int) -> tuple[Finding, ...]:
    payloads = fetch_payloads(conn, "findings", where={"case_id": case_id, "run_no": run_no})
    return tuple(Finding.model_validate_json(p) for p in payloads)


def get_finding_payload(conn: sqlite3.Connection, finding_id: str) -> str | None:
    """The stored canonical JSON for `finding_id`, or `None`."""
    return fetch_payload_by_id(conn, "findings", "finding_id", finding_id)


def replace_finding(conn: sqlite3.Connection, finding: Finding, *, at: datetime) -> None:
    """Overwrite the existing row for `finding.finding_id` (its `severity` column follows the
    payload). Must run inside the caller's transaction."""
    replace_payload(
        conn,
        "findings",
        "finding_id",
        finding.finding_id,
        payload_json=finding.model_dump_json(),
        created_at=at.isoformat(),
        extra_columns={"severity": finding.severity.value},
    )
