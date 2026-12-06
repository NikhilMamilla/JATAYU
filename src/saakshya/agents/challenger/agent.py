"""Agent 7: Challenger (STUB).

Owner: Saket
Allowed imports: contracts, kernel, ports
Status: STUB for the registry (`run`, `IS_STUB`). REAL and tested: `make_run(...)` runs the 11-row
deterministic checklist (`checklist.py`, W2-SK-03) and writes its objections through `ctx.out`.
NOT YET: the optional LLM critique, the post-CAM checklist and loop control.

`make_run` needs two things the context does not carry today, so the caller gives them: the pinned
policy bundle (for `CHK_STALE_BUREAU` and `CHK_NEAR_LIMIT`) and a function returning each agent's
status in this run (for `CHK_AGENT_FAILED` and `CHK_FALLBACK_USED`). Without a status source those
two rows cannot fire, and the output says so in `missing` instead of staying silent.
Writing a changed objection raises in the store by design; an objection that no longer applies in a
later round is NOT retired here (open question to Nikhil).

The default `run` never raises, never reads `ctx.llm`, fabricates no finding, metric, objection or message,
and reports status `inconclusive` with `missing` = AGENT_STUB so the orchestrator and the officer
can see it did no work. `run` was held back on 3 Dec because `tests/orchestrator/test_registry.py`
asserted that the Challenger had no `run`; that test no longer depends on any real agent (PR #46).
The objection and message builders already exist in `contract_adapter.py`.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Final

from saakshya.agents.challenger.checklist import (
    DEFAULT_NEAR_LIMIT_PCT,
    ChecklistInputs,
    run_checklist,
)
from saakshya.contracts.agent_io import AgentContext, AgentError, AgentInput, AgentOutput
from saakshya.contracts.enums import AgentName, AgentStatus
from saakshya.contracts.ports import AgentFn
from saakshya.kernel.policy import PolicyBundle

IS_STUB: Final = True
AGENT: Final = AgentName.CHALLENGER
MISSING_STUB: Final = "AGENT_STUB"
MISSING_STATUS_SOURCE: Final = "AGENT_STATUS_SOURCE"
ERROR_INTERNAL: Final = "CHALLENGER_INTERNAL"

StatusSource = Callable[[], Mapping[AgentName, AgentStatus]]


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


def make_run(
    bundle: PolicyBundle,
    *,
    status_source: StatusSource | None = None,
    near_limit_pct: int = DEFAULT_NEAR_LIMIT_PCT,
) -> AgentFn:
    """Build the checklist `AgentFn`. Never raises, never reads `ctx.llm`. A second call on the
    same inputs writes the same objections again, which the store accepts as a no-op."""

    def _run(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
        started = ctx.clock.now()

        def elapsed_ms() -> int:
            return int((ctx.clock.now() - started).total_seconds() * 1000)

        try:
            statuses = dict(status_source()) if status_source is not None else {}
            objections = run_checklist(
                ChecklistInputs(
                    case_id=inp.case_id,
                    run_no=inp.run_no,
                    policy_results=ctx.case.policy_results(),
                    findings=ctx.case.findings(),
                    metrics=ctx.case.metrics(),
                    proposals=ctx.case.proposals(),
                    agent_statuses=statuses,
                    bundle=bundle,
                    near_limit_pct=near_limit_pct,
                )
            )
            for objection in objections:
                ctx.out.write_objection(objection)
        except Exception as exc:  # the agent must never raise
            error = AgentError(code=ERROR_INTERNAL, message=type(exc).__name__, retryable=True)
            return AgentOutput(
                case_id=inp.case_id,
                run_id=inp.run_id,
                agent=AGENT,
                status=AgentStatus.FAILED,
                errors=(error,),
                duration_ms=max(0, elapsed_ms()),
            )
        return AgentOutput(
            case_id=inp.case_id,
            run_id=inp.run_id,
            agent=AGENT,
            status=AgentStatus.OK,
            objections=objections,
            missing=() if status_source is not None else (MISSING_STATUS_SOURCE,),
            duration_ms=max(0, elapsed_ms()),
        )

    return _run
