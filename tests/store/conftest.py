"""Shared fixtures for store tests (Nikhil)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest

from saakshya.store.db import connect_and_migrate


class FakeClock:
    """A `contracts.ports.Clock` double with a controllable, monotonically-advancing time, so
    tests never depend on wall-clock timing (master.md 13: "timestamps ... from the injected
    Clock")."""

    def __init__(self, start: datetime | None = None) -> None:
        self._now = start or datetime(2026, 12, 2, 10, 0, 0, tzinfo=UTC)

    def now(self) -> datetime:
        value = self._now
        self._now = self._now + timedelta(seconds=1)
        return value

    def advance(self, seconds: int) -> None:
        self._now = self._now + timedelta(seconds=seconds)


def insert_case_as_plain_sql(conn: sqlite3.Connection, case_id: str) -> None:
    """A case row as any schema version since 0001 takes it. For the migration tests: they fill a database of an older
    version, and today's repository functions only work on today's schema."""
    now = datetime(2026, 12, 2, 10, 0, 0, tzinfo=UTC).isoformat()
    conn.execute(
        "INSERT INTO cases (case_id, applicant_name, status, case_version, created_by, synthetic, created_at, "
        "updated_at) VALUES (?, 'Synthetic', 'DRAFT', 1, 'synthetic', 1, ?, ?)",
        (case_id, now, now),
    )


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()
