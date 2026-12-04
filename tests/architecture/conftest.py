"""Shared fixtures for tests/architecture/."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator

import pytest
from tests.store.conftest import FakeClock

from saakshya.store.db import connect_and_migrate

__all__ = ["FakeClock"]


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
