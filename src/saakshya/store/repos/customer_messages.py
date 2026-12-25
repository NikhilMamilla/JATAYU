"""The `customer_contacts` and `customer_messages` tables: row access only. `store.customer_messages` holds the rules.

Owner: Nikhil. Allowed imports: contracts, stdlib only.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field, fields
from typing import Literal

from saakshya.contracts.ids import CaseId

Kind = Literal["APPROVED", "REJECTED", "SENT_BACK", "PAPERS"]
Status = Literal["SENDING", "SENT", "FAILED", "UNSURE"]


@dataclass(frozen=True)
class CustomerMessage:
    """One message. The address, the subject and the text are left out of `repr`, so no log can show them."""

    message_id: str
    case_id: CaseId
    run_no: int | None
    kind: Kind
    language: str
    to_address: str = field(repr=False)
    subject: str = field(repr=False)
    body: str = field(repr=False)
    status: Status
    problem: str | None
    idempotency_key: str
    sent_by: str
    created_at: str
    finished_at: str | None


_COLUMNS = tuple(f.name for f in fields(CustomerMessage))


def get_email(conn: sqlite3.Connection, case_id: CaseId) -> str | None:
    row = conn.execute(
        "SELECT email FROM customer_contacts WHERE case_id = ?", (case_id,)
    ).fetchone()
    return None if row is None else str(row["email"])


def put_email(
    conn: sqlite3.Connection, case_id: CaseId, email: str | None, *, by: str, at: str
) -> None:
    if email is None:
        conn.execute("DELETE FROM customer_contacts WHERE case_id = ?", (case_id,))
        return
    conn.execute(
        "INSERT INTO customer_contacts (case_id, email, updated_by, updated_at) VALUES (?, ?, ?, ?) "
        "ON CONFLICT (case_id) DO UPDATE SET email = excluded.email, updated_by = excluded.updated_by, "
        "updated_at = excluded.updated_at",
        (case_id, email, by, at),
    )


def insert(conn: sqlite3.Connection, message: CustomerMessage) -> None:
    conn.execute(
        f"INSERT INTO customer_messages ({', '.join(_COLUMNS)}) "  # noqa: S608 (fixed column names)
        f"VALUES ({', '.join('?' * len(_COLUMNS))})",
        tuple(getattr(message, c) for c in _COLUMNS),
    )


def close(
    conn: sqlite3.Connection, message_id: str, status: Status, problem: str | None, at: str
) -> bool:
    """False when the message was closed before: a result is written once."""
    done = conn.execute(
        "UPDATE customer_messages SET status = ?, problem = ?, finished_at = ? "
        "WHERE message_id = ? AND status = 'SENDING'",
        (status, problem, at, message_id),
    )
    return done.rowcount == 1


def list_for_case(conn: sqlite3.Connection, case_id: CaseId) -> list[CustomerMessage]:
    """Newest first."""
    rows = conn.execute(
        "SELECT * FROM customer_messages WHERE case_id = ? ORDER BY created_at DESC, rowid DESC",
        (case_id,),
    )
    return [CustomerMessage(**{c: row[c] for c in _COLUMNS}) for row in rows]
