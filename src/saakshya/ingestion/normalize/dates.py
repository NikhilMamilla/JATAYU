"""Printed date text -> `date`, or a refusal. Strict and explicit about the order.

A date is read only with a format the layout profile declares (`parse_date`). A date with no declared
format may be read only if the document itself settles the order (`infer_numeric_date_order`): any
day above 12 shows day-first, any month field above 12 shows month-first, and neither (or both)
means it is ambiguous and refused (E-ING-008, design B3). Nothing is guessed.

Strict means: fixed width, zero padded, one separator, and a real calendar day (E-ING-010 if not, for
example 31/02/2025). Two-digit years are read as 20yy. One format, day then month in words, also takes a day
without its zero (`1 Apr 2025`), because that is how it is printed.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal

from saakshya.contracts import ERROR_CATALOGUE

AMBIGUOUS_CODE: str = ERROR_CATALOGUE["E-ING-008"].code
FIELD_INVALID_CODE: str = ERROR_CATALOGUE["E-ING-010"].code

DETAIL_UNREADABLE = "the date does not match the declared format"
DETAIL_NOT_A_DAY = "the date is not a real calendar day"
DETAIL_AMBIGUOUS = "the date order (day first or month first) cannot be told from the document"

DateOrder = Literal["DMY", "MDY"]

_MONTHS = {
    name: number
    for number, name in enumerate(
        ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1
    )
}

# format -> (regex with named groups d, m, y)
DATE_FORMATS: dict[str, re.Pattern[str]] = {
    "%d/%m/%Y": re.compile(r"^(?P<d>[0-9]{2})/(?P<m>[0-9]{2})/(?P<y>[0-9]{4})$"),
    "%d-%m-%Y": re.compile(r"^(?P<d>[0-9]{2})-(?P<m>[0-9]{2})-(?P<y>[0-9]{4})$"),
    "%d.%m.%Y": re.compile(r"^(?P<d>[0-9]{2})\.(?P<m>[0-9]{2})\.(?P<y>[0-9]{4})$"),
    "%m/%d/%Y": re.compile(r"^(?P<m>[0-9]{2})/(?P<d>[0-9]{2})/(?P<y>[0-9]{4})$"),
    "%m-%d-%Y": re.compile(r"^(?P<m>[0-9]{2})-(?P<d>[0-9]{2})-(?P<y>[0-9]{4})$"),
    "%m.%d.%Y": re.compile(r"^(?P<m>[0-9]{2})\.(?P<d>[0-9]{2})\.(?P<y>[0-9]{4})$"),
    "%Y-%m-%d": re.compile(r"^(?P<y>[0-9]{4})-(?P<m>[0-9]{2})-(?P<d>[0-9]{2})$"),
    "%d-%b-%y": re.compile(r"^(?P<d>[0-9]{2})-(?P<m>[A-Za-z]{3})-(?P<y>[0-9]{2})$"),
    "%d/%m/%y": re.compile(r"^(?P<d>[0-9]{2})/(?P<m>[0-9]{2})/(?P<y>[0-9]{2})$"),
    "%m/%d/%y": re.compile(r"^(?P<m>[0-9]{2})/(?P<d>[0-9]{2})/(?P<y>[0-9]{2})$"),
    "%d-%m-%y": re.compile(r"^(?P<d>[0-9]{2})-(?P<m>[0-9]{2})-(?P<y>[0-9]{2})$"),
    "%m-%d-%y": re.compile(r"^(?P<m>[0-9]{2})-(?P<d>[0-9]{2})-(?P<y>[0-9]{2})$"),
    "%d %b %Y": re.compile(r"^(?P<d>[0-9]{1,2}) (?P<m>[A-Za-z]{3}),? (?P<y>[0-9]{4})$"),
    "%d-%b-%Y": re.compile(r"^(?P<d>[0-9]{2})-(?P<m>[A-Za-z]{3})-(?P<y>[0-9]{4})$"),
}


@dataclass(frozen=True, slots=True)
class DateResult:
    value: date | None
    error_code: str | None
    detail: str

    @property
    def ok(self) -> bool:
        return self.value is not None


def _refuse(code: str, detail: str) -> DateResult:
    return DateResult(None, code, detail)


def parse_date(text: str, date_format: str) -> DateResult:
    """Read `text` with one of `DATE_FORMATS`. An undeclared format is a programming error."""
    pattern = DATE_FORMATS.get(date_format)
    if pattern is None:
        raise ValueError("unsupported date format")
    match = pattern.match(text.strip()) if text.isascii() else None
    if match is None:
        return _refuse(AMBIGUOUS_CODE, DETAIL_UNREADABLE)
    day = int(match.group("d"))
    month_text = match.group("m")
    month = int(month_text) if month_text.isdigit() else _MONTHS.get(month_text.lower(), 0)
    year_text = match.group("y")
    year = int(year_text) if len(year_text) == 4 else 2000 + int(year_text)
    try:
        return DateResult(date(year, month, day), None, "ok")
    except ValueError:  # month 0 or 13, day 0 or 32, 31 February
        return _refuse(FIELD_INVALID_CODE, DETAIL_NOT_A_DAY)


_NUMERIC = re.compile(r"^([0-9]{1,2})[/.-]([0-9]{1,2})[/.-]([0-9]{2}|[0-9]{4})$")


@dataclass(frozen=True, slots=True)
class DateOrderResult:
    order: DateOrder | None
    error_code: str | None
    detail: str


def infer_numeric_date_order(samples: Sequence[str]) -> DateOrderResult:
    """Settle day-first or month-first from numeric dates printed in the document, or refuse."""
    day_first = month_first = False
    for sample in samples:
        match = _NUMERIC.match(sample.strip()) if sample.isascii() else None
        if match is None:
            continue
        first, second = int(match.group(1)), int(match.group(2))
        day_first |= first > 12
        month_first |= second > 12
    if day_first == month_first:  # no evidence, or contradictory evidence
        return DateOrderResult(None, AMBIGUOUS_CODE, DETAIL_AMBIGUOUS)
    return DateOrderResult("DMY" if day_first else "MDY", None, "ok")
