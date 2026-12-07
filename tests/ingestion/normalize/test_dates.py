"""T-NRM-10..: printed date text to a date. Strict format, explicit order, ambiguity refused."""

from __future__ import annotations

from datetime import date

import pytest
from hypothesis import given
from hypothesis import strategies as st

from saakshya.ingestion.normalize.dates import DATE_FORMATS, infer_numeric_date_order, parse_date

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("text", "fmt", "expected"),
    [
        ("05/04/2025", "%d/%m/%Y", date(2025, 4, 5)),
        ("05-04-2025", "%d-%m-%Y", date(2025, 4, 5)),
        ("05.04.2025", "%d.%m.%Y", date(2025, 4, 5)),
        ("05-Apr-25", "%d-%b-%y", date(2025, 4, 5)),
        ("05-APR-25", "%d-%b-%y", date(2025, 4, 5)),
        ("05-Apr-2025", "%d-%b-%Y", date(2025, 4, 5)),
        ("29/02/2028", "%d/%m/%Y", date(2028, 2, 29)),  # a real leap day
        ("  31/03/2026 ", "%d/%m/%Y", date(2026, 3, 31)),
    ],
)
def test_nrm_10_declared_formats_are_read(text: str, fmt: str, expected: date) -> None:
    result = parse_date(text, fmt)
    assert result.value == expected and result.error_code is None and result.ok


@pytest.mark.parametrize(
    ("text", "fmt", "code"),
    [
        ("31/02/2025", "%d/%m/%Y", "E-ING-010"),  # not a real day
        ("29/02/2025", "%d/%m/%Y", "E-ING-010"),
        ("00/04/2025", "%d/%m/%Y", "E-ING-010"),
        ("05/13/2025", "%d/%m/%Y", "E-ING-010"),
        ("05-Xyz-25", "%d-%b-%y", "E-ING-010"),
        ("5/4/2025", "%d/%m/%Y", "E-ING-008"),  # not zero padded
        ("05/04/25", "%d/%m/%Y", "E-ING-008"),  # wrong year width
        ("05-04-2025", "%d/%m/%Y", "E-ING-008"),  # wrong separator
        ("2025-04-05", "%d/%m/%Y", "E-ING-008"),  # another order entirely
        ("05/04/2025 extra", "%d/%m/%Y", "E-ING-008"),
        (
            "".join(chr(0xFF10 + int(c)) if c.isdigit() else c for c in "05/04/2025"),
            "%d/%m/%Y",
            "E-ING-008",
        ),  # full-width digits
        ("", "%d/%m/%Y", "E-ING-008"),
    ],
)
def test_nrm_11_unreadable_or_impossible_dates_are_refused(text: str, fmt: str, code: str) -> None:
    result = parse_date(text, fmt)
    assert (result.value, result.error_code) == (None, code)


def test_nrm_12_an_undeclared_format_is_a_programming_error() -> None:
    with pytest.raises(ValueError, match="format"):
        parse_date("05/04/2025", "%m/%d/%Y")


@pytest.mark.parametrize(
    ("samples", "order"),
    [
        (["25/04/2025", "03/04/2025"], "DMY"),  # a day above 12 settles it
        (["04/25/2025", "03/04/2025"], "MDY"),  # a month field above 12 settles it the other way
        (["13.01.2025"], "DMY"),
    ],
)
def test_nrm_13_the_document_can_settle_the_order(samples: list[str], order: str) -> None:
    result = infer_numeric_date_order(samples)
    assert (result.order, result.error_code) == (order, None)


@pytest.mark.parametrize(
    "samples",
    [
        ["03/04/2026"],  # dd/mm or mm/dd: nothing settles it
        ["03/04/2026", "05/06/2026"],
        ["25/04/2025", "04/25/2025"],  # contradictory evidence
        [],
        ["not a date"],
    ],
)
def test_nrm_14_an_unsettled_order_is_refused_as_e_ing_008(samples: list[str]) -> None:
    result = infer_numeric_date_order(samples)
    assert (result.order, result.error_code) == (None, "E-ING-008")


@given(st.dates(min_value=date(2000, 1, 1), max_value=date(2099, 12, 31)))
def test_nrm_15_every_date_round_trips_in_every_format(day: date) -> None:
    for fmt in DATE_FORMATS:
        text = f"{day.day:02d}/{day.month:02d}/{day.year}" if fmt == "%d/%m/%Y" else None
        if fmt == "%d-%m-%Y":
            text = f"{day.day:02d}-{day.month:02d}-{day.year}"
        elif fmt == "%d.%m.%Y":
            text = f"{day.day:02d}.{day.month:02d}.{day.year}"
        elif fmt in ("%d-%b-%y", "%d-%b-%Y"):
            month = day.strftime("%b")
            text = (
                f"{day.day:02d}-{month}-{day.year % 100:02d}"
                if fmt == "%d-%b-%y"
                else f"{day.day:02d}-{month}-{day.year}"
            )
        assert text is not None
        assert parse_date(text, fmt).value == day


@given(st.text(max_size=30), st.sampled_from(sorted(DATE_FORMATS)))
def test_nrm_16_arbitrary_text_never_raises(text: str, fmt: str) -> None:
    result = parse_date(text, fmt)
    assert (result.value is None) == (result.error_code is not None)
