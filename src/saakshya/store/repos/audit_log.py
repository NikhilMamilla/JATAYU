"""The `audit_log` repository: low-level, append-only row access. The hashing itself (computing
`hash`/`prev_hash` and verifying the chain) lives in `store/audit_chain.py`, which is the only
caller of `insert_row`.

Owner: Nikhil. Allowed imports: contracts, stdlib only.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Collection
from datetime import datetime

from saakshya.contracts.audit import ActorKind, AuditAction, AuditEvent
from saakshya.contracts.ids import CaseId


def last_row(conn: sqlite3.Connection) -> sqlite3.Row | None:
    row: sqlite3.Row | None = conn.execute(
        "SELECT * FROM audit_log ORDER BY seq DESC LIMIT 1"
    ).fetchone()
    return row


def insert_row(
    conn: sqlite3.Connection,
    *,
    action: AuditAction,
    actor_kind: ActorKind,
    actor_user_id: str | None,
    case_id: CaseId | None,
    run_no: int | None,
    subject_ref: str | None,
    error_code: str | None,
    request_id: str,
    client_ip: str | None,
    prev_hash: str | None,
    hash_: str,
    at: str,
) -> int:
    """Insert one row. Must run inside the caller's transaction. Returns the new row's `seq`."""
    cursor = conn.execute(
        "INSERT INTO audit_log (action, actor_kind, actor_user_id, case_id, run_no, "
        "subject_ref, error_code, request_id, client_ip, prev_hash, hash, at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            action.value,
            actor_kind.value,
            actor_user_id,
            case_id,
            run_no,
            subject_ref,
            error_code,
            request_id,
            client_ip,
            prev_hash,
            hash_,
            at,
        ),
    )
    seq = cursor.lastrowid
    if seq is None:  # pragma: no cover - defensive, AUTOINCREMENT always assigns one
        raise RuntimeError("audit_log insert did not return a rowid")
    return seq


def all_rows_in_order(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM audit_log ORDER BY seq ASC").fetchall()


def list_for_case(
    conn: sqlite3.Connection, case_id: CaseId, *, limit: int = 100
) -> tuple[AuditEvent, ...]:
    rows = conn.execute(
        "SELECT * FROM audit_log WHERE case_id = ? ORDER BY seq DESC LIMIT ?", (case_id, limit)
    ).fetchall()
    return tuple(_row_to_event(row) for row in rows)


def list_recent(conn: sqlite3.Connection, *, limit: int = 100) -> tuple[AuditEvent, ...]:
    rows = conn.execute("SELECT * FROM audit_log ORDER BY seq DESC LIMIT ?", (limit,)).fetchall()
    return tuple(_row_to_event(row) for row in rows)


def page(
    conn: sqlite3.Connection,
    case_id: CaseId | None,
    actions: Collection[AuditAction] | None,
    *,
    offset: int,
    limit: int,
) -> tuple[tuple[AuditEvent, ...], int]:
    """One page of the matching events, newest first, and how many match in the whole trail."""
    wanted = (case_id, None if actions is None else json.dumps([a.value for a in actions]))
    total = conn.execute(
        "SELECT COUNT(*) FROM audit_log WHERE (?1 IS NULL OR case_id = ?1) "
        "AND (?2 IS NULL OR action IN (SELECT value FROM json_each(?2)))",
        wanted,
    ).fetchone()[0]
    rows = conn.execute(
        "SELECT * FROM audit_log WHERE (?1 IS NULL OR case_id = ?1) "
        "AND (?2 IS NULL OR action IN (SELECT value FROM json_each(?2))) "
        "ORDER BY seq DESC LIMIT ?3 OFFSET ?4",
        (*wanted, limit, offset),
    ).fetchall()
    return tuple(_row_to_event(row) for row in rows), total


def _row_to_event(row: sqlite3.Row) -> AuditEvent:
    return AuditEvent(
        seq=row["seq"],
        action=AuditAction(row["action"]),
        actor_kind=ActorKind(row["actor_kind"]),
        actor_user_id=row["actor_user_id"],
        case_id=row["case_id"],
        run_no=row["run_no"],
        subject_ref=row["subject_ref"],
        error_code=row["error_code"],
        request_id=row["request_id"],
        client_ip=row["client_ip"],
        prev_hash=row["prev_hash"],
        hash=row["hash"],
        at=datetime.fromisoformat(row["at"]),
    )
