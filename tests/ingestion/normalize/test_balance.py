"""T-BAL-01..: the running-balance check reports breaks and never corrects anything."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from saakshya.ingestion.normalize.balance import (
    BalanceRow,
    BreakKind,
    StatedTotals,
    check_balances,
)

pytestmark = pytest.mark.unit


def chain(opening: int, moves: list[tuple[str, int]]) -> list[BalanceRow]:
    rows: list[BalanceRow] = []
    balance = opening
    for direction, amount in moves:
        balance += amount if direction == "CR" else -amount
        rows.append(BalanceRow(direction, amount, balance))  # type: ignore[arg-type]
    return rows


MOVES = [("CR", 1000), ("DR", 400), ("CR", 250), ("DR", 100)]


def test_bal_01_a_consistent_statement_is_clean() -> None:
    rows = chain(5000, MOVES)
    report = check_balances(5000, rows, StatedTotals(5000, 500, 1250, rows[-1].balance_paise))
    assert report.clean and report.breaks == () and report.row_status == ("OK",) * 4


def test_bal_02_a_wrong_amount_is_one_break_at_its_row() -> None:
    rows = chain(5000, MOVES)
    rows[1] = BalanceRow(
        "DR", 450, rows[1].balance_paise
    )  # printed amount wrong, balance as it was
    report = check_balances(5000, rows)
    assert [(b.kind, b.index) for b in report.breaks] == [(BreakKind.ROW, 1)]
    assert report.breaks[0].stated_paise == 5600 and report.breaks[0].computed_paise == 5550
    assert report.breaks[0].diff_paise == 50
    assert report.row_status == ("OK", "BREAK", "OK", "OK")  # no cascade


def test_bal_03_a_wrong_printed_balance_breaks_its_row_and_the_next() -> None:
    rows = chain(5000, MOVES)
    rows[1] = BalanceRow("DR", 400, rows[1].balance_paise + 7)
    assert [b.index for b in check_balances(5000, rows).breaks] == [1, 2]


def test_bal_04_a_deleted_row_breaks_the_row_after_it() -> None:
    rows = chain(5000, MOVES)
    del rows[1]
    assert [(b.kind, b.index) for b in check_balances(5000, rows).breaks] == [(BreakKind.ROW, 1)]


def test_bal_05_a_deleted_last_row_shows_only_in_the_closing_balance() -> None:
    rows = chain(5000, MOVES)
    stated = StatedTotals(None, None, None, rows[-1].balance_paise)
    del rows[-1]
    report = check_balances(5000, rows, stated)
    assert [b.kind for b in report.breaks] == [BreakKind.CLOSING]
    assert (
        report.breaks[0].diff_paise == -100
    )  # the printed closing is 100 lower than the rows give


def test_bal_06_opening_and_totals_are_checked_when_stated() -> None:
    rows = chain(5000, MOVES)
    report = check_balances(5000, rows, StatedTotals(4999, 501, 1249, rows[-1].balance_paise))
    assert [b.kind for b in report.breaks] == [
        BreakKind.OPENING,
        BreakKind.TOTAL_DEBITS,
        BreakKind.TOTAL_CREDITS,
    ]
    assert all(b.index is None for b in report.breaks)


def test_bal_07_without_an_opening_balance_rows_are_unverifiable_never_ok() -> None:
    rows = chain(5000, MOVES)
    report = check_balances(None, rows)
    # the first row cannot be checked; later rows chain from printed balances and can be
    assert report.row_status == ("UNVERIFIABLE", "OK", "OK", "OK")
    assert not report.all_rows_verified and not report.clean and report.breaks == ()


def test_bal_08_an_overdraft_is_just_a_negative_number() -> None:
    rows = chain(100, [("DR", 500), ("CR", 200)])
    assert rows[0].balance_paise == -400
    assert check_balances(100, rows).clean


def test_bal_09_no_rows_is_clean_and_checks_the_closing_against_the_opening() -> None:
    assert check_balances(100, []).clean
    report = check_balances(100, [], StatedTotals(closing_paise=90))
    assert [b.kind for b in report.breaks] == [BreakKind.CLOSING]


def test_bal_10_checking_never_changes_its_input() -> None:
    rows = chain(5000, MOVES)
    rows[1] = BalanceRow("DR", 450, rows[1].balance_paise)
    before = list(rows)
    check_balances(5000, rows)
    assert rows == before


@given(
    st.integers(min_value=-(10**9), max_value=10**9),
    st.lists(
        st.tuples(st.sampled_from(["CR", "DR"]), st.integers(min_value=1, max_value=10**7)),
        max_size=40,
    ),
)
def test_bal_11_any_consistent_chain_is_clean(opening: int, moves: list[tuple[str, int]]) -> None:
    rows = chain(opening, moves)
    credits = sum(a for d, a in moves if d == "CR")
    debits = sum(a for d, a in moves if d == "DR")
    closing = rows[-1].balance_paise if rows else opening
    assert check_balances(opening, rows, StatedTotals(opening, debits, credits, closing)).clean


@given(
    st.lists(
        st.tuples(st.sampled_from(["CR", "DR"]), st.integers(min_value=1, max_value=10**7)),
        min_size=1,
        max_size=40,
    ),
    st.integers(min_value=0, max_value=39),
    st.integers(min_value=1, max_value=10**6),
)
def test_bal_12_changing_any_one_amount_is_always_caught_at_that_row(
    moves: list[tuple[str, int]], pick: int, delta: int
) -> None:
    rows = chain(0, moves)
    victim = pick % len(rows)
    rows[victim] = BalanceRow(
        rows[victim].direction, rows[victim].amount_paise + delta, rows[victim].balance_paise
    )
    assert [b.index for b in check_balances(0, rows).breaks] == [victim]
