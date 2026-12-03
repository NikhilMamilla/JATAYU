"""Business vintage in whole calendar months (CCR-004 addendum A8). Pure: the caller passes "today" from `ctx.clock`.

Owner: Rishith.
"""

from __future__ import annotations

from datetime import date


def whole_calendar_months(start: date, today: date) -> int | None:
    """Full calendar months from `start` to `today`; a month counts only once its day-of-month is reached
    (15 Jan -> 14 Feb is 0, 15 Jan -> 15 Feb is 1). For a start on the 31st, a shorter month counts on its
    last day (31 Jan -> 29 Feb 2028 is 1). Returns None when `start` is after `today` (a future date is a data
    error, never a negative vintage)."""
    if start > today:
        return None
    months = (today.year - start.year) * 12 + (today.month - start.month)
    if today.day < start.day and not _is_last_day(today):
        months -= 1
    return months


def _is_last_day(day: date) -> bool:
    next_day = date.fromordinal(day.toordinal() + 1)
    return next_day.month != day.month
