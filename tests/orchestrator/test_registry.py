"""T-ORC: the registry finds a real agent's `run` when one exists, and falls back to the
generic stub otherwise — the registry must accept a real agent later without changing the
graph (W1-09 brief)."""

from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest

from saakshya.contracts.enums import AgentName
from saakshya.orchestrator import registry, stub_agents

pytestmark = pytest.mark.unit


def test_resolve_finds_a_real_agents_run(monkeypatch: pytest.MonkeyPatch) -> None:
    """Independent of any real agent (unlike relying on cash_flow's own module staying a
    stub with exactly this `run`): injects a throwaway module under a name no real agent
    package uses, so this stays true whichever agents are real or stubs."""

    def fake_run(ctx: object) -> object:  # pragma: no cover - never actually called
        raise NotImplementedError

    fake_name = "definitely_not_a_real_agent_for_this_test"
    monkeypatch.setitem(
        sys.modules, f"saakshya.agents.{fake_name}.agent", SimpleNamespace(run=fake_run)
    )
    fake_agent = SimpleNamespace(value=fake_name)
    assert registry.resolve(fake_agent) is fake_run  # type: ignore[arg-type]


def test_resolve_falls_back_when_no_module_exists_for_the_name() -> None:
    """Independent of which real agents exist at any given time (`resolve` only needs
    `.value`, never checks enum membership): a name no `saakshya.agents.<name>.agent` module
    will ever use, so this never depends on Intake or any other agent staying unimplemented."""
    fake_agent = SimpleNamespace(value="definitely_not_a_real_agent_xyz")
    fn = registry.resolve(fake_agent)  # type: ignore[arg-type]
    assert fn.__module__ == stub_agents.__name__


def test_resolve_returns_a_callable_for_every_agent_name() -> None:
    """Resolution works whether or not a real `run` exists yet for a given agent — this does
    not assert which path (`stub_agents` or a real module) was taken, so it stays true once
    Intake (or any other agent) gets a real `agents.<name>.agent.run`."""
    for agent in AgentName:
        assert callable(registry.resolve(agent))


def test_resolve_falls_back_for_an_agent_package_with_no_run() -> None:
    """`agents.challenger` exists (`__init__.py` only, no `agent.py`/`run`) — same fallback
    path as a missing package entirely."""
    fn = registry.resolve(AgentName.CHALLENGER)
    assert fn.__module__ == stub_agents.__name__
