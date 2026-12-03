"""The `users` repository. CCR-004 item 8 (decisions B8): `get_by_username`, `get_by_id`,
`record_login_success`, `record_login_failure`.

Owner: Nikhil. Allowed imports: contracts, stdlib only.

Lockout counting is NOT stored here: CCR-004 item 8 says lockout state is API memory in Week 1
and 2, store-backed only from Stage 3. `record_login_failure` therefore does not write a row —
it exists only so a caller has one stable entry point to call regardless of which layer owns
the counter, and is a no-op at this layer today. No bcrypt hashing happens here either: this
table stores whatever hash the auth layer (Rishith) computed.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from saakshya.contracts.enums import Role


class StoredUser:
    """The store's own row shape for one user. Not a contract type (`UserPublic`/
    `AuthenticatedUser` deliberately stay out of contracts, decisions B4b/10) — this is a plain
    data holder for what the `users` table actually has."""

    __slots__ = ("active", "password_hash", "role", "user_id", "username")

    def __init__(
        self, user_id: str, username: str, password_hash: str, role: Role, active: bool
    ) -> None:
        self.user_id = user_id
        self.username = username
        self.password_hash = password_hash
        self.role = role
        self.active = active


def insert_user(
    conn: sqlite3.Connection,
    *,
    user_id: str,
    username: str,
    password_hash: str,
    role: Role,
    at: datetime,
) -> None:
    conn.execute(
        "INSERT INTO users (user_id, username, password_hash, role, active, created_at, "
        "last_login_at) VALUES (?, ?, ?, ?, 1, ?, NULL)",
        (user_id, username, password_hash, role.value, at.isoformat()),
    )


def count_users(conn: sqlite3.Connection) -> int:
    """How many users exist. Used by `lifecycle.create_user` to decide whether `created_by`
    may be `None` (only for the very first user)."""
    row = conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()
    return int(row["n"])


def get_by_username(conn: sqlite3.Connection, username: str) -> StoredUser | None:
    row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    return _row_to_user(row) if row is not None else None


def get_by_id(conn: sqlite3.Connection, user_id: str) -> StoredUser | None:
    row = conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
    return _row_to_user(row) if row is not None else None


def record_login_success(conn: sqlite3.Connection, user_id: str, *, at: datetime) -> None:
    conn.execute("UPDATE users SET last_login_at = ? WHERE user_id = ?", (at.isoformat(), user_id))


def record_login_failure(conn: sqlite3.Connection, username: str, *, at: datetime) -> None:
    """No-op at this layer (see module docstring); `username`/`at` are accepted so the call
    site does not need to special-case this function once lockout state does move into the
    store."""


def _row_to_user(row: sqlite3.Row) -> StoredUser:
    return StoredUser(
        user_id=row["user_id"],
        username=row["username"],
        password_hash=row["password_hash"],
        role=Role(row["role"]),
        active=bool(row["active"]),
    )
