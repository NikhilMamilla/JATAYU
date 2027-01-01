"""H5: an edited copy of a bank statement that was used in another case (`NEARLY_SAME`).

The exact match (`SAVED_AGAIN`) compares the period and the first and last five rows with their balances, so an
edited copy that still adds up is missed: one amount changed and every balance after it moved, a row left out, or a
number changed in the first or last rows. `NEARLY_SAME` finds it: the same bank and last four digits, at least ten
rows, and at least 90% of the rows the same in date, direction and amount. It is a warning only."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator

import pytest
from synthetic.lab.make import Choice, make
from tests.api.test_reused_statement import _VISIBLE, _case, _rows, _sha, _statement

from saakshya.api.reuse_view import MIN_NEAR_ROWS, nearly_same, reuse_view
from saakshya.contracts.transactions import Transaction
from saakshya.store.db import connect_and_migrate

pytestmark = pytest.mark.unit


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


def _shifted(rows: list[Transaction], at: int, by: int) -> list[Transaction]:
    """One amount changed and every balance after it moved with it: the copy still adds up."""
    out = list(rows)
    out[at] = out[at].model_copy(update={"amount_paise": out[at].amount_paise + by})
    sign = 1 if out[at].direction == "CR" else -1
    for i in range(at, len(out)):
        out[i] = out[i].model_copy(
            update={"balance_after_paise": out[i].balance_after_paise + sign * by}
        )
    return out


def _left_out(rows: list[Transaction], at: int) -> list[Transaction]:
    """One row taken out and every balance after it moved, so the copy still adds up."""
    gone = rows[at].amount_paise * (1 if rows[at].direction == "CR" else -1)
    after = [
        r.model_copy(update={"balance_after_paise": r.balance_after_paise - gone})
        for r in rows[at + 1 :]
    ]
    return [*rows[:at], *after]


def _found(conn: sqlite3.Connection) -> list[tuple[str, str, str | None]]:
    return [(x.other_case_id, x.how, x.detail) for x in reuse_view(conn, "CASE-B", _VISIBLE)]


def test_h5_01_an_edit_that_still_adds_up_is_found(conn: sqlite3.Connection) -> None:
    a, b = _sha("first"), _sha("edited")
    _case(conn, "CASE-A", sha=a, statement=_statement(a))
    _case(conn, "CASE-B", sha=b, statement=_statement(b, txns=_shifted(_rows(b), 7, 5_000_00)))
    assert _found(conn) == [("CASE-A", "NEARLY_SAME", "13 of 14")]
    (hit,) = reuse_view(conn, "CASE-B", _VISIBLE)
    assert hit.statement_ev_id is not None and not hit.same_business


@pytest.mark.parametrize("at", [0, 13])
def test_h5_02_a_number_changed_in_the_first_or_last_row_is_found(
    conn: sqlite3.Connection, at: int
) -> None:
    a, b = _sha("first"), _sha("edited")
    rows = _rows(b)
    rows[at] = rows[at].model_copy(update={"amount_paise": rows[at].amount_paise + 1_00})
    _case(conn, "CASE-A", sha=a, statement=_statement(a))
    _case(conn, "CASE-B", sha=b, statement=_statement(b, txns=rows))
    assert _found(conn) == [("CASE-A", "NEARLY_SAME", "13 of 14")]


def test_h5_03_a_row_left_out_is_found(conn: sqlite3.Connection) -> None:
    a, b = _sha("first"), _sha("edited")
    rows = _rows(b)
    _case(conn, "CASE-A", sha=a, statement=_statement(a))
    _case(conn, "CASE-B", sha=b, statement=_statement(b, txns=_left_out(rows, 6)))
    assert _found(conn) == [("CASE-A", "NEARLY_SAME", "13 of 14")]


@pytest.mark.parametrize(("changed", "found"), [(1, True), (2, False)])
def test_h5_04_ninety_percent_of_ten_rows_is_the_line(
    conn: sqlite3.Connection, changed: int, found: bool
) -> None:
    a, b = _sha("first"), _sha("edited")
    rows = _rows(b, MIN_NEAR_ROWS)
    for i in (2, 6)[:changed]:
        rows[i] = rows[i].model_copy(update={"amount_paise": rows[i].amount_paise + 1_00})
    _case(conn, "CASE-A", sha=a, statement=_statement(a, txns=_rows(a, MIN_NEAR_ROWS)))
    _case(conn, "CASE-B", sha=b, statement=_statement(b, txns=rows))
    assert _found(conn) == ([("CASE-A", "NEARLY_SAME", "9 of 10")] if found else [])


def test_h5_05_too_few_rows_are_never_nearly_the_same(conn: sqlite3.Connection) -> None:
    a, b = _sha("first"), _sha("edited")
    rows = _rows(b, MIN_NEAR_ROWS - 1)
    rows[3] = rows[3].model_copy(update={"amount_paise": rows[3].amount_paise + 1_00})
    _case(conn, "CASE-A", sha=a, statement=_statement(a, txns=_rows(a, MIN_NEAR_ROWS - 1)))
    _case(conn, "CASE-B", sha=b, statement=_statement(b, txns=rows))
    assert _found(conn) == []


@pytest.mark.parametrize(
    "change", [{"masked": "XXXXXX9999"}, {"bank": "ICICI Bank"}, {"masked": None}, {"bank": None}]
)
def test_h5_06_another_account_or_bank_is_not_the_same_statement(
    conn: sqlite3.Connection, change: dict[str, object]
) -> None:
    a, b = _sha("first"), _sha("edited")
    _case(conn, "CASE-A", sha=a, statement=_statement(a))
    _case(
        conn,
        "CASE-B",
        sha=b,
        statement=_statement(b, txns=_shifted(_rows(b), 7, 5_000_00), **change),
    )  # type: ignore[arg-type]
    assert _found(conn) == []


def test_h5_07_an_exact_copy_is_still_saved_again_and_said_once(conn: sqlite3.Connection) -> None:
    a, b = _sha("first"), _sha("again")
    _case(conn, "CASE-A", sha=a, statement=_statement(a))
    _case(conn, "CASE-B", sha=b, statement=_statement(b))
    assert _found(conn) == [("CASE-A", "SAVED_AGAIN", None)]


def test_h5_08_the_same_business_applying_again_stays_one_calm_line(
    conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Same name and same PAN: the business applies again, so it is one calm line, not a warning."""
    from saakshya.api import reuse_view as module

    a, b = _sha("first"), _sha("edited")
    _case(conn, "CASE-A", sha=a, statement=_statement(a))
    _case(conn, "CASE-B", sha=b, statement=_statement(b, txns=_shifted(_rows(b), 7, 5_000_00)))
    read_all = module._read_all

    def with_one_pan(c: sqlite3.Connection, case_id: str) -> dict[str, module._Case]:
        everything = read_all(c, case_id)
        for case in everything.values():
            case.applicant_pan = "ABCDE1234F"
        return everything

    monkeypatch.setattr(module, "_read_all", with_one_pan)
    found = reuse_view(conn, "CASE-B", {"CASE-A": "Anand Traders", "CASE-B": "Anand Traders"})
    assert [(x.how, x.same_business) for x in found] == [("NEARLY_SAME", True)]


