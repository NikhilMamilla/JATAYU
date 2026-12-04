"""Agent 7: Challenger (STUB).

Owner: Saket
Allowed imports: contracts, kernel, ports
Status: STUB (4 Dec 2026). The real Challenger (deterministic checklist, optional LLM critique,
loop control) is Week 2 work. The stub does none of it.

`run` never raises, never reads `ctx.llm`, fabricates no finding, metric, objection or message,
and reports status `inconclusive` with `missing` = AGENT_STUB so the orchestrator and the officer
can see it did no work. `run` was held back on 3 Dec because `tests/orchestrator/test_registry.py`
asserted that the Challenger had no `run`; that test no longer depends on any real agent (PR #46).
The objection and message builders already exist in `contract_adapter.py`.
"""

from __future__ import annotations

from typing import Final

from saakshya.contracts.agent_io import AgentContext, AgentInput, AgentOutput
from saakshya.contracts.enums import AgentName, AgentStatus

IS_STUB: Final = True
AGENT: Final = AgentName.CHALLENGER
MISSING_STUB: Final = "AGENT_STUB"


def run(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
    """`AgentFn` for this agent (contracts.ports.AgentFn)."""
    del ctx  # the stub reads nothing from the context
    return AgentOutput(
        case_id=inp.case_id,
        run_id=inp.run_id,
        agent=AGENT,
        status=AgentStatus.INCONCLUSIVE,
        missing=(MISSING_STUB,),
        duration_ms=0,
    )
