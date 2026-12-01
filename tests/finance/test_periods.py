"""Tests for kernel.finance.periods (spike F5): T-PER-xx and P-PER-xx. Expected values from the calendar."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from saakshya.kernel.finance.numeric import FinanceInputError
from saakshya.kernel.finance.periods import (
    Period,
    clamp_day,
    coverage_of,
    full_months_within,
    fy_period,
    fy_period_of,
    fy_quarter_number,
    fy_quarter_period,
    fy_quarter_period_of,
    last_day_of_month,
    last_n_days,
    merge_ranges,
    month_period,
    month_period_of,
    range_period,
)

pytestmark = pytest.mark.unit
PROPS = settings(max_examples=300, deadline=None, database=None)


@pytest.mark.parametrize(
    ("year", "month", "expected"),
    [
        (2028, 2, 29),  # divisible by 4: leap
        (2027, 2, 28),
        (2100, 2, 28),  # divisible by 100 but not 400: not leap
        (2000, 2, 29),  # divisible by 400: leap
        (2026, 4, 30),
        (2026, 12, 31),
    ],
)
def test_t_per_01_last_day_of_month(year: int, month: int, expected: int) -> None:
    assert last_day_of_month(year, month) == expected


def test_t_per_02_clamp_day() -> None:
    assert clamp_day(2026, 4, 31) == date(2026, 4, 30)  # EMI due on the 31st, April has 30
    assert clamp_day(2027, 2, 30) == date(2027, 2, 28)
    assert clamp_day(2028, 2, 31) == date(2028, 2, 29)
    assert clamp_day(2026, 5, 15) == date(2026, 5, 15)
    with pytest.raises(FinanceInputError):
        clamp_day(2026, 5, 0)


def test_t_per_03_month_period() -> None:
    feb = month_period(2028, 2)
    assert (feb.start, feb.end, feb.label, feb.days) == (
        date(2028, 2, 1),
        date(2028, 2, 29),
        "2028-02",
        29,
    )
    assert month_period_of(date(2026, 12, 31)).label == "2026-12"


@pytest.mark.parametrize(
    ("day", "label"),
    [
        (date(2026, 4, 1), "FY2026-27"),  # first day of the FY
        (date(2027, 3, 31), "FY2026-27"),  # last day of the same FY
        (date(2026, 3, 31), "FY2025-26"),  # one day earlier: previous FY
        (date(2027, 1, 15), "FY2026-27"),  # January belongs to the FY that started last April
        (date(2099, 6, 1), "FY2099-00"),  # two-digit end year wraps
    ],
)
def test_t_per_04_financial_year_of(day: date, label: str) -> None:
    assert fy_period_of(day).label == label


def test_t_per_05_fy_bounds_include_leap_day() -> None:
    fy = fy_period(2027)  # 1 Apr 2027 .. 31 Mar 2028 contains 29 Feb 2028
    assert (fy.start, fy.end) == (date(2027, 4, 1), date(2028, 3, 31))
    assert fy.days == 366
    assert fy_period(2026).days == 365


@pytest.mark.parametrize(
    ("day", "quarter", "label", "start", "end"),
    [
        (date(2026, 4, 1), 1, "FY2026-27-Q1", date(2026, 4, 1), date(2026, 6, 30)),
        (date(2026, 9, 30), 2, "FY2026-27-Q2", date(2026, 7, 1), date(2026, 9, 30)),
        (date(2026, 10, 1), 3, "FY2026-27-Q3", date(2026, 10, 1), date(2026, 12, 31)),
        # Q4 is January-March of the NEXT calendar year (the QRMP trap).
        (date(2027, 2, 14), 4, "FY2026-27-Q4", date(2027, 1, 1), date(2027, 3, 31)),
    ],
)
def test_t_per_06_fy_quarters(day: date, quarter: int, label: str, start: date, end: date) -> None:
    assert fy_quarter_number(day) == quarter
    period = fy_quarter_period_of(day)
    assert (period.label, period.start, period.end) == (label, start, end)


def test_t_per_07_invalid_periods_are_programmer_errors() -> None:
    with pytest.raises(FinanceInputError):
        Period(date(2026, 5, 2), date(2026, 5, 1), "RANGE", "x")  # start after end
    with pytest.raises(FinanceInputError):
        Period(date(2026, 5, 2), date(2026, 5, 31), "MONTH", "2026-05")  # not from day 1
    with pytest.raises(FinanceInputError):
        Period(date(2026, 1, 1), date(2026, 12, 31), "FY", "x")  # calendar year, not FY
    with pytest.raises(FinanceInputError):
        Period(date(2026, 4, 1), date(2026, 5, 31), "QUARTER", "x")  # two months
    with pytest.raises(FinanceInputError):
        fy_quarter_period(2026, 5)


def test_t_per_08_valid_constructed_kinds_pass_validation() -> None:
    assert fy_quarter_period(2026, 4).kind == "QUARTER"
    assert fy_period(2026).kind == "FY"
    assert range_period(date(2026, 6, 15), date(2026, 11, 30)).label == "2026-06-15..2026-11-30"


def test_t_per_09_full_months_within_mid_month_statement() -> None:
    # T-MC-01 of the finance design note: 15 Jun..30 Nov 2026 -> Jul, Aug, Sep, Oct, Nov.
    months = full_months_within(date(2026, 6, 15), date(2026, 11, 30))
    assert [m.label for m in months] == ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]
    assert full_months_within(date(2026, 6, 2), date(2026, 6, 30)) == ()
    assert [m.label for m in full_months_within(date(2026, 6, 1), date(2026, 6, 30))] == ["2026-06"]
    with pytest.raises(FinanceInputError):
        full_months_within(date(2026, 6, 2), date(2026, 6, 1))


def test_t_per_10_merge_ranges_touching_and_overlapping() -> None:
    jun = (date(2026, 6, 1), date(2026, 6, 30))
    jul = (date(2026, 7, 1), date(2026, 7, 31))
    overlap = (date(2026, 7, 15), date(2026, 8, 10))
    later = (date(2026, 10, 1), date(2026, 10, 31))
    assert merge_ranges([later, jul, jun, overlap]) == (
        (date(2026, 6, 1), date(2026, 8, 10)),
        later,
    )
    assert merge_ranges([]) == ()
    with pytest.raises(FinanceInputError):
        merge_ranges([(date(2026, 6, 2), date(2026, 6, 1))])


def test_t_per_11_coverage_full_partial_gap() -> None:
    # Statement A 15 Jun..31 Jul, statement B 1 Sep..20 Oct: June partial, July full,
    # August gap (no covered day), September full, October partial.
    cov = coverage_of(
        [(date(2026, 9, 1), date(2026, 10, 20)), (date(2026, 6, 15), date(2026, 7, 31))]
    )
    assert [m.label for m in cov.full_months] == ["2026-07", "2026-09"]
    assert [m.label for m in cov.partial_months] == ["2026-06", "2026-10"]
    assert [m.label for m in cov.gap_months] == ["2026-08"]
    assert coverage_of([]).full_months == ()


def test_t_per_12_last_n_days() -> None:
    assert last_n_days(month_period(2028, 2), 3).label == "2028-02-27..2028-02-29"
    assert last_n_days(month_period(2026, 6), 1).label == "2026-06-30..2026-06-30"
    with pytest.raises(FinanceInputError):
        last_n_days(month_period(2026, 6), 31)
    with pytest.raises(FinanceInputError):
        last_n_days(fy_period(2026), 3)


def test_t_per_13_contains() -> None:
    june = month_period(2026, 6)
    assert june.contains(date(2026, 6, 1)) and june.contains(date(2026, 6, 30))
    assert not june.contains(date(2026, 7, 1))


# ------------------------------------------------------------------------------ properties

days = st.dates(min_value=date(2000, 1, 1), max_value=date(2100, 12, 31))


@PROPS
@given(days)
def test_p_per_01_every_day_is_in_exactly_its_month_quarter_and_fy(day: date) -> None:
    for period in (month_period_of(day), fy_quarter_period_of(day), fy_period_of(day)):
        assert period.contains(day)
    assert not fy_period_of(day).contains(fy_period_of(day).end + timedelta(days=1))


@PROPS
@given(st.lists(st.tuples(days, st.integers(min_value=0, max_value=400)), max_size=6), st.randoms())
def test_p_per_02_coverage_is_order_independent_and_consistent(
    raw: list[tuple[date, int]], rnd: object
) -> None:
    ranges = [
        (start, min(start + timedelta(days=length), date(2100, 12, 31))) for start, length in raw
    ]
    shuffled = list(ranges)
    rnd.shuffle(shuffled)  # type: ignore[attr-defined]
    cov = coverage_of(ranges)
    assert cov == coverage_of(shuffled)
    merged = merge_ranges(ranges)
    for month in cov.full_months:  # a full month lies inside one merged range
        assert any(s <= month.start and month.end <= e for s, e in merged)
    labels = [m.label for m in cov.full_months + cov.partial_months + cov.gap_months]
    assert len(labels) == len(set(labels))  # no month is in two classes
