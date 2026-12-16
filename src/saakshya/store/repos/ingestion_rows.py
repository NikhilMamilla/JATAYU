"""Rows the ingestion port writes that have their own tables: document profiles, scan signals and the
document checkpoint (migration 0006). Every insert is `ON CONFLICT DO NOTHING` (never `OR IGNORE`, which would also swallow a CHECK failure): first write wins, so replaying a
document changes nothing (design note: docs/architecture/ingestion/MIGRATION_0006_NOTE.md, section 5).

Each function must run inside the caller's `db.transaction()`. Owner: Nikhil (`store/`); written by Hansika
for the ingestion port (W3 Row 3b). Allowed imports: contracts and stdlib only.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from saakshya.contracts.documents import DocumentProfile
from saakshya.contracts.ids import CaseId
from saakshya.contracts.ports import ScanSignal


def insert_profile(conn: sqlite3.Connection, profile: DocumentProfile, *, at: datetime) -> bool:
    """Key `(doc_id, run_no)`. Returns True if a new row was inserted."""
    cursor = conn.execute(
        "INSERT INTO document_profiles "
        "(doc_id, run_no, case_id, parse_status, error_code, payload_json, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
        (
            profile.doc_id,
            profile.run_no,
            profile.case_id,
            profile.parse_status,
            profile.error_code,
            profile.model_dump_json(),
            at.isoformat(),
        ),
    )
    return cursor.rowcount > 0


def insert_scan_signal(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int, signal: ScanSignal, *, at: datetime
) -> bool:
    """Key `(case_id, ev_id)`. Returns True if a new row was inserted."""
    cursor = conn.execute(
        "INSERT INTO scan_signals "
        "(ev_id, case_id, doc_id, run_no, signal_kind, severity, payload_json, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
        (
            signal.ev_id,
            case_id,
            signal.doc_id,
            run_no,
            signal.signal_kind.value,
            signal.severity.value,
            signal.model_dump_json(),
            at.isoformat(),
        ),
    )
    return cursor.rowcount > 0


def insert_checkpoint(
    conn: sqlite3.Connection,
    case_id: CaseId,
    doc_id: str,
    run_no: int,
    status: str,
    *,
    at: datetime,
) -> bool:
    """Key `(doc_id, run_no)`. Written LAST for a document. Returns True if a new row was inserted."""
    cursor = conn.execute(
        "INSERT INTO document_checkpoints (doc_id, run_no, case_id, status, done_at) "
        "VALUES (?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
        (doc_id, run_no, case_id, status, at.isoformat()),
    )
    return cursor.rowcount > 0


def document_case(conn: sqlite3.Connection, doc_id: str) -> str | None:
    """The case a registered document belongs to, or None if there is no such document."""
    row = conn.execute("SELECT case_id FROM documents WHERE doc_id = ?", (doc_id,)).fetchone()
    return None if row is None else str(row["case_id"])


def checkpoints(conn: sqlite3.Connection, case_id: CaseId, run_no: int) -> dict[str, str]:
    """`{doc_id: status}` of the documents finished in this run: what a service reads to skip them."""
    rows = conn.execute(
        "SELECT doc_id, status FROM document_checkpoints WHERE case_id = ? AND run_no = ?",
        (case_id, run_no),
    ).fetchall()
    return {str(r["doc_id"]): str(r["status"]) for r in rows}
