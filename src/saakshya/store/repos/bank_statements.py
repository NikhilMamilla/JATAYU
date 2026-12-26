"""The `bank_statements` repository. Owner: Nikhil. Allowed imports: contracts, stdlib only."""

from __future__ import annotations

import sqlite3
from datetime import datetime

from saakshya.contracts.ids import CaseId
from saakshya.contracts.parsed import BankStatement
from saakshya.store.repos._blobstore import fetch_payloads, insert_blob


def insert_bank_statement(
    conn: sqlite3.Connection,
    case_id: CaseId,
    run_no: int,
    statement: BankStatement,
    *,
    at: datetime,
) -> bool:
    """Idempotent on `(case_id, run_no, statement_id)`. Must run inside the caller's transaction."""
    return insert_blob(
        conn,
        "bank_statements",
        "statement_id",
        statement.statement_id,
        extra_columns={"case_id": case_id, "run_no": run_no},
        payload_json=statement.model_dump_json(),
        created_at=at.isoformat(),
    )


def list_bank_statements(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int
) -> tuple[BankStatement, ...]:
    payloads = fetch_payloads(conn, "bank_statements", where={"case_id": case_id, "run_no": run_no})
    return tuple(BankStatement.model_validate_json(p) for p in payloads)
