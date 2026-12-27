"""H2: a bank statement whose table header is printed on two lines. Synthetic data only.

The style `two-line-header` is also in `bank_styles.STYLES`, so every promise of `test_bank_styles.py` holds for it:
read row for row as printed, one changed number named, any other wrong copy refused. This file adds what is special
about two lines: the lower line belongs to the label above it, a page that repeats the header is read again, and a
header that is only half there is still refused."""

from __future__ import annotations

import dataclasses

import pytest
from tests.ingestion.parsers.bank_styles import OPENING, STYLES, render, transactions

from saakshya.ingestion.parsers.bank.parse import parse_bank_statement

pytestmark = pytest.mark.unit

TWO = next(s for s in STYLES if s.name == "two-line-header")
WITH_OPENING = dataclasses.replace(TWO, before=(*TWO.before, "Opening Balance : 2,50,000.00"))


def test_a_header_on_two_lines_is_read_with_every_value() -> None:
    rows = transactions(90)  # three pages, the header printed again on each
    result = parse_bank_statement(render(WITH_OPENING, rows))
    assert result.statement is not None, result.failure
    got = result.statement
    assert got.page_count >= 2
    assert [
        (r.txn_date, r.amount_paise if r.direction == "CR" else -r.amount_paise) for r in got.rows
    ] == [(t.day, t.paise) for t in rows]
    assert [r.value_date for r in got.rows] == [t.day for t in rows]
    assert [r.ref for r in got.rows] == [t.ref for t in rows]
    assert got.opening_paise == OPENING and got.balance.clean
    assert got.rows[-1].balance_paise == OPENING + sum(t.paise for t in rows)


def test_without_its_second_line_the_header_names_no_amount_column_and_is_refused() -> None:
    half = dataclasses.replace(
        TWO, header_below=()
    )  # "Withdrawal", "Deposit", "Running": not enough on their own
    result = parse_bank_statement(render(half, transactions(12)))
    assert result.statement is None and result.failure is not None
    assert result.failure.code == "E-ING-004"


def test_a_second_line_under_the_wrong_columns_is_refused() -> None:
    """The amounts' second halves moved under the narration: the labels no longer stack, nothing is guessed."""
    moved = dataclasses.replace(
        TWO, header_below=(("date", "Date"), ("narration", "Amount Amount Balance"))
    )
    result = parse_bank_statement(render(moved, transactions(12)))
    assert result.statement is None


def test_a_changed_amount_under_a_two_line_header_is_named() -> None:
    def change(number: int, cells: dict[str, str]) -> None:
        if number == 7:
            for role in ("debit", "credit"):
                if cells[role]:
                    cells[role] = "77,777.00"

    result = parse_bank_statement(render(WITH_OPENING, transactions(30), change=change))
    assert result.statement is not None
    breaks = result.statement.balance.breaks
    assert [(b.kind, b.index) for b in breaks] == [("ROW", 6)]
