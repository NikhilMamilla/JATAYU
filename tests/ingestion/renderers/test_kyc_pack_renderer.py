"""T-KYR-01..: the synthetic KYC record renderer (W3-RS-07): deterministic, honest ground truth."""

from __future__ import annotations

import pytest
from synthetic.renderers.kyc_pack import FIELD_NAMES, Variant, printed_value, render_kyc_pack
from synthetic.scenarios.clean import build_scenario_a

pytestmark = pytest.mark.unit

A = build_scenario_a(1)[0].kyc_packs[0]


def test_kyr_01_the_same_pack_gives_the_same_bytes_and_truth() -> None:
    first, second = render_kyc_pack(A), render_kyc_pack(A)
    assert first.pdf == second.pdf and first.printed == second.printed
    filled = [n for n in FIELD_NAMES if getattr(A, n) is not None]
    assert [p.field for p in first.printed] == filled
    assert all(p.text == printed_value(A, p.field) for p in first.printed)
    assert A.gstin is None and "gstin" not in filled  # not printed when the pack has no value


@pytest.mark.parametrize(
    "kwargs",
    [
        {"variant": Variant.DELETED},
        {"variant": Variant.CLEAN, "field": "pan"},
        {"variant": Variant.DELETED, "field": "subject"},
        {"variant": Variant.ALTERED, "field": "pan"},
        {"variant": Variant.DELETED, "field": "pan", "text": "X"},
    ],
)
def test_kyr_02_a_variant_without_its_arguments_is_refused(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        render_kyc_pack(A, **kwargs)  # type: ignore[arg-type]
