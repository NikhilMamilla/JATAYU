"""Shared fixtures for tests/synthetic/."""

from __future__ import annotations

import pytest
from synthetic.generator.bundle import CaseBundle
from synthetic.labels import ScenarioLabel
from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c

ALL_SCENARIOS: dict[str, object] = {
    "A_clean": build_scenario_a,
    "B_circular": lambda seed: build_scenario_b(seed, include_related_statements=True),
    "B_circular_single_account": lambda seed: build_scenario_b(
        seed, include_related_statements=False
    ),
    "C_hidden_instruction": build_scenario_c,
}


@pytest.fixture(params=sorted(ALL_SCENARIOS))
def scenario_name(request: pytest.FixtureRequest) -> str:
    return request.param  # type: ignore[no-any-return]


@pytest.fixture
def built_case(scenario_name: str) -> tuple[CaseBundle, ScenarioLabel]:
    return ALL_SCENARIOS[scenario_name](1)  # type: ignore[operator]
