"""The `messages` repository: append-only A2A messages.

Owner: Nikhil. Allowed imports: contracts, stdlib only.

`AgentMessage` carries `run_id` but no `case_id`/`run_no`: both are the writer's bound context.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from saakshya.contracts.ids import CaseId
from saakshya.contracts.messages import AgentMessage
from saakshya.store.repos._blobstore import fetch_payloads, insert_blob


def insert_message(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int, message: AgentMessage, *, at: datetime
) -> bool:
    """Idempotent on `msg_id`; `seq` is assigned as the next value for this `(case_id, run_no)`.
    Must run inside the caller's transaction."""
    row = conn.execute(
        "SELECT COALESCE(MAX(seq), 0) + 1 AS next_seq FROM messages WHERE case_id = ? AND run_no = ?",
        (case_id, run_no),
    ).fetchone()
    next_seq = row["next_seq"]
    return insert_blob(
        conn,
        "messages",
        "msg_id",
        message.msg_id,
        extra_columns={
            "case_id": case_id,
            "run_no": run_no,
            "frm": message.frm.value,
            "to_agent": message.to.value,
            "kind": message.kind.value,
            "seq": next_seq,
        },
        payload_json=message.model_dump_json(),
        created_at=at.isoformat(),
    )


def list_messages(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int
) -> tuple[AgentMessage, ...]:
    payloads = fetch_payloads(
        conn, "messages", where={"case_id": case_id, "run_no": run_no}, order_by="seq"
    )
    return tuple(AgentMessage.model_validate_json(p) for p in payloads)
