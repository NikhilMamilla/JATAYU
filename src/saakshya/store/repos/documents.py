"""The `documents` repository.

Owner: Nikhil. Allowed imports: contracts, stdlib only.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from saakshya.contracts.documents import Document
from saakshya.contracts.enums import DocType
from saakshya.contracts.ids import CaseId


def insert_document(conn: sqlite3.Connection, document: Document, *, at: datetime) -> bool:
    """Idempotent on `(case_id, sha256)` (master.md 8.2): re-registering the same file content
    for the same case does nothing and returns `False`. Returns `True` if a new row was
    inserted. Must run inside the caller's transaction."""
    cursor = conn.execute(
        "INSERT OR IGNORE INTO documents "
        "(doc_id, case_id, sha256, doc_type, page_count, size_bytes, original_name_hash_only, "
        "created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            document.doc_id,
            document.case_id,
            document.sha256,
            document.doc_type.value,
            document.page_count,
            document.size_bytes,
            document.original_name_hash_only,
            at.isoformat(),
        ),
    )
    return cursor.rowcount > 0


def list_documents(conn: sqlite3.Connection, case_id: CaseId) -> tuple[Document, ...]:
    rows = conn.execute(
        "SELECT * FROM documents WHERE case_id = ? ORDER BY created_at, rowid", (case_id,)
    ).fetchall()
    return tuple(_row_to_document(row) for row in rows)


def _row_to_document(row: sqlite3.Row) -> Document:
    return Document(
        doc_id=row["doc_id"],
        case_id=row["case_id"],
        sha256=row["sha256"],
        doc_type=DocType(row["doc_type"]),
        page_count=row["page_count"],
        size_bytes=row["size_bytes"],
        original_name_hash_only=row["original_name_hash_only"],
    )
