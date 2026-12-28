"""The `objections` repository.

Owner: Nikhil. Allowed imports: contracts, stdlib only.

`Objection` carries neither `case_id` nor `run_no` (architecture.md 5.7's objection shape, master
7.2 #10): both are the writer's bound context, passed in and stored as their own columns, the
same pattern as `findings.py`/`metrics.py`.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from saakshya.contracts.ids import CaseId, ObjectionId
from saakshya.contracts.objections import Objection
from saakshya.store.repos._blobstore import fetch_payloads, insert_blob


def insert_objection(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int, objection: Objection, *, at: datetime
) -> bool:
    """Idempotent on `objection_id`. Must run inside the caller's transaction."""
    return insert_blob(
        conn,
        "objections",
        "objection_id",
        objection.objection_id,
        extra_columns={
            "case_id": case_id,
            "run_no": run_no,
            "owner_agent": objection.owner_agent.value,
            "code": objection.code,
            "status": objection.status.value,
            "updated_at": at.isoformat(),
        },
        payload_json=objection.model_dump_json(),
        created_at=at.isoformat(),
    )


def list_objections(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int
) -> tuple[Objection, ...]:
    payloads = fetch_payloads(conn, "objections", where={"case_id": case_id, "run_no": run_no})
    return tuple(Objection.model_validate_json(p) for p in payloads)


def get_objection(conn: sqlite3.Connection, objection_id: ObjectionId) -> Objection | None:
    row = conn.execute(
        "SELECT payload_json FROM objections WHERE objection_id = ?", (objection_id,)
    ).fetchone()
    return Objection.model_validate_json(row["payload_json"]) if row is not None else None


def is_decided(conn: sqlite3.Connection, objection_id: ObjectionId) -> bool:
    """Has an officer already decided the run this objection belongs to?"""
    row = conn.execute(
        "SELECT 1 FROM objections o JOIN decisions d ON d.case_id = o.case_id AND d.run_no = o.run_no "
        "WHERE o.objection_id = ?",
        (objection_id,),
    ).fetchone()
    return row is not None


def replace_objection(conn: sqlite3.Connection, updated: Objection, *, at: datetime) -> None:
    """Overwrite an existing objection's row with a new, validated `Objection` (used by
    `lifecycle.answer_objection` to record an answer). The row must already exist. Must run
    inside the caller's transaction."""
    cursor = conn.execute(
        "UPDATE objections SET status = ?, payload_json = ?, updated_at = ? WHERE objection_id = ?",
        (updated.status.value, updated.model_dump_json(), at.isoformat(), updated.objection_id),
    )
    if cursor.rowcount == 0:
        raise ValueError(f"no such objection: {updated.objection_id!r}")
