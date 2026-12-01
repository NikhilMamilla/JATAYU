"""kernel.finance.periods: calendar months, Indian financial years and quarters, coverage maths.

Owner: Sathwik
Allowed imports: the standard library (``calendar``, ``datetime``, ``dataclasses``).
Status: IMPLEMENTED (spike F5, Fri 4 Dec 2026). ``Period`` is a LOCAL stand-in for the contract
``Period`` proposed in CCR-003 item 7; after contracts v0.1 a thin adapter maps between them.

Conventions
- All ranges are INCLUSIVE at both ends (``start <= d <= end``).
- Indian financial year: 1 April to 31 March. ``FY2026-27`` = 1 Apr 2026 .. 31 Mar 2027.
- FY quarters (also the GST QRMP quarters): Q1 Apr-Jun, Q2 Jul-Sep, Q3 Oct-Dec, Q4 Jan-Mar.
- Labels are canonical: ``2026-04``, ``FY2026-27``, ``FY2026-27-Q1``, ``2026-06-15..2026-11-30``.
- No clock: "today" is never read; every date is passed in.

Failure behaviour: an impossible period (start after end, a MONTH that is not a whole calendar
month, a bad quarter number) is a programmer error and raises ``FinanceInputError``.
"""

from __future__ import annotations

import calendar
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Final, Literal

from saakshya.kernel.finance.numeric import FinanceInputError

PeriodKind = Literal["MONTH", "QUARTER", "FY", "RANGE"]
FY_START_MONTH: Final = 4
_ONE_DAY: Final = timedelta(days=1)


@dataclass(frozen=True, slots=True, order=True)
class Period:
    """An inclusive date range with a kind and a canonical label. Ordered by start, then end."""

    start: date
    end: date
    kind: PeriodKind
    label: str

    def __post_init__(self) -> None:
        if self.start > self.end:
            raise FinanceInputError("period start is after its end")
        if self.kind == "MONTH" and month_of(self.start) != (self.start, self.end):
            raise FinanceInputError("a MONTH period must be one whole calendar month")
        if self.kind == "FY" and fy_bounds(fy_start_year(self.start)) != (self.start, self.end):
            raise FinanceInputError("an FY period must run 1 April to 31 March")
        if self.kind == "QUARTER" and fy_quarter_bounds_of(self.start) != (self.start, self.end):
            raise FinanceInputError("a QUARTER period must be one whole FY quarter")

    @property
    def days(self) -> int:
        """Number of days, counting both ends."""
        return (self.end - self.start).days + 1

    def contains(self, day: date) -> bool:
        return self.start <= day <= self.end


# ------------------------------------------------------------------------------ months


def last_day_of_month(year: int, month: int) -> int:
    """28, 29, 30 or 31. Leap years follow the Gregorian rule (2028 yes, 2100 no, 2000 yes)."""
    return calendar.monthrange(year, month)[1]


def clamp_day(year: int, month: int, day: int) -> date:
    """The given day of the month, or the month's last day if the month is shorter (31 -> 30 Apr)."""
    if day < 1:
        raise FinanceInputError("day must be >= 1")
    return date(year, month, min(day, last_day_of_month(year, month)))


def month_of(day: date) -> tuple[date, date]:
    """First and last day of the calendar month containing ``day``."""
    return day.replace(day=1), day.replace(day=last_day_of_month(day.year, day.month))


def month_period(year: int, month: int) -> Period:
    start = date(year, month, 1)
    return Period(start, month_of(start)[1], "MONTH", f"{year:04d}-{month:02d}")


def month_period_of(day: date) -> Period:
    return month_period(day.year, day.month)


def next_month_start(day: date) -> date:
    return month_of(day)[1] + _ONE_DAY


# ------------------------------------------------------------------------------ financial years


def fy_start_year(day: date) -> int:
    """The calendar year in which the financial year containing ``day`` starts (31 Mar 2027 -> 2026)."""
    return day.year if day.month >= FY_START_MONTH else day.year - 1


def fy_bounds(start_year: int) -> tuple[date, date]:
    return date(start_year, FY_START_MONTH, 1), date(start_year + 1, FY_START_MONTH - 1, 31)


def fy_label(start_year: int) -> str:
    return f"FY{start_year:04d}-{(start_year + 1) % 100:02d}"


