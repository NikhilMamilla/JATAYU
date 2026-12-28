"""K1: the status that the policy fact depends on. Only 6 full months in a row, with no hole, are OK."""

from __future__ import annotations

from datetime import date

import pytest
from tests.finance.test_bounces_balances_dedupe import stmt_id, tx

from saakshya.kernel.finance.bounces import bounce_count

pytestmark = pytest.mark.unit


def _returns(*days: date) -> list:  # type: ignore[type-arg]
    return [tx(d, "DR", 100_00, "NACH RTN INSUFF BAL") for d in days]


SIX = {stmt_id("S1"): (date(2026, 1, 1), date(2026, 6, 30))}


def test_k1_six_full_months_with_no_returned_cheque_are_ok_and_zero() -> None:
    result = bounce_count([], SIX, 6)
    assert (result.status, result.count, result.months_used) == ("OK", 0, 6)


def test_k1_six_full_months_with_four_returns_are_ok_and_four() -> None:
    days = [date(2026, m, 5) for m in (1, 2, 3, 4)]
    result = bounce_count(_returns(*days), SIX, 6)
    assert (result.status, result.count) == ("OK", 4)


def test_k1_six_months_with_one_month_missing_are_partial() -> None:
    periods = {
        stmt_id("S1"): (date(2026, 1, 1), date(2026, 3, 31)),
        stmt_id("S2"): (date(2026, 5, 1), date(2026, 8, 31)),  # April is missing
    }
    assert bounce_count([], periods, 6).status == "PARTIAL"


def test_k1_three_months_are_partial_even_with_no_returned_cheque() -> None:
    periods = {stmt_id("S1"): (date(2026, 4, 1), date(2026, 6, 30))}
    result = bounce_count([], periods, 6)
    assert (result.status, result.months_used) == ("PARTIAL", 3)


def test_k1_twelve_months_are_ok_and_count_only_the_last_six() -> None:
    periods = {stmt_id("S1"): (date(2025, 7, 1), date(2026, 6, 30))}
    early = date(2025, 8, 5)  # outside the last six months
    result = bounce_count(_returns(early, date(2026, 2, 5)), periods, 6)
    assert (result.status, result.count, result.months_used) == ("OK", 1, 6)
