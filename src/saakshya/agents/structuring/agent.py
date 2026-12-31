"""Agent 6: Loan Structuring.

What really runs: `make_run(bundle, planner)` builds the agent. It sizes the loan and stores one proposal.
Who calls it: `orchestrator/graph.py` (`_resolve`), once per run, with the pinned policy bundle and the planner.
Why `IS_STUB = True` stays: the registry's default `run` is only a fallback that does no work; the graph never uses it.

Owner: Nikhil (Week 3, Row 4, step 7); the module began as Saket's stub.
Allowed imports: contracts, kernel, ports
Status: `make_run(bundle, planner)` is the IMPLEMENTED agent run. The graph passes it the real planner
(`structuring.planner.plan`); `run` is the STUB the registry hands out, so `IS_STUB` stays True.

The agent builds `PlanInputs` from the case (the loan application, the `CFADS_ANNUAL` and
`DEBT_SERVICE_ANNUAL` metrics, the risk grade) and from the policy bundle (pricing, structuring limits,
the POL-AMT-001 amount cap and the POL-DSCR-001 minimum), calls the planner only through the `Planner`
port, and writes one `LoanProposal` and a `DSCR_PROFORMA` metric. Every money number comes from the
planner (which gets its numbers from `ctx.formulas`) or from the pro-forma helper; this module does no
money maths. `sanctionable` is the answer of the same rule engine the Policy agent uses.

`run` of the real agent never raises and never reads `ctx.llm`. No structure gives the NONE_FEASIBLE
proposal and status INCONCLUSIVE with the planner's reason codes in `missing`. A missing loan
application, a planner that raises, a plan the mapping refuses or a failed write also give INCONCLUSIVE,
with one `AgentError` that carries no document text.

The stress answer (decision 99): when the graph passes the Challenger's question
(`inputs_ref["challenge_message_id"]`), the run also works out the cover of the stored proposal with 10% less
free cash and answers in one message. The proposal and the metric are written as without the question.

The stub `run`: never raises, never reads `ctx.llm`, fabricates no finding, metric, objection or message,
and reports status `inconclusive` with `missing` = AGENT_STUB so the orchestrator and the officer can see
it did no work.
"""

from __future__ import annotations

import hashlib
from decimal import ROUND_DOWN, Decimal, InvalidOperation
from typing import Final, get_args

from saakshya.agents.structuring.dscr_proforma import proforma_dscr
from saakshya.agents.structuring.plan_mapping import proposal_from_plan, reasons_as_missing
from saakshya.agents.structuring.planner_port import PlanInputs, Planner
from saakshya.agents.structuring.sanction import is_sanctionable
from saakshya.agents.talk import say
from saakshya.contracts.agent_io import AgentContext, AgentError, AgentInput, AgentOutput
from saakshya.contracts.enums import (
    AgentName,
    AgentStatus,
    FactBasis,
    MessageKind,
    MetricStatus,
    Severity,
)
from saakshya.contracts.formulas import FormulaResult
from saakshya.contracts.messages import AgentMessage
from saakshya.contracts.metrics import Metric, MetricInconclusiveReason
from saakshya.contracts.money import format_inr
from saakshya.contracts.period import Period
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


MISSING_LOAN_APPLICATION: Final = "MISSING_SOURCE:LOAN_APPLICATION"
ERROR_STRUCTURING: Final = "STRUCTURING_FAILED"
_ERROR_MESSAGE: Final = "the structuring run could not be completed"
_FORMULA_ID: Final = "DSCR_PROFORMA"
QUESTION_KEY: Final = "challenge_message_id"
"""``inputs_ref`` key of the Challenger's question (``orchestrator.loop``; a test keeps the two equal)."""
STRESS_ANSWER_CODE: Final = "STRESS_COVER_ANSWER"
STRESS_KEEP_PCT: Final = 90
"""The free cash that is left in the stress question: 10% less."""
_REASONS: Final = frozenset(get_args(MetricInconclusiveReason))


class _Inconclusive(Exception):
    """Internal control flow: the run has no usable input; `args[0]` is the `missing` entry."""


def _failed(inp: AgentInput, *, missing: tuple[str, ...] = (), error: bool = False) -> AgentOutput:
    errors = (AgentError(code=ERROR_STRUCTURING, message=_ERROR_MESSAGE, retryable=False),)
    return AgentOutput(
        case_id=inp.case_id,
        run_id=inp.run_id,
        agent=AGENT,
        status=AgentStatus.INCONCLUSIVE,
        missing=missing,
        errors=errors if error else (),
        duration_ms=0,
    )


def _paise_metric(metrics: tuple[Metric, ...], code: str) -> Metric | None:
    """The one usable whole-paise metric with this code, else None (none, ambiguous, inconclusive)."""
    found = [m for m in metrics if m.code == code]
    if len(found) != 1:
        return None
    metric = found[0]
    if metric.status is MetricStatus.INCONCLUSIVE or isinstance(metric.value, bool):
        return None
    return metric if isinstance(metric.value, int) else None