def fy_period(start_year: int) -> Period:
    start, end = fy_bounds(start_year)
    return Period(start, end, "FY", fy_label(start_year))


def fy_period_of(day: date) -> Period:
    return fy_period(fy_start_year(day))


def fy_quarter_number(day: date) -> int:
    """1 for Apr-Jun, 2 for Jul-Sep, 3 for Oct-Dec, 4 for Jan-Mar."""
    return ((day.month - FY_START_MONTH) % 12) // 3 + 1


def fy_quarter_bounds(start_year: int, quarter: int) -> tuple[date, date]:
    if quarter not in (1, 2, 3, 4):
        raise FinanceInputError("quarter must be 1, 2, 3 or 4")
    first_month = FY_START_MONTH + 3 * (quarter - 1)  # 4, 7, 10, 13
    year = start_year + (first_month - 1) // 12
    month = (first_month - 1) % 12 + 1
    start = date(year, month, 1)
    end_month = month + 2
    return start, date(year, end_month, last_day_of_month(year, end_month))


def fy_quarter_bounds_of(day: date) -> tuple[date, date]:
    return fy_quarter_bounds(fy_start_year(day), fy_quarter_number(day))


def fy_quarter_period(start_year: int, quarter: int) -> Period:
    start, end = fy_quarter_bounds(start_year, quarter)
    return Period(start, end, "QUARTER", f"{fy_label(start_year)}-Q{quarter}")


def fy_quarter_period_of(day: date) -> Period:
    return fy_quarter_period(fy_start_year(day), fy_quarter_number(day))


# ------------------------------------------------------------------------------ ranges and coverage


def range_period(start: date, end: date) -> Period:
    return Period(start, end, "RANGE", f"{start.isoformat()}..{end.isoformat()}")


def merge_ranges(ranges: Iterable[tuple[date, date]]) -> tuple[tuple[date, date], ...]:
    """Union of inclusive date ranges, sorted; overlapping AND touching ranges are merged.

    (1-30 Jun) + (1-31 Jul) -> (1 Jun-31 Jul): the next day after 30 Jun is 1 Jul, so no gap.
    """
    merged: list[tuple[date, date]] = []
    for start, end in sorted(ranges):
        if start > end:
            raise FinanceInputError("range start is after its end")
        if merged and start <= merged[-1][1] + _ONE_DAY:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return tuple(merged)


def full_months_within(start: date, end: date) -> tuple[Period, ...]:
    """Calendar months lying entirely inside ``start..end`` (15 Jun..30 Nov -> Jul..Nov)."""
    if start > end:
        raise FinanceInputError("range start is after its end")
    first = start if start.day == 1 else next_month_start(start)
    months: list[Period] = []
    cursor = first
    while month_of(cursor)[1] <= end:
        months.append(month_period_of(cursor))
        cursor = next_month_start(cursor)
    return tuple(months)


@dataclass(frozen=True, slots=True)
class Coverage:
    """Which calendar months a set of statement periods covers."""

    full_months: tuple[Period, ...]
    partial_months: tuple[Period, ...]
    gap_months: tuple[Period, ...]
    """Months between the first and last covered day with NO covered day at all."""


def coverage_of(ranges: Iterable[tuple[date, date]]) -> Coverage:
    """Classify every month touched by the overall span as full, partial or gap."""
    merged = merge_ranges(ranges)
    if not merged:
        return Coverage((), (), ())
    full: set[Period] = set()
    for start, end in merged:
        full.update(full_months_within(start, end))
    partial: list[Period] = []
    gaps: list[Period] = []
    cursor = merged[0][0].replace(day=1)
    while cursor <= merged[-1][1]:
        month = month_period_of(cursor)
        if month not in full:
            touched = any(start <= month.end and end >= month.start for start, end in merged)
            (partial if touched else gaps).append(month)
        cursor = next_month_start(cursor)
    return Coverage(tuple(sorted(full)), tuple(partial), tuple(gaps))


def last_n_days(month: Period, n: int) -> Period:
    """The last ``n`` days of a MONTH period as a RANGE (n=3, Feb 2028 -> 27..29 Feb)."""
    if month.kind != "MONTH":
        raise FinanceInputError("last_n_days needs a MONTH period")
    if not 1 <= n <= month.days:
        raise FinanceInputError("n must be between 1 and the number of days in the month")
    return range_period(month.end - timedelta(days=n - 1), month.end)
