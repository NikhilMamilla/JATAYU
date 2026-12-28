"""The `revoked_tokens` and `login_failures` tables (migration 0012): row access only.

Owner: Rishith (file allowed by Nikhil for the night build). Allowed imports: stdlib only.
The caller wraps every write in `db.transaction()`. Nothing here holds a user name, a password or a token: a revoked
token is kept by its random id (`jti`), a sign-in counter by a SHA-256 of the user name and the client address.
Times are UTC text of one fixed shape, so the database compares them in the right order.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime


def at(moment: datetime) -> str:
    """The stored form of a time: UTC, always with microseconds, so two values sort as text."""
    return moment.astimezone(UTC).isoformat(timespec="microseconds")


# ---------------------------------------------------------------- revoked tokens
def is_revoked(conn: sqlite3.Connection, jti: str) -> bool:
    row = conn.execute("SELECT 1 FROM revoked_tokens WHERE jti = ?", (jti,)).fetchone()
    return row is not None


def revoke(conn: sqlite3.Connection, jti: str, *, expires_at: str, now: str) -> None:
    """Keep `jti` refused until `expires_at`; first drop every id whose token has expired anyway."""
    conn.execute("DELETE FROM revoked_tokens WHERE expires_at <= ?", (now,))
    conn.execute(
        "INSERT INTO revoked_tokens (jti, expires_at) VALUES (?, ?) ON CONFLICT (jti) DO NOTHING",
        (jti, expires_at),
    )


# ---------------------------------------------------------------- sign-in failures
def locked_until(conn: sqlite3.Connection, key_hash: str) -> str | None:
    row = conn.execute(
        "SELECT locked_until FROM login_failures WHERE key_hash = ?", (key_hash,)
    ).fetchone()
    return None if row is None or row["locked_until"] is None else str(row["locked_until"])


def drop_stale(conn: sqlite3.Connection, *, now: str, stale_before: str) -> None:
    """Remove locks that have ended and counters nobody has touched since `stale_before`."""
    conn.execute(
        "DELETE FROM login_failures WHERE (locked_until IS NOT NULL AND locked_until <= ?) "
        "OR (locked_until IS NULL AND updated_at <= ?)",
        (now, stale_before),
    )


def add_failure(conn: sqlite3.Connection, key_hash: str, *, now: str) -> int:
    """One more failure for `key_hash`, counted in the database (no lost update). Returns the new count."""
    row = conn.execute(
        "INSERT INTO login_failures (key_hash, failures, locked_until, updated_at) VALUES (?, 1, NULL, ?) "
        "ON CONFLICT (key_hash) DO UPDATE SET failures = failures + 1, updated_at = excluded.updated_at "
        "RETURNING failures",
        (key_hash, now),
    ).fetchone()
    return int(row["failures"])


def lock(conn: sqlite3.Connection, key_hash: str, *, until: str) -> None:
    conn.execute("UPDATE login_failures SET locked_until = ? WHERE key_hash = ?", (until, key_hash))


def clear(conn: sqlite3.Connection, key_hash: str) -> None:
    conn.execute("DELETE FROM login_failures WHERE key_hash = ?", (key_hash,))
