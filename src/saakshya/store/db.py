"""SQLite connection, pragmas, transactions, and the migration runner.

Owner: Nikhil. Allowed imports: contracts, stdlib only (sqlite3).

One connection per thread/process (never shared across threads): `connect()` returns a fresh
`sqlite3.Connection` with the pragmas from `config/app.yaml`'s `sqlite:` section applied. Callers
wrap every write in `transaction()`, which commits on success and rolls back (re-raising) on any
exception. Migrations are plain numbered `.sql` files in `store/migrations/`; the runner refuses
to start on an unknown schema version (fail closed, master.md 8.1) and never re-applies or edits
an already-applied migration.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


class MigrationError(RuntimeError):
    """Raised when the database's schema version is not one this code knows how to migrate
    from, or when a migration file is missing/out of order. Fail closed: the caller must not
    proceed on an unknown schema."""


def connect(database: str, *, busy_timeout_ms: int = 5000) -> sqlite3.Connection:
    """Open one SQLite connection with the project's mandatory pragmas applied.

    `database` is a filesystem path (or `":memory:"` for tests). WAL journal mode, FULL
    synchronous durability, and foreign-key enforcement are non-negotiable (master.md 8.1);
    `busy_timeout_ms` comes from `config/app.yaml`'s `sqlite.busy_timeout_ms`.
    """
    conn = sqlite3.connect(database, isolation_level=None)
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = FULL")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute(f"PRAGMA busy_timeout = {int(busy_timeout_ms)}")
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Run one write transaction. Commits on success; rolls back and re-raises on any
    exception. Uses `BEGIN IMMEDIATE` so a writer blocks rather than silently losing a race."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def _schema_version(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT MAX(version) AS v FROM schema_version").fetchone()
    version = row["v"] if row is not None else None
    return int(version) if version is not None else 0


def _available_migrations() -> list[tuple[int, Path]]:
    migrations: list[tuple[int, Path]] = []
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        number = int(path.name.split("_", 1)[0])
        migrations.append((number, path))
    return migrations


def _statements(script: str) -> Iterator[str]:
    """The statements of a migration file, without a BEGIN/COMMIT of its own: `migrate` holds the transaction."""
    statement = ""
    for line in script.splitlines(keepends=True):
        statement += line
        if sqlite3.complete_statement(statement):
            code = [
                x for x in statement.splitlines() if x.strip() and not x.lstrip().startswith("--")
            ]
            if code not in (["BEGIN IMMEDIATE;"], ["COMMIT;"]):
                yield statement
            statement = ""
    yield statement  # a last statement without its semicolon, or only blank lines and comments


def migrate(conn: sqlite3.Connection) -> int:
    """Apply every migration newer than the database's current schema version, in order, all or none.
    When two programs open a new database together, the second waits and finds the work done.

    Returns the schema version after migration. Raises `MigrationError` if the database's
    recorded version has no corresponding migration file (an unknown future version: fail
    closed rather than guess) or if a migration number is skipped.
    """
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"
    )
    current = _schema_version(conn)
    migrations = _available_migrations()
    known_versions = {number for number, _ in migrations}
    if current != 0 and current not in known_versions:
        raise MigrationError(
            f"database schema_version {current} has no matching migration file; refusing to "
            "start on an unknown schema"
        )
    for expected, (number, _) in enumerate(migrations, start=1):
        if number != expected:
            raise MigrationError(f"migration numbering gap: expected {expected}, found {number}")
    if current == len(migrations):
        return current
    with transaction(conn):
        current = _schema_version(conn)  # read again: another program may have been first
        for number, path in migrations[current:]:
            # Not `executescript()`: it commits the open transaction before it starts.
            for statement in _statements(path.read_text(encoding="utf-8")):
                conn.execute(statement)
            conn.execute(
                "INSERT INTO schema_version (version, applied_at) VALUES (?, datetime('now'))",
                (number,),
            )
    return _schema_version(conn)


def connect_and_migrate(database: str, *, busy_timeout_ms: int = 5000) -> sqlite3.Connection:
    """Convenience: `connect()` then `migrate()`. The common entry point for the API/worker
    processes and for tests."""
    conn = connect(database, busy_timeout_ms=busy_timeout_ms)
    migrate(conn)
    return conn
