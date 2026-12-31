"""Agent 7: Challenger.

What really runs: `make_run(bundle)` builds the agent. It runs the deterministic checklist and writes each objection.
Who calls it: `orchestrator/graph.py` (`_resolve`), once per run, with the policy bundle pinned for that run.
Why `IS_STUB = True` stays: the registry's default `run` is only a fallback that does no work; the graph never uses it.

Owner: Saket
Allowed imports: contracts, kernel, ports
Status: the registry entry (`run`, `IS_STUB`) is a STUB. REAL and tested: `make_run(...)` runs the 11-row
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

The stress question (decision 99): in its first round only (`inp.inputs_ref["challenger_round"]` is
"1"), when the cover after the loan passed close to its limit, it asks Structuring for the cover with
less free cash. One message, `STRESS_COVER`; the graph goes back to Structuring once.

`make_run` reads `ctx.llm` only for layer 2 and only when it is set. The default `run` never raises, never reads `ctx.llm`, fabricates no finding, metric, objection or message,
and reports status `inconclusive` with `missing` = AGENT_STUB so the orchestrator and the officer
can see it did no work. `run` was held back on 3 Dec because `tests/orchestrator/test_registry.py`
asserted that the Challenger had no `run`; that test no longer depends on any real agent (PR #46).
The objection and message builders already exist in `contract_adapter.py`.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import ROUND_DOWN, Decimal
from typing import Final

from saakshya.agents.challenger.checklist import (
    CHECKLIST_CODES,
    DEFAULT_NEAR_LIMIT_PCT,
    ChecklistInputs,
    near_limit_results,
    run_checklist,
)
from saakshya.agents.challenger.contract_adapter import build_message
from saakshya.agents.challenger.critique import (
    ADVISORY_CODE,
    STATUS_OK,
    STATUS_UNAVAILABLE,
    run_critique,
)
from saakshya.agents.talk import say
from saakshya.contracts.agent_io import AgentContext, AgentError, AgentInput, AgentOutput
from saakshya.contracts.enums import AgentName, AgentStatus, MessageKind, ObjectionStatus, Severity
from saakshya.contracts.findings import Finding
from saakshya.contracts.messages import AgentMessage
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
ROUND_KEY: Final = "challenger_round"
"""``inputs_ref`` key of the round (``orchestrator.loop``; a test keeps the two equal)."""
COVER_RULE: Final = "POL-DSCR-001"
STRESS_CODE: Final = "STRESS_COVER"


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
    """Earlier model objections that are still OPEN but that the model did not raise again, as
    SUPERSEDED copies (hardening item 19). Only the Challenger's own OPEN, LLM-origin, PRE_CAM
    `LLM_ADVISORY` objections: never a CLEARED one, never a RULE objection (`stale_objections`
    owns those), never another code."""
    keep = {o.objection_id for o in current}
    return tuple(
        o.model_copy(update={"status": ObjectionStatus.SUPERSEDED})
        for o in existing
        if o.status is ObjectionStatus.OPEN
        and o.origin == "LLM"
        and o.phase == "PRE_CAM"
        and o.raised_by is AGENT
        and o.code == ADVISORY_CODE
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


def stress_question(
    inp: AgentInput, bundle: PolicyBundle, results: Sequence[PolicyResult], pct: int
) -> AgentMessage | None:
    """The one question to Structuring, or None: not the first round, or the cover is not near its limit."""
    if inp.inputs_ref.get(ROUND_KEY) != "1":
        return None
    for rule, cover, limit in near_limit_results(bundle, results, pct):
        if rule.rule_id == COVER_RULE:
            shown = cover.quantize(Decimal("0.01"), rounding=ROUND_DOWN)
            return build_message(
                run_id=inp.run_id,
                to=AgentName.STRUCTURING,
                kind=MessageKind.OBJECTION,
                severity=Severity.MEDIUM,
                code=STRESS_CODE,
                text=f"The cover after this loan is {shown}, close to the limit of {limit}. "
                "What is it if the business has 10% less free cash in a year?",
                ev_ids=rule.input_ev_ids,
            )
    return None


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
        outcome = run_critique(
            ctx.llm,
            case_id=inp.case_id,
            run_no=inp.run_no,
            findings=findings,
            metrics=metrics,
            policy_results=policy_results,
            checklist=checklist,
        )
        stored = {o.objection_id: o for o in ctx.case.objections()}
        for objection in outcome.objections:
            earlier = stored.get(objection.objection_id)
            if earlier is not None and earlier.status is not ObjectionStatus.OPEN:
                continue  # answered or retired before: the store never re-opens it, so skip it
            ctx.out.write_objection(objection)
            written.append(objection)
        # retire only after the model answered; a failed or empty round retires nothing
        if outcome.status == STATUS_OK:
            for retired in stale_model_objections(tuple(stored.values()), outcome.objections):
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
                    applicant_rows={
                        row.ev_id
                        for statement in ctx.case.bank_statements()
                        if statement.holder_role == "APPLICANT"
                        for row in statement.transactions
                    },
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
            messages, errors = say(
                ctx, lambda: stress_question(inp, bundle, policy_results, near_limit_pct)
            )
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
            messages=messages,
            missing=tuple(missing),
            errors=errors,
            duration_ms=max(0, elapsed_ms()),
        )

    return _run