def _threshold(bundle: PolicyBundle, rule_id: str) -> object:
    """The threshold of one rule of the bundle: the limits are read here, never copied."""
    for rule in bundle.rules:
        if rule.rule_id == rule_id:
            return rule.threshold
    raise ValueError(rule_id)


def _plan_inputs(ctx: AgentContext, inp: AgentInput, bundle: PolicyBundle) -> PlanInputs:
    applications = ctx.case.loan_applications()
    if len(applications) != 1:
        raise _Inconclusive(MISSING_LOAN_APPLICATION)
    application = applications[0]
    metrics = ctx.case.metrics()
    cfads = _paise_metric(metrics, "CFADS_ANNUAL")
    debt = _paise_metric(metrics, "DEBT_SERVICE_ANNUAL")
    assessment = ctx.case.get_risk_assessment(inp.case_id, inp.run_no)
    cap = _threshold(bundle, "POL-AMT-001")
    if isinstance(cap, bool) or not isinstance(cap, int):
        raise ValueError("POL-AMT-001")
    limits = bundle.structuring
    return PlanInputs(
        requested_amount_paise=application.requested_amount_paise,
        requested_tenure_months=application.tenure_months,
        cfads_annual_paise=cfads.value if cfads is not None else None,  # type: ignore[arg-type]
        existing_debt_service_annual_paise=debt.value if debt is not None else None,  # type: ignore[arg-type]
        grade=assessment.grade if assessment is not None else None,
        pricing_bps=dict(bundle.pricing),
        min_ticket_paise=limits.min_ticket_paise,
        rounding_unit_paise=limits.rounding_unit_paise,
        max_scenarios=limits.max_scenarios,
        tenure_options_months=tuple(limits.tenure_options_months),
        policy_max_amount_paise=cap,
        min_dscr=Decimal(str(_threshold(bundle, "POL-DSCR-001"))),
    )


def _proforma_metric(
    inp: AgentInput, result: FormulaResult | None, sources: tuple[Metric, ...], reason: str
) -> Metric | None:
    """The `DSCR_PROFORMA` metric of the chosen scenario, from the helper's answer. None only when
    there is no FY period to put it on (no CFADS or debt-service metric at all)."""
    if not sources:
        return None
    period: Period = sources[0].period
    evidence = tuple(dict.fromkeys(e for m in sources for e in m.input_ev_ids))
    value: Decimal | None = None
    if result is not None and result.status == "OK" and result.value_text:
        try:
            value = Decimal(result.value_text)
        except InvalidOperation:
            value = None
        if value is not None and (not value.is_finite() or value.as_tuple().exponent < -4):  # type: ignore[operator]
            value = None
    common = {
        "metric_id": f"MET-STR-{inp.case_id}-{inp.run_no}-{_FORMULA_ID}"[:64],
        "code": _FORMULA_ID,
        "unit": "RATIO",
        "formula_id": _FORMULA_ID,
        "formula_version": result.formula_version if result is not None else 1,
        "input_ev_ids": evidence,
        "period": period,
        "basis": FactBasis.CALCULATED,
        "agent": AGENT,
        "run_no": inp.run_no,
    }
    if value is not None:
        return Metric(**common, value=value, status=MetricStatus.OK)  # type: ignore[arg-type]
    shown = reason.split(":", 1)[0]
    return Metric(
        **common,  # type: ignore[arg-type]
        value=None,
        status=MetricStatus.INCONCLUSIVE,
        inconclusive_reason=shown if shown in _REASONS else "MISSING_INPUT",  # type: ignore[arg-type]
    )


def _structure(
    ctx: AgentContext, inp: AgentInput, bundle: PolicyBundle, planner: Planner
) -> AgentOutput:
    inputs = _plan_inputs(ctx, inp, bundle)
    plan = planner(inputs, ctx.formulas)
    chosen = plan.chosen
    sanctionable = False
    if chosen is not None:
        metrics = ctx.case.metrics()
        sources = tuple(
            m
            for m in (
                _paise_metric(metrics, "CFADS_ANNUAL"),
                _paise_metric(metrics, "DEBT_SERVICE_ANNUAL"),
            )
            if m
        )
        proforma: FormulaResult | None = None
        reason = "MISSING_INPUT"
        if (
            inputs.cfads_annual_paise is not None
            and inputs.existing_debt_service_annual_paise is not None
        ):
            proforma = proforma_dscr(
                ctx.formulas,
                cfads_annual_paise=inputs.cfads_annual_paise,
                existing_debt_service_annual_paise=inputs.existing_debt_service_annual_paise,
                amount_paise=chosen.amount_paise,
                rate_bps=chosen.rate_bps,
                tenure_months=chosen.tenure_months,
            )
            reason = proforma.reason or reason
        sanctionable = is_sanctionable(
            bundle,
            amount_paise=chosen.amount_paise,
            tenure_months=chosen.tenure_months,
            dscr_proforma=proforma,
        )
        metric = _proforma_metric(inp, proforma, sources, reason)
        if metric is not None:
            ctx.out.write_metric(metric)
    proposal = proposal_from_plan(
        case_id=inp.case_id, run_no=inp.run_no, plan=plan, inputs=inputs, sanctionable=sanctionable
    )
    ctx.out.write_proposal(proposal)
    return AgentOutput(
        case_id=inp.case_id,
        run_id=inp.run_id,
        agent=AGENT,
        status=AgentStatus.OK if chosen is not None else AgentStatus.INCONCLUSIVE,
        missing=() if chosen is not None else reasons_as_missing(plan),
        duration_ms=0,
    )


