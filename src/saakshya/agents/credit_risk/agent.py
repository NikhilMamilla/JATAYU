# STUB: replaced in Week 2 by the real agent
"""Credit-Risk agent (agent 4) - HONEST STUB for the walking skeleton.

Owner: Rishith. Written on contracts 0.2.2, checked against the frozen 1.0.0 (`AgentFn = Callable[[AgentContext, AgentInput], AgentOutput]`).
What this stub does: returns a contract-valid `AgentOutput` for the CREDIT_RISK agent with `status=ok` and nothing else.
What it deliberately does NOT do: no findings, no metrics, no `RiskAssessment`, no writes through `ctx.out`, no LLM
(`ctx.llm` is never read), no clock, no I/O. Nothing is fabricated: a stubbed run produces no credit-risk facts at all.
Why a stub: the real agent's facts depend on Hansika's parsers and on CCR-004 addendum A (bureau history months,
DPD thresholds, `field_ev_ids` keys); see docs/architecture/scoring/credit_risk_design.md sections 1, 6 and 8.
The real agent (Week 2) reads through `ctx.case`, runs the identity checks (`identity.py`) and the scorecard
(`kernel.scoring`), converts with `kernel.scoring.to_risk_assessment`, and writes through `ctx.out`.
"""

from __future__ import annotations

from typing import Final

from saakshya.contracts.agent_io import AgentContext, AgentInput, AgentOutput
from saakshya.contracts.enums import AgentName, AgentStatus

IS_STUB: Final = True


def run(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
    """Stub agent: never raises, never reads `ctx` (so `ctx.llm` and `ctx.out` are never touched)."""
    del ctx  # deliberately unused: the stub must not read inputs it would then ignore
    return AgentOutput(
        case_id=inp.case_id,
        run_id=inp.run_id,
        agent=AgentName.CREDIT_RISK,
        status=AgentStatus.OK,
        duration_ms=0,
    )
