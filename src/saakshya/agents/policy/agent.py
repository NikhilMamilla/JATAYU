"""Agent 5: Policy & Compliance. Real engine, stub everything else.

Owner: Saket
Allowed imports: contracts, kernel, ports
Status: STUB (Week 1). REAL: `make_run(bundle)` evaluates the PRE_STRUCTURING rules of a pinned,
validated policy bundle against facts built from the store (`case_facts`), and writes one contract
`PolicyResult` per rule. NOT YET: the second pass over PROPOSAL-stage rules (needs the proposal and
the `CaseReader.proposals()` addition, CCR-002), policy findings (the codes are not in the contract
registry yet), the exceptions list, and wiring of the bundle by the orchestrator.

`run` is what the registry finds. The agent has no way to receive the policy bundle through
`AgentContext` today, so the default `run` reports INCONCLUSIVE with `POLICY_BUNDLE_NOT_WIRED`
instead of guessing or reading a file (agents do no file I/O). The orchestrator is expected to build
the real function once at worker start: `make_run(load_policy_from_text(text))`.

Never raises. Never uses `ctx.llm`. Error messages carry the exception class only, never values.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Final

from saakshya.agents.policy.case_facts import build_pre_structuring_facts
from saakshya.contracts.agent_io import AgentContext, AgentError, AgentInput, AgentOutput
from saakshya.contracts.enums import AgentName, AgentStatus
from saakshya.contracts.ports import AgentFn
from saakshya.kernel.policy import PolicyBundle, evaluate
from saakshya.kernel.policy.contract_adapter import to_contract_results
from saakshya.kernel.policy.schema import PolicyStage

IS_STUB: Final = True
AGENT: Final = AgentName.POLICY
MISSING_BUNDLE: Final = "POLICY_BUNDLE_NOT_WIRED"
MISSING_PROPOSAL_STAGE: Final = "PROPOSAL_STAGE_RULES"
ERROR_INTERNAL: Final = "POLICY_INTERNAL"
ERROR_HASH_MISMATCH: Final = "POLICY_HASH_MISMATCH"


def _output(
    inp: AgentInput,
    started_ms: int,
    status: AgentStatus,
    *,
    missing: tuple[str, ...] = (),
    errors: tuple[AgentError, ...] = (),
) -> AgentOutput:
    return AgentOutput(
        case_id=inp.case_id,
        run_id=inp.run_id,
        agent=AGENT,
        status=status,
        missing=missing,
        errors=errors,
        duration_ms=max(0, started_ms),
    )


def run(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
    """Default `AgentFn`: the bundle is not wired, so nothing is evaluated or written."""
    del ctx
    return AgentOutput(
        case_id=inp.case_id,
        run_id=inp.run_id,
        agent=AGENT,
        status=AgentStatus.INCONCLUSIVE,
        missing=(MISSING_BUNDLE,),
        duration_ms=0,
    )


def make_run(bundle: PolicyBundle) -> AgentFn:
    """An `AgentFn` closed over one validated bundle. Refuses to run if the run is pinned to a
    different `policy_hash` (fail closed)."""

    def _run(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
        started = ctx.clock.now()

        def elapsed_ms() -> int:
            return (ctx.clock.now() - started) // timedelta(milliseconds=1)

        if inp.policy_hash != bundle.policy_hash:
            error = AgentError(code=ERROR_HASH_MISMATCH, message="policy hash", retryable=False)
            return _output(inp, elapsed_ms(), AgentStatus.FAILED, errors=(error,))
        try:
            facts, ev_ids = build_pre_structuring_facts(
                ctx.case, inp.case_id, inp.run_no, started.date()
            )
            results = evaluate(bundle, facts, ev_ids, PolicyStage.PRE_STRUCTURING)
            ctx.out.write_policy_results(to_contract_results(results))
        except Exception as exc:  # the agent must never raise
            error = AgentError(code=ERROR_INTERNAL, message=type(exc).__name__, retryable=True)
            return _output(inp, elapsed_ms(), AgentStatus.FAILED, errors=(error,))
        return _output(inp, elapsed_ms(), AgentStatus.OK, missing=(MISSING_PROPOSAL_STAGE,))

    return _run
