"""T-PER-01..03: a printed date window -> the contract `Period` with its canonical kind and label
(`ingestion/periods.py`, W3-SW-01). Shared by the GSTR-3B and financial-statements conversions."""

from __future__ import annotations

from datetime import date

import pytest
from synthetic.scenarios.circular import build_scenario_b
from synthetic.scenarios.clean import build_scenario_a
from synthetic.scenarios.hidden_instruction import build_scenario_c

from saakshya.contracts.period import Period
from saakshya.ingestion.periods import period_from_dates

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------------- periods


@pytest.mark.parametrize(
    ("start", "end", "kind", "label"),
    [
        (date(2025, 4, 1), date(2026, 3, 31), "FY", "FY2025-26"),
        (date(2025, 4, 1), date(2025, 6, 30), "QUARTER", "FY2025-26-Q1"),
        (date(2025, 7, 1), date(2025, 9, 30), "QUARTER", "FY2025-26-Q2"),
        (date(2025, 10, 1), date(2025, 12, 31), "QUARTER", "FY2025-26-Q3"),
        (date(2026, 1, 1), date(2026, 3, 31), "QUARTER", "FY2025-26-Q4"),
        (date(2025, 4, 1), date(2025, 4, 30), "MONTH", "2025-04"),
        (date(2026, 2, 1), date(2026, 2, 28), "MONTH", "2026-02"),
        (date(2025, 4, 2), date(2026, 3, 31), "RANGE", "2025-04-02..2026-03-31"),
        (date(2025, 1, 1), date(2025, 12, 31), "RANGE", "2025-01-01..2025-12-31"),
    ],
)
def test_per_01_a_printed_window_gets_its_canonical_kind_and_label(
    start: date, end: date, kind: str, label: str
) -> None:
    expected = Period(kind=kind, start=start, end=end, label=label)  # type: ignore[arg-type]
    assert period_from_dates(start, end) == expected


def test_per_02_a_start_after_the_end_is_none() -> None:
    assert period_from_dates(date(2026, 4, 1), date(2026, 3, 31)) is None


def test_per_03_every_scenario_period_maps_to_itself() -> None:
    periods = []
    for build in (build_scenario_a, build_scenario_b, build_scenario_c):
        bundle, _ = build(1)
        periods += [g.period for g in bundle.gst_returns]
        periods += [f.period for f in bundle.financial_statements]
    assert periods
    for period in periods:
        assert period_from_dates(period.start, period.end) == period
