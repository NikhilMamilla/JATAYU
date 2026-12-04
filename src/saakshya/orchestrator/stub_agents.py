"""The registry's generic fallback (`agent_harness.md`: "the orchestrator's registry falls
back to a stub (`stub_agents.py`, W1-09)").

Owner: Nikhil. Allowed imports: contracts, store, llm, kernel, ingestion, agents.

This is orchestrator infrastructure, not any agent's domain logic: it stands in only for an
`AgentName` that has no real `agents.<name>.agent.run` yet (Intake, Policy, Structuring,
Challenger, CAM Writer, as of this session — `registry.py`). It never fabricates a finding,
metric or objection, and never reads `ctx` — it has nothing of its own to compute from it.
Once a teammate adds a real `run()` for their agent, `registry.resolve` finds it and this
fallback is no longer reached for that `AgentName`; the graph itself does not change.
"""

from __future__ import annotations

from saakshya.contracts.agent_io import AgentContext, AgentInput, AgentOutput
from saakshya.contracts.enums import AgentName, AgentStatus
from saakshya.contracts.ports import AgentFn

MISSING_NOT_IMPLEMENTED = "AGENT_NOT_IMPLEMENTED"


def generic_fallback(agent: AgentName) -> AgentFn:
    """One `AgentFn` closed over `agent`, so `AgentOutput.agent` is always correct."""

    def _run(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
        del ctx  # never read: this stub has no domain logic of its own
        return AgentOutput(
            case_id=inp.case_id,
            run_id=inp.run_id,
            agent=agent,
            status=AgentStatus.INCONCLUSIVE,
            missing=(MISSING_NOT_IMPLEMENTED,),
            duration_ms=0,
        )

    return _run
