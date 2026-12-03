"""T-ORC: the registry finds a real agent's `run` when one exists, and falls back to the
generic stub otherwise — the registry must accept a real agent later without changing the
graph (W1-09 brief)."""

from __future__ import annotations

import pytest

from saakshya.contracts.enums import AgentName
from saakshya.orchestrator import registry, stub_agents

pytestmark = pytest.mark.unit


def test_resolve_finds_the_real_cash_flow_stub() -> None:
    from saakshya.agents.cash_flow import agent as cash_flow_agent

    assert registry.resolve(AgentName.CASH_FLOW) is cash_flow_agent.run


def test_resolve_falls_back_for_an_agent_with_no_module_yet() -> None:
    fn = registry.resolve(AgentName.INTAKE)
    assert fn.__module__ == stub_agents.__name__


def test_resolve_falls_back_for_an_agent_package_with_no_run() -> None:
    """`agents.challenger` exists (`__init__.py` only, no `agent.py`/`run`) — same fallback
    path as a missing package entirely."""
    fn = registry.resolve(AgentName.CHALLENGER)
    assert fn.__module__ == stub_agents.__name__
