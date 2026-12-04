"""Agent 1: Intake (STUB).

Owner: Hansika
Layer: L3 (agents)
Allowed imports: contracts, kernel, ports. Never ingestion: Intake reaches ingestion only through
`ctx.ingest`.
Status: STUB (Fri 4 Dec 2026). The real Intake (document classification, validation and scan
findings from `ctx.ingest`, the optional LLM doc-type suggestion) is Week 2 work. The stub does none
of it.

`run` never raises, never reads `ctx` (not `ctx.ingest`, not `ctx.llm`), invents no document,
finding, metric, fact or evidence id, and reports status `inconclusive` with `missing` = AGENT_STUB,
so the orchestrator and the officer can see it did no work. Same pattern as the Challenger stub.
STATUS: see docs/architecture/ingestion/STATUS.md.
"""

from __future__ import annotations

from typing import Final

from saakshya.contracts.agent_io import AgentContext, AgentInput, AgentOutput
from saakshya.contracts.enums import AgentName, AgentStatus

IS_STUB: Final = True
AGENT: Final = AgentName.INTAKE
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
