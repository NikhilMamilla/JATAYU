"""T-APR-01..: the synthetic loan application renderer (W3-RS-07): deterministic, honest ground truth."""

from __future__ import annotations

import pytest
from synthetic.renderers.loan_application import (
    FIELD_NAMES,
    Variant,
    inr,
    printed_value,
    render_loan_application,
)
from synthetic.scenarios.clean import build_scenario_a

pytestmark = pytest.mark.unit

A = build_scenario_a(1)[0].loan_applications[0]


def test_apr_01_the_same_application_gives_the_same_bytes_and_truth() -> None:
    first, second = render_loan_application(A), render_loan_application(A)
    assert first.pdf == second.pdf and first.printed == second.printed
    assert [p.field for p in first.printed] == list(FIELD_NAMES)
    assert all(p.text == printed_value(A, p.field) for p in first.printed)


@pytest.mark.parametrize(
    ("paise", "text"),
    [
        (0, "0.00"),
        (5, "0.05"),
        (100_000, "1,000.00"),
        (200_000_000, "20,00,000.00"),
        (12_345_678_901, "12,34,56,789.01"),
    ],
)
def test_apr_02_the_renderer_s_own_formatter_groups_the_indian_way(paise: int, text: str) -> None:
    assert inr(paise) == text


@pytest.mark.parametrize(
    "kwargs",
    [
        {"variant": Variant.DELETED},
        {"variant": Variant.CLEAN, "field": "pan"},
        {"variant": Variant.DELETED, "field": "mobile"},
        {"variant": Variant.ALTERED, "field": "pan"},
        {"variant": Variant.DELETED, "field": "pan", "text": "X"},
        {"variant": Variant.HIDDEN_TEXT},
        {"variant": Variant.CLEAN, "hidden_text": "X"},
    ],
)
def test_apr_03_a_variant_without_its_arguments_is_refused(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        render_loan_application(A, **kwargs)  # type: ignore[arg-type]