def _stressed_cover(ctx: AgentContext, inp: AgentInput) -> tuple[int, int, Decimal] | None:
    """(free cash, 10% less of it, the cover with that) for the stored proposal, or None when a figure is missing."""
    metrics = ctx.case.metrics()
    cfads = _paise_metric(metrics, "CFADS_ANNUAL")
    debt = _paise_metric(metrics, "DEBT_SERVICE_ANNUAL")
    proposal = next((p for p in ctx.case.proposals() if p.run_no == inp.run_no), None)
    if cfads is None or debt is None or proposal is None:
        return None
    cash, old_debt = cfads.value, debt.value
    if not isinstance(cash, int) or not isinstance(old_debt, int) or cash <= 0:
        return None
    less = cash * STRESS_KEEP_PCT // 100
    result = proforma_dscr(
        ctx.formulas,
        cfads_annual_paise=less,
        existing_debt_service_annual_paise=old_debt,
        amount_paise=proposal.amount_paise,
        rate_bps=proposal.rate_bps,
        tenure_months=proposal.tenure_months,
    )
    if result.status != "OK" or not result.value_text:
        return None
    return cash, less, Decimal(result.value_text)


def stress_answer(
    ctx: AgentContext, inp: AgentInput, bundle: PolicyBundle, question_id: str
) -> AgentMessage:
    """The answer to the Challenger's stress question. It cites the evidence of the cover itself. A figure that
    can't be worked out is said, never guessed. The id is fixed, so a replay adds nothing."""
    stressed = _stressed_cover(ctx, inp)
    if stressed is None:
        text = "The cover with 10% less free cash could not be worked out: a figure it needs is missing."
    else:
        cash, less, cover = stressed
        limit = Decimal(str(_threshold(bundle, "POL-DSCR-001")))
        shown = cover.quantize(Decimal("0.01"), rounding=ROUND_DOWN)
        verdict = "it still holds" if cover >= limit else "it would no longer hold"
        text = (
            f"With 10% less free cash in a year ({format_inr(less)}, not {format_inr(cash)}), the cover "
            f"after this loan is {shown}. The limit is {limit}, so {verdict}."
        )
    evidence = next((m.input_ev_ids for m in ctx.case.metrics() if m.code == _FORMULA_ID), ())
    digest = hashlib.sha256(f"{inp.run_id}|{STRESS_ANSWER_CODE}|{question_id}".encode()).hexdigest()
    return AgentMessage(
        msg_id=f"MSG-{digest[:40]}",
        run_id=inp.run_id,
        frm=AGENT,
        to=AgentName.CHALLENGER,
        kind=MessageKind.ANSWER,
        severity=Severity.INFO,
        code=STRESS_ANSWER_CODE,
        text=text,
        ev_ids=evidence,
    )


def make_stub_run(bundle: PolicyBundle) -> AgentFn:
    """What the graph calls when a policy bundle is wired, until step 8 swaps in `make_run`: the stub,
    which ignores the bundle."""
    del bundle

    def _run(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
        return run(ctx, inp)

    return _run


def make_run(bundle: PolicyBundle, planner: Planner) -> AgentFn:
    """The agent run for this bundle and planner. The planner is required and is reached only through
    the `Planner` port. Never raises."""

    def _size(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
        try:
            return _structure(ctx, inp, bundle, planner)
        except _Inconclusive as missing:
            return _failed(inp, missing=(str(missing),))
        except (
            Exception
        ):  # an agent never raises; the message is dropped (it may hold document text)
            return _failed(inp, error=True)

    def _run(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
        output = _size(ctx, inp)
        question_id = inp.inputs_ref.get(QUESTION_KEY)
        if not question_id:
            return output
        messages, errors = say(ctx, lambda: stress_answer(ctx, inp, bundle, question_id))
        return output.model_copy(update={"messages": messages, "errors": (*output.errors, *errors)})

    return _run
