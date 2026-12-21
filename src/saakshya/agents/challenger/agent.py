"""Agent 7: Challenger (STUB).

Owner: Saket
Allowed imports: contracts, kernel, ports
Status: STUB for the registry (`run`, `IS_STUB`). REAL and tested: `make_run(...)` runs the 11-row
deterministic checklist (`checklist.py`, W2-SK-03) and writes its objections through `ctx.out`.
The optional LLM critique (layer 2) is in `critique.py`. NOT YET: the post-CAM checklist and loop control.

`make_run(bundle)` takes the pinned policy bundle (for `CHK_STALE_BUREAU` and `CHK_NEAR_LIMIT`).
Per-run agent statuses (for `CHK_AGENT_FAILED` and `CHK_FALLBACK_USED`) come from
`inp.inputs_ref["agent_statuses"]`, a string like "FRAUD=OK,CASH_FLOW=FAILED", because `make_run` is
built once at worker start and cannot know them (Nikhil, 6 Dec; `parse_agent_statuses` is the one
place that parses it, so a store record can replace it later). A missing key keeps the
`AGENT_STATUS_SOURCE` marker in `missing`; an unreadable entry is ignored and counted in
`AGENT_STATUS_IGNORED:<n>`.

Retiring: after the new set is computed, every OPEN, RULE-origin, PRE_CAM checklist objection that
the Challenger wrote earlier and that is not in the new set is rewritten as SUPERSEDED. A CLEARED
objection is never touched. The store accepts exactly that change (PR #80) and only while the run
is RUNNING; a write it refuses makes the whole call return FAILED, never a silent skip.

`make_run` reads `ctx.llm` only for layer 2 and only when it is set. The default `run` never raises, never reads `ctx.llm`, fabricates no finding, metric, objection or message,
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
from saakshya.agents.challenger.critique import STATUS_OK, STATUS_UNAVAILABLE, run_critique
from saakshya.contracts.agent_io import AgentContext, AgentError, AgentInput, AgentOutput
from saakshya.contracts.enums import AgentName, AgentStatus, ObjectionStatus
from saakshya.contracts.findings import Finding
from saakshya.contracts.metrics import Metric
from saakshya.contracts.objections import Objection
from saakshya.contracts.policy import PolicyResult
from saakshya.contracts.ports import AgentFn
from saakshya.kernel.policy import PolicyBundle

IS_STUB: Final = True
AGENT: Final = AgentName.CHALLENGER
MISSING_STUB: Final = "AGENT_STUB"
MISSING_STATUS_SOURCE: Final = "AGENT_STATUS_SOURCE"
MISSING_STATUS_IGNORED: Final = "AGENT_STATUS_IGNORED"
MISSING_CRITIQUE: Final = "LLM_CRITIQUE_UNAVAILABLE"
ERROR_INTERNAL: Final = "CHALLENGER_INTERNAL"
STATUS_KEY: Final = "agent_statuses"
RETIRED_REASON: Final = " [Closed: a later model review did not raise this point again.]"
_SUMMARY_MAX: Final = 500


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


def stale_model_objections(
    existing: Sequence[Objection], current: Sequence[Objection]
) -> tuple[Objection, ...]:
    """Hardening item 19. Earlier-round MODEL objections that are still OPEN but that the latest
    model round did not raise, as SUPERSEDED copies whose summary says why. Only an OPEN, LLM-origin,
    PRE_CAM objection raised by the Challenger is retired, whatever its code (a row from before the
    one-code allowlist must not linger either). A CLEARED one, a rule objection, a post-CAM one and
    another agent's are never returned. The store accepts exactly this change (OPEN to SUPERSEDED)."""
    keep = {o.objection_id for o in current}
    out = []
    for o in existing:
        if (
            o.status is ObjectionStatus.OPEN
            and o.origin == "LLM"
            and o.phase == "PRE_CAM"
            and o.raised_by is AGENT
            and o.objection_id not in keep
        ):
            room = _SUMMARY_MAX - len(RETIRED_REASON)
            summary = (
                o.summary if RETIRED_REASON in o.summary else o.summary[:room] + RETIRED_REASON
            )
            out.append(
                o.model_copy(update={"status": ObjectionStatus.SUPERSEDED, "summary": summary})
            )
    return tuple(out)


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


def _model_objections(
    ctx: AgentContext,
    inp: AgentInput,
    findings: Sequence[Finding],
    metrics: Sequence[Metric],
    policy_results: Sequence[PolicyResult],
    checklist: tuple[Objection, ...],
) -> tuple[tuple[Objection, ...], bool]:
    """Layer 2. Returns the written model objections and whether the model was unusable. A write
    the store refuses is reported as unusable and never fails the checklist."""
    assert ctx.llm is not None
    written: list[Objection] = []
    try:  # everything model-related, claims building included, is outside the checklist's fate
        existing = ctx.case.objections()
        stored = {o.objection_id: o for o in existing}
        outcome = run_critique(
            ctx.llm,
            case_id=inp.case_id,
            run_no=inp.run_no,
            findings=findings,
            metrics=metrics,
            policy_results=policy_results,
            checklist=checklist,
        )
        for objection in outcome.objections:
            old = stored.get(objection.objection_id)
            if old is not None and old.status is not ObjectionStatus.OPEN:
                continue  # answered or already retired: the store would refuse a re-open
            ctx.out.write_objection(objection)
            written.append(objection)
        if outcome.status == STATUS_OK:  # only a round that really consulted the model retires
            for retired in stale_model_objections(existing, outcome.objections):
                ctx.out.write_objection(retired)
    except Exception:
        return tuple(written), True
    return tuple(written), outcome.status == STATUS_UNAVAILABLE


def make_run(
    bundle: PolicyBundle,
    *,
    near_limit_pct: int = DEFAULT_NEAR_LIMIT_PCT,
    critique: bool = False,
) -> AgentFn:
    """Build the checklist `AgentFn`. Never raises. A second call on the same inputs writes the
    same objections again, which the store accepts as a no-op.

    Layer 2 (`critique.py`) is OFF by default: it runs only when the caller passes `critique=True` and `ctx.llm` is not None. Setting `ctx.llm` alone never turns it on. Its
    objections are advisory (origin LLM, never blocking). If it fails, the checklist is still
    written and `missing` carries `MISSING_CRITIQUE`."""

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
            policy_results = ctx.case.policy_results()
            findings = ctx.case.findings()
            metrics = ctx.case.metrics()
            objections = run_checklist(
                ChecklistInputs(
                    case_id=inp.case_id,
                    run_no=inp.run_no,
                    policy_results=policy_results,
                    findings=findings,
                    metrics=metrics,
                    proposals=ctx.case.proposals(),
                    agent_statuses=statuses,
                    bundle=bundle,
                    near_limit_pct=near_limit_pct,
                )
            )
            for objection in objections:
                ctx.out.write_objection(objection)
            for retired in stale_objections(ctx.case.objections(), objections):
                ctx.out.write_objection(retired)
            if critique and ctx.llm is not None:
                extra, unavailable = _model_objections(
                    ctx, inp, findings, metrics, policy_results, objections
                )
                objections = objections + extra
                if unavailable:
                    missing.append(MISSING_CRITIQUE)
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
