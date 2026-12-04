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
