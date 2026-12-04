"""Agent 8: CAM Writer (STUB).

Owner: Saket
Allowed imports: contracts, kernel, ports
Status: STUB (3 Dec 2026). The claim builder and section planner are Week 2/3 work; the verifier (verifier.py) is already real. The stub writes no CAM version.

`run` never raises, never reads `ctx.llm` (an LLM is optional and the stub does not need one),
fabricates no finding, metric, objection or message, and reports status `inconclusive` with
`missing` = AGENT_STUB so the orchestrator and the officer can see it did no work.
"""

from __future__ import annotations

from typing import Final

from saakshya.contracts.agent_io import AgentContext, AgentInput, AgentOutput
from saakshya.contracts.enums import AgentName, AgentStatus

IS_STUB: Final = True
AGENT: Final = AgentName.CAM_WRITER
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
