"""T-NRM-01..: printed amount text to paise. Codes are literals, not read from the catalogue."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st
from synthetic.renderers.bank_statement import inr  # an independent producer of Indian grouping

from saakshya.ingestion.normalize.amounts import (
    MAX_PAISE,
    balance_paise,
    parse_amount,
)

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("text", "paise", "marker"),
    [
        ("0.00", 0, "NONE"),
        ("0.05", 5, "NONE"),
        ("1,234.00", 123400, "NONE"),
        ("12,34,567.89", 123456789, "NONE"),  # Indian grouping
        ("1,234,567.89", 123456789, "NONE"),  # Western grouping, same value
        ("1234567.89", 123456789, "NONE"),
        ("12,345", 1234500, "NONE"),  # no decimals: whole rupees
        ("1,23,456", 12345600, "NONE"),
        ("  1,000.00  ", 100000, "NONE"),
        ("Rs. 1,000.00", 100000, "NONE"),
        ("Rs 1,000.00", 100000, "NONE"),
        ("INR 1,000.00", 100000, "NONE"),
        ("₹1,000.00", 100000, "NONE"),
        ("-1,000.00", 100000, "MINUS"),
        ("(1,000.00)", 100000, "PARENS"),
        ("1,000.00 Dr", 100000, "DR"),
        ("1,000.00 CR", 100000, "CR"),
        ("1,000.00Dr", 100000, "DR"),
    ],
)
def test_nrm_01_accepted_forms(text: str, paise: int, marker: str) -> None:
    result = parse_amount(text)
    assert result.ok and result.error_code is None
    assert result.value is not None
    assert (result.value.magnitude_paise, result.value.sign_marker) == (paise, marker)
    assert result.value.unit_as_written == "INR"


@pytest.mark.parametrize(
    "text",
    [
        "1.234,56",  # European: comma after the point
        "1234,56",  # comma as decimal
        "1.234",  # three decimals, or a thousands point
        "12.5",  # one decimal
        "12.345",
        "1,23,4567",  # grouping that is neither Indian nor Western
        "1,234,56",
        "12,34",
        ",123",
        "1,,234",
        "1 234.00",
        "1,000.00 Dr Cr",  # two markers
        "-(1,000.00)",
        "-1,000.00 Dr",
        "(1,000.00",
        "1,000.00)",
        "".join(
            chr(0xFF10 + int(c)) if c.isdigit() else c for c in "123.00"
        ),  # full-width digits: refused, not normalised
        "١٢٣.00",  # Arabic-Indic digits
        "1,000.00​",  # zero-width space
        "10 lakh",  # a unit word is never rescaled
        "1.5 crore",
        "abc",
        "--5.00",
        "5.00.00",
    ],
)
def test_nrm_02_ambiguous_or_unreadable_values_are_refused_as_e_ing_008(text: str) -> None:
    result = parse_amount(text)
    assert result.value is None
    assert result.error_code == "E-ING-008"


@pytest.mark.parametrize(
    "text", ["$1,000.00", "USD 1,000.00", "1,000.00 EUR", "£1,000.00", "GBP 5.00"]
)
def test_nrm_03_other_currencies_are_e_ing_007(text: str) -> None:
    assert parse_amount(text).error_code == "E-ING-007"


@pytest.mark.parametrize("text", ["", "   ", "\t\n"])
def test_nrm_04_empty_is_e_ing_010(text: str) -> None:
    assert parse_amount(text).error_code == "E-ING-010"


def test_nrm_05_the_largest_allowed_amount_is_the_contract_limit() -> None:
    top = parse_amount(inr(MAX_PAISE))
    assert top.value is not None and top.value.magnitude_paise == MAX_PAISE
    over = parse_amount(inr(MAX_PAISE + 1))
    assert (over.value, over.error_code) == (None, "E-ING-010")


def test_nrm_06_balance_sign_follows_the_marker() -> None:
    def signed(text: str) -> int:
        value = parse_amount(text).value
        assert value is not None
        return balance_paise(value)

    assert signed("1,000.00") == 100000
    assert signed("1,000.00 Cr") == 100000
    assert signed("1,000.00 Dr") == -100000
    assert signed("-1,000.00") == -100000
    assert signed("(1,000.00)") == -100000


@given(st.integers(min_value=0, max_value=MAX_PAISE))
def test_nrm_07_every_amount_round_trips_in_every_accepted_form(paise: int) -> None:
    rupees, rest = divmod(paise, 100)
    forms = [inr(paise), f"{rupees:,}.{rest:02d}", f"{rupees}.{rest:02d}"]
    for text in forms:
        result = parse_amount(text)
        assert result.value is not None and result.value.magnitude_paise == paise, text


@given(st.text(max_size=40))
def test_nrm_08_arbitrary_text_never_raises_and_always_has_a_known_outcome(text: str) -> None:
    result = parse_amount(text)
    if result.value is None:
        assert result.error_code in {"E-ING-007", "E-ING-008", "E-ING-010"}
    else:
        assert result.error_code is None and 0 <= result.value.magnitude_paise <= MAX_PAISE
