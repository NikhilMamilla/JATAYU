"""`Period`: a calendar window with a canonical label, shared by every contract that carries a
reporting period (`Metric`, `GstReturn`, `ItrReturn`, `FinancialStatements`).

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

CCR-003 item 7 (`docs/contracts/decisions/CCR-003-004-decisions.md` A7). Helpers beyond label
computation (`fy_of`, `months_between`, `align`) live in `kernel/finance/periods.py`, not here:
this module is types and validation only.
"""

from __future__ import annotations

import calendar
from datetime import date
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, model_validator

PeriodKind = Literal["MONTH", "QUARTER", "FY", "RANGE"]


def _last_day_of_month(year: int, month: int) -> int:
    return calendar.monthrange(year, month)[1]


def _month_label(start: date) -> str:
    return f"{start.year:04d}-{start.month:02d}"


def _fy_label(fy_start_year: int) -> str:
    return f"FY{fy_start_year:04d}-{(fy_start_year + 1) % 100:02d}"


_QUARTER_FIRST_MONTH = {1: 4, 2: 7, 3: 10, 4: 1}


class Period(BaseModel):
    """A calendar window. `label` must be the canonical string for `kind`/`start`/`end` — it is
    never supplied freely, so two periods that mean the same window always compare equal."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: PeriodKind
    start: date
    end: date
    label: str

    @model_validator(mode="after")
    def _start_before_end(self) -> Self:
        if self.start > self.end:
            raise ValueError("period start must not be after end")
        return self

    @model_validator(mode="after")
    def _kind_matches_calendar_bounds_and_label(self) -> Self:
        if self.kind == "MONTH":
            expected_label = self._expect_month()
        elif self.kind == "QUARTER":
            expected_label = self._expect_quarter()
        elif self.kind == "FY":
            expected_label = self._expect_fy()
        else:
            expected_label = self._expect_range()
        if self.label != expected_label:
            raise ValueError(
                f"label {self.label!r} is not canonical for this {self.kind} period "
                f"(expected {expected_label!r})"
            )
        return self

    def _expect_month(self) -> str:
        if (
            self.start.day != 1
            or self.start.year != self.end.year
            or self.start.month != self.end.month
        ):
            raise ValueError("MONTH period must run from day 1 to the last day of one month")
        if self.end.day != _last_day_of_month(self.end.year, self.end.month):
            raise ValueError("MONTH period must end on the month's last day")
        return _month_label(self.start)

    def _expect_quarter(self) -> str:
        if self.start.day != 1:
            raise ValueError("QUARTER period must start on day 1 of its first month")
        qtr = None
        for candidate_qtr, first_month in _QUARTER_FIRST_MONTH.items():
            if self.start.month == first_month:
                qtr = candidate_qtr
                break
        if qtr is None:
            raise ValueError("QUARTER period must start on an Indian-FY quarter boundary")
        last_month = self.start.month + 2
        if self.end.year != self.start.year or self.end.month != last_month:
            raise ValueError("QUARTER period must span exactly three months")
        if self.end.day != _last_day_of_month(self.end.year, self.end.month):
            raise ValueError("QUARTER period must end on its last month's last day")
        fy_start_year = self.start.year if qtr != 4 else self.start.year - 1
        return f"{_fy_label(fy_start_year)}-Q{qtr}"

    def _expect_fy(self) -> str:
        if (self.start.month, self.start.day) != (4, 1):
            raise ValueError("FY period must start on 1 April")
        if (self.end.month, self.end.day) != (3, 31) or self.end.year != self.start.year + 1:
            raise ValueError("FY period must end on 31 March of the following year")
        return _fy_label(self.start.year)

    def _expect_range(self) -> str:
        return f"{self.start.isoformat()}..{self.end.isoformat()}"
