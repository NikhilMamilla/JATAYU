"""T-BRR-01..: the synthetic bureau report renderer (W3-RS-07): deterministic, honest ground truth."""

from __future__ import annotations

import pytest
from synthetic.renderers.bureau_report import (
    FIELD_NAMES,
    Variant,
    printed_value,
    render_bureau_report,
)
from synthetic.scenarios.clean import build_scenario_a

pytestmark = pytest.mark.unit

A = build_scenario_a(1)[0].bureau_reports[0]


def test_brr_01_the_same_report_gives_the_same_bytes() -> None:
    assert render_bureau_report(A).pdf == render_bureau_report(A).pdf
    assert render_bureau_report(A).pdf != render_bureau_report(A, account_rows=2).pdf


def test_brr_02_the_ground_truth_is_every_printed_field_once_in_order() -> None:
    rendered = render_bureau_report(A)
    assert [p.field for p in rendered.printed] == list(FIELD_NAMES)
    assert [p.ordinal for p in rendered.printed] == list(range(1, len(FIELD_NAMES) + 1))
    assert all(p.text == printed_value(A, p.field) for p in rendered.printed)
    assert printed_value(A, "utilisation_bp") == "20.00"


def test_brr_03_unknown_and_none_are_not_printed() -> None:
    blank = A.model_copy(update={"report_kind": "UNKNOWN", "bureau_score": None})
    fields = {p.field for p in render_bureau_report(blank).printed}
    assert "report_kind" not in fields and "bureau_score" not in fields


@pytest.mark.parametrize(
    "kwargs",
    [
        {"variant": Variant.DELETED},
        {"variant": Variant.CLEAN, "field": "pan"},
        {"variant": Variant.DELETED, "field": "mobile"},
        {"variant": Variant.ALTERED, "field": "pan"},
        {"variant": Variant.DELETED, "field": "pan", "text": "X"},
        {"variant": Variant.CLEAN, "account_rows": -1},
    ],
)
def test_brr_04_a_variant_without_its_arguments_is_refused(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        render_bureau_report(A, **kwargs)  # type: ignore[arg-type]
