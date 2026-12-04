"""The `cam_versions` repository. Owner: Nikhil. Allowed imports: contracts, stdlib only.

No `AgentWriter` method writes `CamVersion` either (same reasoning as `proposals.py`); exists so
`lifecycle.get_review_packet` can read the latest CAM version once CAM Writer (W1-09/Saket) has
a writer of its own.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from saakshya.contracts.cam import CamVersion
from saakshya.contracts.ids import CaseId


def insert_cam_version(conn: sqlite3.Connection, cam_version: CamVersion, *, at: datetime) -> bool:
    """Idempotent on `(case_id, run_no, version_no)` (the table's unique constraint); the
    primary key is `cam_id`. Must run inside the caller's transaction."""
    cursor = conn.execute(
        "INSERT OR IGNORE INTO cam_versions (cam_id, case_id, run_no, version_no, cam_hash, "
        "payload_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            cam_version.cam_id,
            cam_version.case_id,
            cam_version.run_no,
            cam_version.version_no,
            cam_version.cam_hash,
            cam_version.model_dump_json(),
            at.isoformat(),
        ),
    )
    return cursor.rowcount > 0


def latest_cam_version(conn: sqlite3.Connection, case_id: CaseId, run_no: int) -> CamVersion | None:
    row = conn.execute(
        "SELECT payload_json FROM cam_versions WHERE case_id = ? AND run_no = ? "
        "ORDER BY version_no DESC LIMIT 1",
        (case_id, run_no),
    ).fetchone()
    return CamVersion.model_validate_json(row["payload_json"]) if row is not None else None


def list_cam_versions(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int
) -> tuple[CamVersion, ...]:
    """Every CAM version written for this run, oldest first (CCR-002 item 12: `CaseReader
    .cam_versions()`)."""
    rows = conn.execute(
        "SELECT payload_json FROM cam_versions WHERE case_id = ? AND run_no = ? "
        "ORDER BY version_no",
        (case_id, run_no),
    ).fetchall()
    return tuple(CamVersion.model_validate_json(row["payload_json"]) for row in rows)


def get_cam_hash(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int, version_no: int
) -> str | None:
    """The stored `cam_hash` for `(case_id, run_no, version_no)`, or `None` if no such row."""
    row = conn.execute(
        "SELECT cam_hash FROM cam_versions WHERE case_id = ? AND run_no = ? AND version_no = ?",
        (case_id, run_no, version_no),
    ).fetchone()
    return row["cam_hash"] if row is not None else None
