"""Shared helper behind the simple, structurally-identical repos (metrics, findings, objections,
messages, risk assessments, bank statements, parsed docs, proposals, CAM versions): each stores
its contract model as canonical JSON in a `payload_json` column, keyed by its own id, alongside
a handful of plain columns used for filtering. This file is the only place that touches SQL for
that shape; every repo module calls it with its own table/column names so the SQL itself is
never duplicated ten times over.

Owner: Nikhil. Allowed imports: contracts, stdlib only. Not part of any contract port itself —
callers (the per-aggregate repo modules) are typed in and out with contract models.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping


def insert_blob(
    conn: sqlite3.Connection,
    table: str,
    id_column: str,
    id_value: str,
    *,
    extra_columns: Mapping[str, object],
    payload_json: str,
    created_at: str,
) -> bool:
    """Insert one row holding `payload_json` plus `extra_columns`. Idempotent: if `id_value`
    already exists in the table, does nothing and returns `False`; otherwise inserts and
    returns `True`. Must run inside the caller's `db.transaction()`."""
    columns = [id_column, *extra_columns.keys(), "payload_json", "created_at"]
    placeholders = ", ".join("?" for _ in columns)
    values = (id_value, *extra_columns.values(), payload_json, created_at)
    cursor = conn.execute(
        f"INSERT OR IGNORE INTO {table} ({', '.join(columns)}) VALUES ({placeholders})",  # noqa: S608
        values,
    )
    return cursor.rowcount > 0


def replace_payload(
    conn: sqlite3.Connection,
    table: str,
    id_column: str,
    id_value: str,
    *,
    payload_json: str,
    created_at: str,
    extra_columns: Mapping[str, object] | None = None,
) -> None:
    """Overwrite the payload of the existing row `id_value`, plus any `extra_columns` whose
    value can change with the payload (case/run/agent/code never do, so most callers pass none).
    Must run inside the caller's `db.transaction()`."""
    extras = dict(extra_columns or {})
    assignments = ", ".join(f"{c} = ?" for c in ("payload_json", "created_at", *extras))
    conn.execute(
        f"UPDATE {table} SET {assignments} WHERE {id_column} = ?",  # noqa: S608
        (payload_json, created_at, *extras.values(), id_value),
    )


def fetch_payloads(
    conn: sqlite3.Connection,
    table: str,
    *,
    where: Mapping[str, object],
    order_by: str | None = None,
) -> list[str]:
    """Return the `payload_json` of every row in `table` matching `where` (an exact-match AND
    of column -> value), in `order_by` order if given."""
    clause = " AND ".join(f"{column} = ?" for column in where)
    sql = f"SELECT payload_json FROM {table}"  # noqa: S608
    if clause:
        sql += f" WHERE {clause}"
    if order_by:
        sql += f" ORDER BY {order_by}"
    rows = conn.execute(sql, tuple(where.values())).fetchall()
    return [row["payload_json"] for row in rows]


def fetch_payload_by_id(
    conn: sqlite3.Connection, table: str, id_column: str, id_value: str
) -> str | None:
    """Return the `payload_json` of the row whose `id_column` is `id_value`, or `None`."""
    return fetch_one_payload(conn, table, where={id_column: id_value})


def fetch_one_payload(
    conn: sqlite3.Connection, table: str, *, where: Mapping[str, object]
) -> str | None:
    """Return the single `payload_json` matching `where`, or `None` if no row matches."""
    clause = " AND ".join(f"{column} = ?" for column in where)
    sql = f"SELECT payload_json FROM {table} WHERE {clause}"  # noqa: S608
    row = conn.execute(sql, tuple(where.values())).fetchone()
    return row["payload_json"] if row is not None else None
