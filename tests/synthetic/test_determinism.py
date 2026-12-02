"""Determinism (W1-08 acceptance): same seed gives byte-identical output; different seeds
differ; no wall-clock time, network or unseeded randomness is involved."""

from __future__ import annotations

import pytest
from synthetic.generator.bundle import CaseBundle
from tests.synthetic.conftest import ALL_SCENARIOS

pytestmark = pytest.mark.unit


def _all_json(bundle: CaseBundle) -> list[str]:
    return [d.model_dump_json() for d in bundle.documents] + [
        e.model_dump_json() for e in bundle.evidence
    ]


@pytest.mark.parametrize("scenario_name", sorted(ALL_SCENARIOS))
def test_same_seed_is_byte_identical(scenario_name: str) -> None:
    builder = ALL_SCENARIOS[scenario_name]
    bundle_1, label_1 = builder(1)
    bundle_2, label_2 = builder(1)
    assert _all_json(bundle_1) == _all_json(bundle_2)
    assert label_1.model_dump_json() == label_2.model_dump_json()


@pytest.mark.parametrize("scenario_name", sorted(ALL_SCENARIOS))
def test_different_seed_differs(scenario_name: str) -> None:
    builder = ALL_SCENARIOS[scenario_name]
    bundle_1, _ = builder(1)
    bundle_2, _ = builder(2)
    assert _all_json(bundle_1) != _all_json(bundle_2)
    assert bundle_1.case_id != bundle_2.case_id