def test_h5_09_two_different_honest_statements_are_not_nearly_the_same(
    conn: sqlite3.Connection,
) -> None:
    a, b = _sha("honest-a"), _sha("honest-b")
    _case(conn, "CASE-A", sha=a, statement=_statement(a, txns=_rows(a, step=1)))
    _case(conn, "CASE-B", sha=b, statement=_statement(b, txns=_rows(b, step=4, start=9_000_00)))
    assert _found(conn) == []


def test_h5_10_fifty_different_lab_statements_are_never_nearly_the_same() -> None:
    """Real PDFs of `synthetic/lab/make.py`, read by the real bank reader. Compared pairwise on the rows alone, as if
    every one had the same bank and last four digits: no pair is near, so the warning cannot come from the rows."""
    from saakshya.ingestion.parsers.bank.parse import parse_bank_statement

    rows = []
    for seed in range(1, 51):
        files, _ = make(Choice("none", seed=seed, amount=1_00_000 + 7_000 * seed))
        read = parse_bank_statement(next(f.pdf for f in files if f.slot == "BANK_STATEMENT"))
        assert read.statement is not None, read.failure
        rows.append(
            tuple(
                (r.txn_date.isoformat(), r.direction, r.amount_paise) for r in read.statement.rows
            )
        )
    near = [
        (i, j)
        for i in range(50)
        for j in range(i + 1, 50)
        if nearly_same(rows[i], rows[j]) is not None
    ]
    assert near == []
    assert nearly_same(rows[0], rows[0]) == (
        len(rows[0]),
        len(rows[0]),
    )  # the same rows are near: the check is live
