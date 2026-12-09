"""Agent 8: CAM Writer, template-only path (REAL, W2-SK-05).

Owner: Saket
Allowed imports: contracts, kernel, ports
Status: IMPLEMENTED (9 Dec 2026). No model call: every sentence is a template whose placeholders
are filled by code, then checked by the verifier (`planner.py`, `writer.py`, `claims.py`). The LLM
reword path of the design (section 5) is Week 3 and not built; `fallback_used` is therefore always
False here.

`run` reads the stored facts of the current run through `ctx.case`, builds one `CamVersion`, and
writes it with `ctx.out.write_cam_version`. A rerun on unchanged facts writes nothing (the latest
version is identical); changed facts write `version_no = max existing + 1`. It never reads
`ctx.llm`, never raises, and reports only the exception class on failure.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Final

from saakshya.agents.cam_writer.claims import ClaimInputs
from saakshya.agents.cam_writer.writer import build_cam
from saakshya.contracts.agent_io import AgentContext, AgentError, AgentInput, AgentOutput
from saakshya.contracts.enums import AgentName, AgentStatus

IS_STUB: Final = False
AGENT: Final = AgentName.CAM_WRITER
ERROR_INTERNAL: Final = "CAM_INTERNAL"


def _output(
    inp: AgentInput, ms: int, status: AgentStatus, errors: tuple[AgentError, ...] = ()
) -> AgentOutput:
    return AgentOutput(
        case_id=inp.case_id,
        run_id=inp.run_id,
        agent=AGENT,
        status=status,
        errors=errors,
        duration_ms=max(0, ms),
    )


def run(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
    """`AgentFn` for this agent (contracts.ports.AgentFn)."""
    started = ctx.clock.now()

    def elapsed_ms() -> int:
        return (ctx.clock.now() - started) // timedelta(milliseconds=1)

    try:
        case = ctx.case
        claim_inputs = ClaimInputs(
            case_id=inp.case_id,
            run_no=inp.run_no,
            metrics=case.metrics(),
            findings=case.findings(),
            policy_results=case.policy_results(),
            objections=case.objections(),
            risk=case.get_risk_assessment(inp.case_id, inp.run_no),
            applications=case.loan_applications(),
            proposals=case.proposals(),
            resolves=lambda ev_id: ctx.resolver.exists(ev_id, inp.case_id),
        )
        result = build_cam(claim_inputs, case.cam_versions())
        if result.write:
            ctx.out.write_cam_version(result.version)
    except Exception as exc:  # the agent must never raise
        error = AgentError(code=ERROR_INTERNAL, message=type(exc).__name__, retryable=True)
        return _output(inp, elapsed_ms(), AgentStatus.FAILED, (error,))
    return _output(inp, elapsed_ms(), AgentStatus.OK)
