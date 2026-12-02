"""Resolves one `AgentName` to the `AgentFn` the graph should call.

Owner: Nikhil. Allowed imports: contracts, store, llm, kernel, ingestion, agents.

A pure lookup with no graph-shape dependency (agent_harness.md, W1-09 brief: "the registry must
accept a real agent later without changing the graph"): it imports `saakshya.agents.<name>.agent`
by name and returns its `run` if present, else `stub_agents.generic_fallback`. Adding a real
`run()` under an agent's own package is enough for the next call to pick it up — nothing here or
in `graph.py` changes.
"""

from __future__ import annotations

from importlib import import_module

from saakshya.contracts.enums import AgentName
from saakshya.contracts.ports import AgentFn
from saakshya.orchestrator import stub_agents


def resolve(agent: AgentName) -> AgentFn:
    try:
        module = import_module(f"saakshya.agents.{agent.value}.agent")
    except ImportError:
        return stub_agents.generic_fallback(agent)
    run: AgentFn | None = getattr(module, "run", None)
    if run is None:
        return stub_agents.generic_fallback(agent)
    return run
