"""T-STUB-01: the four agent packages carry an honest stub marker and a contract-valid `run`."""

from __future__ import annotations

import importlib

import pytest

pytestmark = pytest.mark.unit


# CAM Writer is real since W2-SK-05; see T-CAM-150 and T-CAM-153
@pytest.mark.parametrize("name", ["policy", "structuring", "challenger"])
def test_t_stub_01_agent_stub_is_marked_and_has_run(name: str) -> None:
    module = importlib.import_module(f"saakshya.agents.{name}.agent")
    assert module.IS_STUB is True
    assert callable(module.run)


def test_t_stub_01_structuring_factory_returns_a_callable_for_a_bundle_and_a_planner() -> None:
    from tests.structuring.fake_planner import FakePlanner

    from saakshya.agents.structuring.agent import make_run
    from saakshya.agents.structuring.planner_port import Plan
    from saakshya.orchestrator import policy_wiring

    planner = FakePlanner(Plan(chosen=None, scenarios=(), reasons=("MIN_TICKET",)))
    assert callable(make_run(policy_wiring.load_active_bundle(), planner))
