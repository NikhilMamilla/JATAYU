"""Schema and migration-runner tests."""

from __future__ import annotations

import sqlite3

import pytest

from saakshya.store.db import MigrationError, connect, migrate

pytestmark = pytest.mark.unit


def test_migrate_applies_all_migrations_and_records_version() -> None:
    connection = connect(":memory:")
    version = migrate(connection)
    assert version == 10
    tables = {
        row["name"]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
    }
    assert {
        "cases",
        "runs",
        "documents",
        "evidence",
        "findings",
        "audit_log",
        "jobs",
        "decisions",
        "ledger_drafts",
    } <= tables


def test_migrate_is_idempotent() -> None:
    connection = connect(":memory:")
    migrate(connection)
    version_again = migrate(connection)
    assert version_again == 10
    rows = connection.execute("SELECT COUNT(*) AS n FROM schema_version").fetchone()
    assert rows["n"] == 10


def test_migrate_refuses_unknown_future_schema_version() -> None:
    connection = connect(":memory:")
    connection.execute(
        "CREATE TABLE schema_version (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"
    )
    connection.execute(
        "INSERT INTO schema_version (version, applied_at) VALUES (99, datetime('now'))"
    )
    with pytest.raises(MigrationError):
        migrate(connection)


def test_pragmas_applied() -> None:
    connection = connect(":memory:", busy_timeout_ms=1234)
    assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert connection.execute("PRAGMA synchronous").fetchone()[0] == 2  # FULL
    assert connection.execute("PRAGMA busy_timeout").fetchone()[0] == 1234


def test_audit_log_is_append_only() -> None:
    connection = connect(":memory:")
    migrate(connection)
    connection.execute(
        "INSERT INTO audit_log (action, actor_kind, request_id, hash, at) VALUES (?, ?, ?, ?, ?)",
        ("CASE_CREATED", "SYSTEM", "r1", "a" * 64, "2026-12-02T10:00:00+00:00"),
    )
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute("UPDATE audit_log SET action = 'RUN_STARTED' WHERE seq = 1")
    with pytest.raises(sqlite3.IntegrityError):
        connection.execute("DELETE FROM audit_log WHERE seq = 1")
