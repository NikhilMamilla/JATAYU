"""Canonical `Period` builders for the generator: FY, calendar month and Indian-FY quarter
(the quarter since W2-SW-13: scenario B's quarterly GSTR-3B). No free RANGE period.

Owner: Nikhil.
"""

from __future__ import annotations

import calendar
from datetime import date

from saakshya.contracts import Period


def fy_period(fy_start_year: int) -> Period:
    """1 Apr `fy_start_year` to 31 Mar `fy_start_year + 1`."""
    return Period(
        kind="FY",
        start=date(fy_start_year, 4, 1),
        end=date(fy_start_year + 1, 3, 31),
        label=f"FY{fy_start_year:04d}-{(fy_start_year + 1) % 100:02d}",
    )


def quarter_period(fy_start_year: int, quarter: int) -> Period:
    """Quarter 1 to 4 of the Indian FY starting 1 Apr `fy_start_year` (Q1 = Apr to Jun)."""
    if quarter not in (1, 2, 3, 4):
        raise ValueError("quarter must be 1, 2, 3 or 4")
    first = (4, 7, 10, 1)[quarter - 1]
    year = fy_start_year if quarter < 4 else fy_start_year + 1
    last_day = calendar.monthrange(year, first + 2)[1]
    return Period(
        kind="QUARTER",
        start=date(year, first, 1),
        end=date(year, first + 2, last_day),
        label=f"FY{fy_start_year:04d}-{(fy_start_year + 1) % 100:02d}-Q{quarter}",
    )


def month_period(year: int, month: int) -> Period:
    last_day = calendar.monthrange(year, month)[1]
    return Period(
        kind="MONTH",
        start=date(year, month, 1),
        end=date(year, month, last_day),
        label=f"{year:04d}-{month:02d}",
    )
