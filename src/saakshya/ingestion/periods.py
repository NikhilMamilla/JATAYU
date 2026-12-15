"""A printed date window -> the contract `Period`, with its canonical kind and label.

Owner: Sathwik (W3-SW-01). Layer: L2 (ingestion). Allowed imports: contracts only.

A document prints a start and an end date; the contract wants a `Period` whose `kind` and `label` are
canonical for them. `period_from_dates` tries the calendar kinds the contract knows (an Indian financial
year, a quarter of one, a month) and falls back to `RANGE`, so the same printed window always gives the
same `Period`. The three calendar kinds cannot overlap (they differ in length), so the order of the
tries does not change the answer. Nothing is rounded or widened: dates are used as printed, and a start
after the end gives `None` (the caller refuses the document).
"""

from __future__ import annotations

from datetime import date

from pydantic import ValidationError

from saakshya.contracts.period import Period, PeriodKind

_QUARTER_OF_MONTH = {4: 1, 7: 2, 10: 3, 1: 4}


def _fy(start_year: int) -> str:
    return f"FY{start_year:04d}-{(start_year + 1) % 100:02d}"


def _candidates(start: date, end: date) -> list[tuple[PeriodKind, str]]:
    fy_year = start.year if start.month >= 4 else start.year - 1
    found: list[tuple[PeriodKind, str]] = [("FY", _fy(start.year))]
    quarter = _QUARTER_OF_MONTH.get(start.month)
    if quarter is not None:
        found.append(("QUARTER", f"{_fy(fy_year)}-Q{quarter}"))
    found.append(("MONTH", f"{start.year:04d}-{start.month:02d}"))
    found.append(("RANGE", f"{start.isoformat()}..{end.isoformat()}"))
    return found


def period_from_dates(start: date, end: date) -> Period | None:
    """The canonical `Period` for the printed window, or None if the contract refuses every kind."""
    for kind, label in _candidates(start, end):
        try:
            return Period(kind=kind, start=start, end=end, label=label)
        except ValidationError:
            continue
    return None
