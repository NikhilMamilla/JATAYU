"""A consent record (H6): added by an officer or admin to a case that exists, and never changed or deleted."""

from __future__ import annotations

import sqlite3

import pytest
from tests.store.conftest import FakeClock, insert_case_as_plain_sql

from saakshya.contracts.enums import Role
from saakshya.contracts.ids import CaseId
from saakshya.store import consents
from saakshya.store.repos import consents as repo
from saakshya.store.repos import users

pytestmark = pytest.mark.unit

CASE = CaseId("CASE-0000000001")


@pytest.fixture
def ready(conn: sqlite3.Connection, clock: FakeClock) -> sqlite3.Connection:
    insert_case_as_plain_sql(conn, CASE)
    for user_id, role in (
        ("u-officer", Role.OFFICER),
        ("u-admin", Role.ADMIN),
        ("u-analyst", Role.ANALYST),
    ):
        users.insert_user(
            conn, user_id=user_id, username=user_id, password_hash="x", role=role, at=clock.now()
        )
    conn.commit()
    return conn


def _record(
    conn: sqlite3.Connection, clock: FakeClock, by: str = "u-officer", case_id: CaseId = CASE
) -> repo.Consent:
    return consents.record(
        conn,
        clock,
        case_id,
        basis="SIGNED_FORM",
        purpose="Assess this loan application",
        notice_version="v1",
        by=by,
    )


def test_a_record_is_added_and_read_back_in_order(
    ready: sqlite3.Connection, clock: FakeClock
) -> None:
    first = _record(ready, clock)
    second = consents.record(
        ready,
        clock,
        CASE,
        basis="ON_A_CALL",
        purpose="Read the bureau report",
        notice_version="v2",
        by="u-admin",
    )
    assert repo.list_for_case(ready, CASE) == [first, second]
    assert first.consent_id != second.consent_id
    assert (first.recorded_by, first.basis, first.notice_version) == (
        "u-officer",
        "SIGNED_FORM",
        "v1",
    )


def test_records_of_the_same_moment_stay_in_the_order_they_were_added(
    ready: sqlite3.Connection,
) -> None:
    # a new clock each time: one same moment
    added = [_record(ready, FakeClock()) for _ in range(6)]
    assert repo.list_for_case(ready, CASE) == added


def test_an_analyst_may_not_record_and_nothing_is_written(
    ready: sqlite3.Connection, clock: FakeClock
) -> None:
    with pytest.raises(consents.MayNotRecordError):
        _record(ready, clock, by="u-analyst")
    with pytest.raises(consents.MayNotRecordError):
        _record(ready, clock, by="u-nobody")
    assert repo.list_for_case(ready, CASE) == []


def test_no_record_for_a_case_that_does_not_exist(
    ready: sqlite3.Connection, clock: FakeClock
) -> None:
    with pytest.raises(LookupError):
        _record(ready, clock, case_id=CaseId("CASE-0000000099"))
    assert ready.execute("SELECT COUNT(*) FROM case_consents").fetchone()[0] == 0


def test_a_record_is_never_changed_or_deleted(ready: sqlite3.Connection, clock: FakeClock) -> None:
    kept = _record(ready, clock)
    with pytest.raises(sqlite3.IntegrityError, match="never changed"):
        ready.execute("UPDATE case_consents SET purpose = 'something else'")
    with pytest.raises(sqlite3.IntegrityError, match="never deleted"):
        ready.execute("DELETE FROM case_consents")
    ready.rollback()
    assert repo.list_for_case(ready, CASE) == [kept]


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("basis", "SPOKEN"),
        ("purpose", ""),
        ("purpose", "x" * 201),
        ("notice_version", ""),
        ("notice_version", "v" * 21),
    ],
)
def test_the_table_refuses_a_bad_value(ready: sqlite3.Connection, column: str, value: str) -> None:
    row = {"basis": "SIGNED_FORM", "purpose": "Assess", "notice_version": "v1", column: value}
    with pytest.raises(sqlite3.IntegrityError):
        ready.execute(
            "INSERT INTO case_consents VALUES ('CNS-1', ?, ?, ?, ?, 'u-officer', '2026-12-28T10:00:00+00:00')",
            (CASE, row["basis"], row["purpose"], row["notice_version"]),
        )
