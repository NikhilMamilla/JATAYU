"""Agent 7: Challenger (STUB).

Owner: Saket
Allowed imports: contracts, kernel, ports
Status: STUB for the registry (`run`, `IS_STUB`). REAL and tested: `make_run(...)` runs the 11-row
deterministic checklist (`checklist.py`, W2-SK-03) and writes its objections through `ctx.out`.
NOT YET: the optional LLM critique, the post-CAM checklist and loop control.

`make_run(bundle)` takes the pinned policy bundle (for `CHK_STALE_BUREAU` and `CHK_NEAR_LIMIT`).
Per-run agent statuses (for `CHK_AGENT_FAILED` and `CHK_FALLBACK_USED`) come from
`inp.inputs_ref["agent_statuses"]`, a string like "FRAUD=OK,CASH_FLOW=FAILED", because `make_run` is
built once at worker start and cannot know them (Nikhil, 6 Dec; `parse_agent_statuses` is the one
place that parses it, so a store record can replace it later). A missing key keeps the
`AGENT_STATUS_SOURCE` marker in `missing`; an unreadable entry is ignored and counted in
`AGENT_STATUS_IGNORED:<n>`.

Retiring: after the new set is computed, every OPEN, RULE-origin, PRE_CAM checklist objection that
the Challenger wrote earlier and that is not in the new set is rewritten as SUPERSEDED. A CLEARED
objection is never touched. KNOWN GAP: the store's `write_objection` treats `status` as a material
field and raises `ConflictingWriteError` for that rewrite (it has no supersede path today). The agent
reports each refusal in `missing` as `OBJECTION_RETIRE_REFUSED:<n>` and keeps going; it does not
hide it. It works once the store accepts OPEN to SUPERSEDED (request to Nikhil).

The default `run` never raises, never reads `ctx.llm`, fabricates no finding, metric, objection or message,
and reports status `inconclusive` with `missing` = AGENT_STUB so the orchestrator and the officer
can see it did no work. `run` was held back on 3 Dec because `tests/orchestrator/test_registry.py`
asserted that the Challenger had no `run`; that test no longer depends on any real agent (PR #46).
The objection and message builders already exist in `contract_adapter.py`.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Final

from saakshya.agents.challenger.checklist import (
    CHECKLIST_CODES,
    DEFAULT_NEAR_LIMIT_PCT,
    ChecklistInputs,
    run_checklist,
)
from saakshya.contracts.agent_io import AgentContext, AgentError, AgentInput, AgentOutput
from saakshya.contracts.enums import AgentName, AgentStatus, ObjectionStatus
from saakshya.contracts.objections import Objection
from saakshya.contracts.ports import AgentFn
from saakshya.kernel.policy import PolicyBundle

IS_STUB: Final = True
AGENT: Final = AgentName.CHALLENGER
MISSING_STUB: Final = "AGENT_STUB"
MISSING_STATUS_SOURCE: Final = "AGENT_STATUS_SOURCE"
MISSING_STATUS_IGNORED: Final = "AGENT_STATUS_IGNORED"
MISSING_RETIRE_REFUSED: Final = "OBJECTION_RETIRE_REFUSED"
ERROR_INTERNAL: Final = "CHALLENGER_INTERNAL"
STATUS_KEY: Final = "agent_statuses"


def parse_agent_statuses(text: str) -> tuple[dict[AgentName, AgentStatus], int]:
    """Parse "FRAUD=OK,CASH_FLOW=FAILED" into statuses. Returns the statuses and how many entries
    were ignored (unknown agent or status, or not of the form NAME=STATUS). Agent names are the
    enum names (`CASH_FLOW`) or values (`cash_flow`); statuses are the values, any case."""
    agents = {**{a.name: a for a in AgentName}, **{a.value.upper(): a for a in AgentName}}
    statuses = {s.value.upper(): s for s in AgentStatus}
    parsed: dict[AgentName, AgentStatus] = {}
    ignored = 0
    for entry in (e for e in text.split(",") if e.strip()):
        name, sep, status = (part.strip().upper() for part in entry.partition("="))
        if not sep or name not in agents or status not in statuses:
            ignored += 1
            continue
        parsed[agents[name]] = statuses[status]
    return parsed, ignored


def stale_objections(
    existing: Sequence[Objection], current: Sequence[Objection]
) -> tuple[Objection, ...]:
    """Earlier Challenger checklist objections that are still OPEN but no longer raised, as
    SUPERSEDED copies. Never returns a CLEARED, LLM-origin, post-CAM or non-checklist objection."""
    keep = {o.objection_id for o in current}
    return tuple(
        o.model_copy(update={"status": ObjectionStatus.SUPERSEDED})
        for o in existing
        if o.status is ObjectionStatus.OPEN
        and o.origin == "RULE"
        and o.phase == "PRE_CAM"
        and o.raised_by is AGENT
        and o.code in CHECKLIST_CODES
        and o.objection_id not in keep
    )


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
    near_limit_pct: int = DEFAULT_NEAR_LIMIT_PCT,
) -> AgentFn:
    """Build the checklist `AgentFn`. Never raises, never reads `ctx.llm`. A second call on the
    same inputs writes the same objections again, which the store accepts as a no-op."""

    def _run(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
        started = ctx.clock.now()

        def elapsed_ms() -> int:
            return int((ctx.clock.now() - started).total_seconds() * 1000)

        missing: list[str] = []
        try:
            raw = inp.inputs_ref.get(STATUS_KEY)
            statuses: dict[AgentName, AgentStatus] = {}
            if raw is None:
                missing.append(MISSING_STATUS_SOURCE)
            else:
                statuses, ignored = parse_agent_statuses(raw)
                if ignored:
                    missing.append(f"{MISSING_STATUS_IGNORED}:{ignored}")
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
            refused = 0
            for retired in stale_objections(ctx.case.objections(), objections):
                try:
                    ctx.out.write_objection(retired)
                except Exception as exc:
                    # agents may not import the store, so its error is recognised by name
                    if type(exc).__name__ != "ConflictingWriteError":
                        raise
                    refused += 1
            if refused:
                missing.append(f"{MISSING_RETIRE_REFUSED}:{refused}")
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
            missing=tuple(missing),
            duration_ms=max(0, elapsed_ms()),
        )

    return _run
