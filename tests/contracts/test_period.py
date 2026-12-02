"""Period: calendar-bounds validation and canonical labels (CCR-003 item 7 / decisions A7)."""

from __future__ import annotations

from datetime import date

import pytest

from saakshya.contracts.period import Period

pytestmark = pytest.mark.unit


def test_month_period_accepts_canonical_label() -> None:
    p = Period(kind="MONTH", start=date(2026, 4, 1), end=date(2026, 4, 30), label="2026-04")
    assert p.label == "2026-04"


def test_month_period_rejects_wrong_label() -> None:
    with pytest.raises(ValueError, match="not canonical"):
        Period(kind="MONTH", start=date(2026, 4, 1), end=date(2026, 4, 30), label="2026-05")


def test_month_period_rejects_partial_month() -> None:
    with pytest.raises(ValueError):
        Period(kind="MONTH", start=date(2026, 4, 1), end=date(2026, 4, 29), label="2026-04")


@pytest.mark.parametrize(
    ("start", "end", "label"),
    [
        (date(2026, 4, 1), date(2026, 6, 30), "FY2026-27-Q1"),
        (date(2026, 7, 1), date(2026, 9, 30), "FY2026-27-Q2"),
        (date(2026, 10, 1), date(2026, 12, 31), "FY2026-27-Q3"),
        (date(2027, 1, 1), date(2027, 3, 31), "FY2026-27-Q4"),
    ],
)
def test_quarter_period_canonical_labels(start: date, end: date, label: str) -> None:
    p = Period(kind="QUARTER", start=start, end=end, label=label)
    assert p.label == label


def test_quarter_period_rejects_non_boundary_start() -> None:
    with pytest.raises(ValueError):
        Period(kind="QUARTER", start=date(2026, 5, 1), end=date(2026, 7, 31), label="x")


def test_fy_period_canonical_label() -> None:
    p = Period(kind="FY", start=date(2026, 4, 1), end=date(2027, 3, 31), label="FY2026-27")
    assert p.label == "FY2026-27"


def test_fy_period_rejects_wrong_bounds() -> None:
    with pytest.raises(ValueError):
        Period(kind="FY", start=date(2026, 1, 1), end=date(2026, 12, 31), label="FY2025-26")


def test_range_period_canonical_label() -> None:
    p = Period(
        kind="RANGE",
        start=date(2026, 6, 15),
        end=date(2026, 11, 30),
        label="2026-06-15..2026-11-30",
    )
    assert p.label == "2026-06-15..2026-11-30"


def test_range_period_rejects_wrong_label() -> None:
    with pytest.raises(ValueError):
        Period(
            kind="RANGE",
            start=date(2026, 6, 15),
            end=date(2026, 11, 30),
            label="2026-06-15..2026-12-01",
        )


def test_start_after_end_is_rejected() -> None:
    with pytest.raises(ValueError, match="start must not be after end"):
        Period(kind="RANGE", start=date(2026, 12, 1), end=date(2026, 1, 1), label="x")


def test_period_is_frozen_and_rejects_extra_fields() -> None:
    p = Period(kind="MONTH", start=date(2026, 4, 1), end=date(2026, 4, 30), label="2026-04")
    with pytest.raises(ValueError):
        Period.model_validate(
            {"kind": "MONTH", "start": p.start, "end": p.end, "label": p.label, "extra": 1}
        )
