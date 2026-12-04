"""Round-trip and invalid-example tests for the money module."""

from __future__ import annotations

from decimal import Decimal

import pytest

from saakshya.contracts.money import Money, ParsedAmount, format_inr

pytestmark = pytest.mark.unit


def test_parsed_amount_round_trip() -> None:
    original = ParsedAmount(value=Decimal("12.50"), unit_as_written="LAKH")
    restored = ParsedAmount.model_validate_json(original.model_dump_json())
    assert restored == original
    assert '"12.50"' in original.model_dump_json()  # Decimal serialises as a string, not a float


def test_parsed_amount_rejects_unknown_field() -> None:
    with pytest.raises(ValueError):
        ParsedAmount.model_validate({"value": "1.0", "unit_as_written": "LAKH", "extra": 1})


def test_parsed_amount_rejects_unknown_unit() -> None:
    with pytest.raises(ValueError):
        ParsedAmount.model_validate({"value": "1.0", "unit_as_written": "DOLLARS"})


def test_parsed_amount_raw_text_and_sign_marker_default_for_backwards_compatibility() -> None:
    original = ParsedAmount(value=Decimal("12.50"), unit_as_written="LAKH")
    assert original.raw_text == "" and original.sign_marker == "NONE"


def test_parsed_amount_raw_text_and_sign_marker() -> None:
    amount = ParsedAmount(
        value=Decimal("1234.00"),
        unit_as_written="INR",
        raw_text="1,234.00 Dr",
        sign_marker="DR",
    )
    assert amount.raw_text == "1,234.00 Dr" and amount.sign_marker == "DR"
    with pytest.raises(ValueError):
        ParsedAmount(value=Decimal("1.00"), unit_as_written="INR", sign_marker="NOT_A_MARKER")


def test_money_from_rupees_decimal_exact() -> None:
    assert Money.from_rupees_decimal(Decimal("123.45")) == 12345
    assert Money.from_rupees_decimal(Decimal("0")) == 0


def test_money_from_rupees_decimal_rejects_sub_paise_precision() -> None:
    with pytest.raises(ValueError, match="not a whole number of paise"):
        Money.from_rupees_decimal(Decimal("1.005"))


def test_format_inr_indian_grouping() -> None:
    assert format_inr(123456789) == "₹12,34,567.89"
    assert format_inr(100) == "₹1.00"
    assert format_inr(0) == "₹0.00"
