"""Upload sessions and their chunks (migration 0006; R-HK-10). Plain functions over contract types and
primitives: the upload service's own port types live in `ingestion/`, a layer above `store/`, so they are
adapted in `orchestrator/ingestion_wiring.py`, not here.

Chunks are BLOBs: a chunk, its hash and its session move in one transaction. They are deleted when the file
is assembled or rejected (`drop_chunks`) and by the expiry sweep (`sweep_expired`). A session row holds the
validated `UploadSession` and the chunk hashes, never file bytes or a file name, and never a password.

Each function that writes must run inside the caller's `db.transaction()`.
Owner: Nikhil (`store/`); written by Hansika (W3 Row 3f). Allowed imports: contracts and stdlib only.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from saakshya.contracts.ports import UploadSession

_LIVE = ("OPEN", "ASSEMBLED")


@dataclass(frozen=True, slots=True)
class SessionRow:
    session: UploadSession
    actor_user_id: str
    chunk_sha256: Mapping[int, str] = field(default_factory=dict)
    doc_id: str | None = None
    wrong_passwords: int = 0
    bank_slot: Mapping[str, str] | None = None
    """The officer's slot as plain strings (role, account_type, holder_key, bank_ifsc), if one was stated."""


def save(
    conn: sqlite3.Connection,
    session: UploadSession,
    *,
    actor_user_id: str,
    chunk_sha256: Mapping[int, str],
    doc_id: str | None,
    wrong_passwords: int,
    at: datetime,
    bank_slot: Mapping[str, str] | None = None,
) -> None:
    """Insert the session, or replace its mutable parts (state, expiry, document, attempts, chunk hashes)."""
    body: dict[str, Any] = {
        "session": json.loads(session.model_dump_json()),
        "chunk_sha256": {str(i): h for i, h in sorted(chunk_sha256.items())},
    }
    if bank_slot is not None:  # no column and no migration: it lives in the session's JSON
        body["bank_slot"] = dict(bank_slot)
    payload = json.dumps(body, separators=(",", ":"))
    conn.execute(
        "INSERT INTO upload_sessions "
        "(session_id, case_id, actor_user_id, state, expires_at, doc_id, wrong_passwords, "
        "payload_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(session_id) DO UPDATE SET state = excluded.state, "
        "expires_at = excluded.expires_at, doc_id = excluded.doc_id, "
        "wrong_passwords = excluded.wrong_passwords, payload_json = excluded.payload_json",
        (
            session.session_id,
            session.case_id,
            actor_user_id,
            session.state,
            session.expires_at.isoformat(),
            doc_id,
            wrong_passwords,
            payload,
            at.isoformat(),
        ),
    )


def load(conn: sqlite3.Connection, session_id: str) -> SessionRow | None:
    row = conn.execute(
        "SELECT * FROM upload_sessions WHERE session_id = ?", (session_id,)
    ).fetchone()
    if row is None:
        return None
    payload = json.loads(row["payload_json"])
    return SessionRow(
        session=UploadSession.model_validate(payload["session"]),
        actor_user_id=row["actor_user_id"],
        chunk_sha256={int(i): h for i, h in payload["chunk_sha256"].items()},
        doc_id=row["doc_id"],
        wrong_passwords=int(row["wrong_passwords"]),
        bank_slot=payload.get("bank_slot"),
    )


def put_chunk(
    conn: sqlite3.Connection, session_id: str, index: int, sha256: str, data: bytes
) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO upload_chunks (session_id, chunk_index, sha256, data) VALUES (?, ?, ?, ?)",
        (session_id, index, sha256, data),
    )


def get_chunk(conn: sqlite3.Connection, session_id: str, index: int) -> bytes | None:
    row = conn.execute(
        "SELECT data FROM upload_chunks WHERE session_id = ? AND chunk_index = ?",
        (session_id, index),
    ).fetchone()
    return None if row is None else bytes(row["data"])


def uploaded_documents(conn: sqlite3.Connection, case_id: str) -> frozenset[str]:
    """The ids of the documents of a case that came through an upload, so their file must be there."""
    rows = conn.execute(
        "SELECT doc_id FROM upload_sessions WHERE case_id = ? AND doc_id IS NOT NULL", (case_id,)
    )
    return frozenset(str(r["doc_id"]) for r in rows)


def drop_chunks(conn: sqlite3.Connection, session_id: str) -> None:
    conn.execute("DELETE FROM upload_chunks WHERE session_id = ?", (session_id,))


def sweep_expired(conn: sqlite3.Connection, now: datetime) -> tuple[str, ...]:
    """Mark every live session whose expiry has passed EXPIRED and delete its chunks. Returns their ids
    (oldest first). A session that is already VERIFIED or REJECTED has no chunks and is left alone."""
    rows = conn.execute(
        "SELECT session_id, payload_json FROM upload_sessions "
        "WHERE state IN (?, ?) AND expires_at <= ? ORDER BY expires_at, session_id",
        (*_LIVE, now.isoformat()),
    ).fetchall()
    swept: list[str] = []
    for row in rows:
        payload = json.loads(row["payload_json"])
        payload["session"]["state"] = "EXPIRED"
        conn.execute(
            "UPDATE upload_sessions SET state = 'EXPIRED', payload_json = ? WHERE session_id = ?",
            (json.dumps(payload, separators=(",", ":")), row["session_id"]),
        )
        drop_chunks(conn, row["session_id"])
        swept.append(row["session_id"])
    return tuple(swept)
