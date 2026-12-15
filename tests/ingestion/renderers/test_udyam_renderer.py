"""T-UDR-01..: the synthetic Udyam certificate renderer (W3-RS-07): deterministic, honest ground truth."""

from __future__ import annotations

import pytest
from synthetic.renderers.udyam import FIELD_NAMES, Variant, printed_value, render_udyam
from synthetic.scenarios.clean import build_scenario_a

pytestmark = pytest.mark.unit

A = build_scenario_a(1)[0].udyam_records[0]


def test_udr_01_the_same_record_gives_the_same_bytes() -> None:
    assert render_udyam(A).pdf == render_udyam(A).pdf
    assert render_udyam(A).pdf != render_udyam(A, value_shift=10).pdf


def test_udr_02_the_ground_truth_is_every_filled_field_once_in_print_order() -> None:
    rendered = render_udyam(A)
    filled = [n for n in FIELD_NAMES if getattr(A, n) is not None]
    assert [p.field for p in rendered.printed] == filled
    assert [p.ordinal for p in rendered.printed] == list(range(1, len(filled) + 1))
    assert all(p.text == printed_value(A, p.field) and p.page == 1 for p in rendered.printed)
    assert rendered.pdf.startswith(b"%PDF-")


@pytest.mark.parametrize("field", FIELD_NAMES)
def test_udr_03_a_field_with_no_value_is_not_printed(field: str) -> None:
    # Since the generator batch (#222) scenarios A, B and C fill every Udyam field, so the empty field is made here
    # rather than taken from the scenario data, which can change again.
    record = A.model_copy(update={field: None})
    assert getattr(record, field) is None
    assert field not in {p.field for p in render_udyam(record).printed}
    assert printed_value(record, field) is None


def test_udr_04_the_variants_change_exactly_one_field() -> None:
    deleted = render_udyam(A, Variant.DELETED, field="pan")
    assert "pan" not in {p.field for p in deleted.printed} and deleted.changed_field == "pan"
    altered = render_udyam(A, Variant.ALTERED, field="pan", text="SYNCS0000X")
    assert [p.text for p in altered.printed if p.field == "pan"] == ["SYNCS0000X"]
    duplicated = render_udyam(A, Variant.DUPLICATED, field="pan", text="SYNCS0000X")
    assert [p.text for p in duplicated.printed if p.field == "pan"] == [A.pan, "SYNCS0000X"]
    hidden = render_udyam(A, Variant.HIDDEN_TEXT, hidden_text="HIDDEN")
    assert hidden.printed == render_udyam(A).printed and hidden.hidden_text == "HIDDEN"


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
def test_udr_05_a_variant_without_its_arguments_is_refused(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        render_udyam(A, **kwargs)  # type: ignore[arg-type]
