"""The `guide_switch` table, and the names that must never leave this computer. Row access only.

Owner: Nikhil. Allowed imports: contracts, stdlib only.
"""

from __future__ import annotations

import sqlite3

_NAMES = """
SELECT applicant_name FROM cases
UNION SELECT username FROM users
UNION SELECT json_extract(payload_json, '$.holder_name') FROM bank_statements
UNION SELECT json_extract(t.value, '$.counterparty_raw')
  FROM bank_statements, json_each(bank_statements.payload_json, '$.transactions') AS t
UNION SELECT json_extract(payload_json, '$.name') FROM parsed_docs
UNION SELECT json_extract(payload_json, '$.applicant_name') FROM parsed_docs
UNION SELECT json_extract(payload_json, '$.legal_name') FROM parsed_docs
UNION SELECT json_extract(payload_json, '$.entity_name') FROM parsed_docs
"""


def is_on(conn: sqlite3.Connection) -> bool:
    """May the guide ask an online model? Yes until an admin says no."""
    row = conn.execute("SELECT is_on FROM guide_switch WHERE id = 1").fetchone()
    return row is None or bool(row["is_on"])


def put(conn: sqlite3.Connection, on: bool, *, by: str, at: str) -> None:
    conn.execute(
        "INSERT INTO guide_switch (id, is_on, changed_by, changed_at) VALUES (1, ?, ?, ?) "
        "ON CONFLICT (id) DO UPDATE SET is_on = excluded.is_on, changed_by = excluded.changed_by, changed_at = excluded.changed_at",
        (int(on), by, at),
    )


def private_names(conn: sqlite3.Connection) -> list[str]:
    """Every business and person in the store: applicants, holders, payers, payees, users."""
    return [str(r[0]) for r in conn.execute(_NAMES) if r[0]]
