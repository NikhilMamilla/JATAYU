"""The officer-stated slot of a document (migration 0007; R-HK-13). Plain functions over primitives: the slot type
lives in `ingestion/`, a layer above `store/`, so it is adapted in `orchestrator/ingestion_wiring.py`.

First write wins: `ON CONFLICT DO NOTHING` on the document id (never `OR IGNORE`, which would also swallow a CHECK failure). Each write must run inside the caller's transaction.
Owner: Nikhil (`store/`); written by Hansika. Allowed imports: contracts and stdlib only.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class SlotRow:
    doc_id: str
    case_id: str
    role: str
    account_type: str
    holder_key: str
    bank_ifsc: str


def insert_slot(conn: sqlite3.Connection, row: SlotRow, *, at: datetime) -> bool:
    """Returns True if a new row was inserted; a second write for the same document changes nothing."""
    cursor = conn.execute(
        "INSERT INTO document_slots "
        "(doc_id, case_id, role, account_type, holder_key, bank_ifsc, created_at) VALUES (?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT DO NOTHING",  # a duplicate is ignored; a value that fails a CHECK still raises
        (
            row.doc_id,
            row.case_id,
            row.role,
            row.account_type,
            row.holder_key,
            row.bank_ifsc,
            at.isoformat(),
        ),
    )
    return cursor.rowcount > 0


def get_slot(conn: sqlite3.Connection, doc_id: str) -> SlotRow | None:
    found = conn.execute(
        "SELECT doc_id, case_id, role, account_type, holder_key, bank_ifsc FROM document_slots WHERE doc_id = ?",
        (doc_id,),
    ).fetchone()
    if found is None:
        return None
    return SlotRow(
        doc_id=found["doc_id"],
        case_id=found["case_id"],
        role=found["role"],
        account_type=found["account_type"],
        holder_key=found["holder_key"],
        bank_ifsc=found["bank_ifsc"],
    )
