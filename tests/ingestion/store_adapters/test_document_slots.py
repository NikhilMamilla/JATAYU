"""T-DSL-01..: migration 0007 and the `document_slots` repository (R-HK-13)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator

import pytest
from tests.ingestion.store_adapters.test_ingestion_writer import CASE, Clock, add_case, add_document
from tests.store.conftest import insert_case_as_plain_sql

from saakshya.store import db
from saakshya.store.db import connect, connect_and_migrate, migrate
from saakshya.store.repos import document_slots
from saakshya.store.repos.document_slots import SlotRow

pytestmark = pytest.mark.unit

ROW = SlotRow("DOC-IWR-001", CASE, "APPLICANT", "CURRENT", "ACME TRADERS", "SYNB0000001")


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    add_case(connection)
    add_document(connection)
    try:
        yield connection
    finally:
        connection.close()


def test_dsl_01_a_slot_is_written_and_read_back(conn: sqlite3.Connection) -> None:
    with db.transaction(conn):
        assert document_slots.insert_slot(conn, ROW, at=Clock().now()) is True
    assert document_slots.get_slot(conn, "DOC-IWR-001") == ROW
    assert document_slots.get_slot(conn, "DOC-NOPE") is None


def test_dsl_02_first_write_wins_and_a_second_write_changes_nothing(
    conn: sqlite3.Connection,
) -> None:
    other = SlotRow("DOC-IWR-001", CASE, "RELATED_ENTITY", "OD", "BETA TRADERS", "SYNB0000002")
    with db.transaction(conn):
        document_slots.insert_slot(conn, ROW, at=Clock().now())
        assert document_slots.insert_slot(conn, ROW, at=Clock().now()) is False
        assert document_slots.insert_slot(conn, other, at=Clock().now()) is False
    assert document_slots.get_slot(conn, "DOC-IWR-001") == ROW
    assert conn.execute("SELECT COUNT(*) FROM document_slots").fetchone()[0] == 1


@pytest.mark.parametrize(
    "bad",
    [
        {"role": "GUARANTOR"},
        {"account_type": "WALLET"},
        {"holder_key": ""},
        {"holder_key": "X" * 101},
        {"bank_ifsc": "SYNB000001"},
        {"bank_ifsc": "SYNB00000012"},
    ],
)
def test_dsl_03_the_table_refuses_values_outside_the_contract(
    conn: sqlite3.Connection, bad: dict[str, str]
) -> None:
    row = SlotRow(
        doc_id=ROW.doc_id,
        case_id=ROW.case_id,
        role=bad.get("role", ROW.role),
        account_type=bad.get("account_type", ROW.account_type),
        holder_key=bad.get("holder_key", ROW.holder_key),
        bank_ifsc=bad.get("bank_ifsc", ROW.bank_ifsc),
    )
    with pytest.raises(sqlite3.IntegrityError), db.transaction(conn):
        document_slots.insert_slot(conn, row, at=Clock().now())
    assert conn.execute("SELECT COUNT(*) FROM document_slots").fetchone()[0] == 0


def test_dsl_04_a_slot_for_a_document_that_does_not_exist_is_refused(
    conn: sqlite3.Connection,
) -> None:
    ghost = SlotRow("DOC-NOPE", CASE, "APPLICANT", "CURRENT", "ACME", "SYNB0000001")
    with pytest.raises(sqlite3.IntegrityError), db.transaction(conn):
        document_slots.insert_slot(conn, ghost, at=Clock().now())


def test_dsl_05_migration_0007_applies_over_a_populated_version_6_database() -> None:
    connection = connect(":memory:")
    connection.execute(
        "CREATE TABLE schema_version (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"
    )
    for number, path in db._available_migrations():
        if number <= 6:
            connection.executescript(path.read_text(encoding="utf-8"))
            connection.execute("INSERT INTO schema_version VALUES (?, datetime('now'))", (number,))
    insert_case_as_plain_sql(connection, CASE)
    add_document(connection)
    assert migrate(connection) == 10
    assert connection.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 1  # untouched
    tables = {
        r["name"] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    assert "document_slots" in tables
    connection.close()
