"""Canonical `Period` builders for the generator (FY and calendar-month windows only — the
synthetic documents never need a QUARTER or free RANGE period).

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


def month_period(year: int, month: int) -> Period:
    last_day = calendar.monthrange(year, month)[1]
    return Period(
        kind="MONTH",
        start=date(year, month, 1),
        end=date(year, month, last_day),
        label=f"{year:04d}-{month:02d}",
    )
