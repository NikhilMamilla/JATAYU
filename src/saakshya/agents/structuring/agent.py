"""Agent 6: Loan Structuring (STUB).

Owner: Saket
Allowed imports: contracts, kernel, ports
Status: STUB (3 Dec 2026). Structuring is Week 2 work: amount, tenure and EMI come from ctx.formulas.calc and the policy pricing table, never from maths in this module. The stub computes nothing and writes no proposal.

`run` never raises, never reads `ctx.llm` (an LLM is optional and the stub does not need one),
fabricates no finding, metric, objection or message, and reports status `inconclusive` with
`missing` = AGENT_STUB so the orchestrator and the officer can see it did no work.
"""

from __future__ import annotations

from typing import Final

from saakshya.contracts.agent_io import AgentContext, AgentInput, AgentOutput
from saakshya.contracts.enums import AgentName, AgentStatus
from saakshya.contracts.ports import AgentFn
from saakshya.kernel.policy import PolicyBundle

IS_STUB: Final = True
AGENT: Final = AgentName.STRUCTURING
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


def make_run(bundle: PolicyBundle) -> AgentFn:
    """The factory the graph calls when a policy bundle is wired, as for Policy. The body is still
    the stub: the bundle (pricing, structuring limits) is read by the real agent in a later step."""
    del bundle

    def _run(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
        return run(ctx, inp)

    return _run
