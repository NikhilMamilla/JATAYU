"""CAM claim builders: stored facts in, `Claim` list out. Pure code, no model, no I/O.

Owner: Saket. Allowed imports: standard library, contracts. Status: IMPLEMENTED (W2-SK-05 part 1).

One builder per claim code of `docs/architecture/cam/cam_design.md` section 3. A claim is built only
when the fact exists and every evidence id it cites resolves; otherwise the fact becomes a
`CLAIM_MISSING_EVIDENCE` claim (basis MISSING, no evidence) so the CAM says what it could not
state. Every figure is a placeholder value formatted here, in code (`format_inr`, ratio, percent);
the template text added later has no numerals. Nothing is computed: a value is read from a stored
metric or result, converted for display only (BPS to a percent, paise to rupees).

Metric reading rule (Sathwik's handover, R-SK-02): select by code and period kind; `ABB`,
`AVG_MONTHLY_TURNOVER`, `CASH_DEPOSIT_SHARE` (BPS int, 2500 = 25.00 %), `BOUNCE_COUNT` use the
RANGE metric, `DSCR` the FY metric, `BANK_TO_GST_RATIO` the RANGE metric of the Fraud agent. A
metric whose value is `None` (INCONCLUSIVE) is not stated.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from saakshya.agents.cam_writer.words import objection_words
from saakshya.contracts.cam import Claim, PlaceholderKind, PlaceholderSpec
from saakshya.contracts.enums import (
    AgentName,
    FactBasis,
    MetricStatus,
    ObjectionStatus,
)
from saakshya.contracts.findings import Finding
from saakshya.contracts.ids import CaseId, make_claim_id
from saakshya.contracts.metrics import Metric
from saakshya.contracts.money import format_inr
from saakshya.contracts.objections import Objection
from saakshya.contracts.parsed import LoanApplication
from saakshya.contracts.policy import PolicyResult
from saakshya.contracts.proposal import LoanProposal
from saakshya.contracts.risk import RiskAssessment, RiskGrade

SECTION_APPLICANT = "applicant"
SECTION_CASH_FLOW = "cash_flow"
SECTION_FRAUD = "fraud"
SECTION_CREDIT_RISK = "credit_risk"
SECTION_POLICY = "policy"
SECTION_PROPOSAL = "proposal"
SECTION_OBJECTIONS = "objections"
SECTION_MISSING = "missing"

_BPS_PER_PERCENT = 100
_REAL_FLAG_BASES = frozenset({FactBasis.RISK_INDICATOR, FactBasis.CONTRADICTION})
_CONFIDENCE = 100


@dataclass(frozen=True)
class ClaimInputs:
    """What the builders read; filled from the `CaseReader` of the current run."""

    case_id: CaseId
    run_no: int
    metrics: Sequence[Metric]
    findings: Sequence[Finding]
    policy_results: Sequence[PolicyResult]
    objections: Sequence[Objection]
    risk: RiskAssessment | None
    applications: Sequence[LoanApplication]
    proposals: Sequence[LoanProposal]
    resolves: Callable[[str], bool]
    """True when an evidence id exists in this case (the evidence resolver)."""


def _spec(kind: PlaceholderKind, text: str) -> PlaceholderSpec:
    return PlaceholderSpec(kind=kind, value_text=text)


def percent_text(bps: int) -> str:
    """2500 -> `25.00%`. Display only; exact integer arithmetic."""
    whole, frac = divmod(bps, _BPS_PER_PERCENT)
    return f"{whole}.{frac:02d}%"


def ratio_text(value: int | Decimal) -> str:
    """A ratio to two decimals, rounded half up, exact (no float)."""
    return str(Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _grounded(inp: ClaimInputs, ev_ids: Sequence[str]) -> tuple[str, ...] | None:
    """The sorted, de-duplicated ids if there is at least one and all resolve, else `None`."""
    unique = tuple(sorted(set(ev_ids)))
    if not unique or not all(inp.resolves(ev) for ev in unique):
        return None
    return unique


def _claim(
    inp: ClaimInputs,
    code: str,
    section: str,
    *,
    placeholders: dict[str, PlaceholderSpec],
    ev_ids: tuple[str, ...],
    basis: FactBasis,
    key: str = "",
) -> Claim:
    params: dict[str, str | int | bool] = {
        name: spec.value_text for name, spec in placeholders.items()
    }
    if key:
        params["key"] = key
    return Claim(
        claim_id=make_claim_id(inp.case_id, inp.run_no, code, params, ev_ids),
        claim_code=code,
        section=section,
        placeholders=placeholders,
        params=params,
        ev_ids=ev_ids,
        basis=basis,
        confidence=_CONFIDENCE if basis != FactBasis.MISSING else 0,
    )


def _missing(inp: ClaimInputs, what: str) -> Claim:
    return _claim(
        inp,
        "CLAIM_MISSING_EVIDENCE",
        SECTION_MISSING,
        placeholders={"WHAT": _spec("TEXT", what)},
        ev_ids=(),
        basis=FactBasis.MISSING,
        key=what,
    )


def missing_claim(inp: ClaimInputs, what: str) -> Claim:
    """A `CLAIM_MISSING_EVIDENCE` claim for something the CAM could not state."""
    return _missing(inp, what)


def _metric(
    metrics: Sequence[Metric], code: str, period_kind: str, agent: AgentName | None = None
) -> Metric | None:
    """The metric with this code and period kind that has a value (the first in stored order)."""
    for m in metrics:
        if (
            m.code == code
            and m.period.kind == period_kind
            and (agent is None or m.agent == agent)
            and m.value is not None
            and m.status != MetricStatus.INCONCLUSIVE
        ):
            return m
    return None


def _from_metric(
    inp: ClaimInputs,
    *,
    code: str,
    section: str,
    metric_code: str,
    period_kind: str,
    name: str,
    kind: PlaceholderKind,
    fmt: Callable[[int | Decimal], str],
    what: str,
    agent: AgentName | None = None,
) -> Claim:
    metric = _metric(inp.metrics, metric_code, period_kind, agent)
    if metric is None or metric.value is None:
        return _missing(inp, what)
    ev_ids = _grounded(inp, metric.input_ev_ids)
    if ev_ids is None:
        return _missing(inp, what)
    return _claim(
        inp,
        code,
        section,
        placeholders={name: _spec(kind, fmt(metric.value))},
        ev_ids=ev_ids,
        basis=FactBasis.CALCULATED,
    )


def _paise(value: int | Decimal) -> str:
    return format_inr(int(value))


def _percent_bp(value: int | Decimal) -> str:
    return percent_text(int(value))


def _count(value: int | Decimal) -> str:
    return str(int(value))


def _requested_amount(inp: ClaimInputs) -> Claim:
    for app in inp.applications:
        keys = ("requested_amount_paise", "tenure_months")
        ev_ids = _grounded(inp, [app.field_ev_ids[k] for k in keys if k in app.field_ev_ids])
        if ev_ids is None:
            continue
        return _claim(
            inp,
            "CLAIM_REQUESTED_AMOUNT",
            SECTION_APPLICANT,
            placeholders={
                "AMOUNT": _spec("PAISE", format_inr(app.requested_amount_paise)),
                "TENURE": _spec("COUNT", str(app.tenure_months)),
            },
            ev_ids=ev_ids,
            basis=FactBasis.OBSERVED,
        )
    return _missing(inp, "the requested amount")


def _no_fraud_signals(inp: ClaimInputs) -> Claim | None:
    """Only when the Fraud checks ran (its RANGE `BANK_TO_GST_RATIO` exists, in any status) and no
    open Fraud finding is a real flag (RISK_INDICATOR or CONTRADICTION). A MISSING-basis finding is
    a limit of the checks, not a flag; it is stated separately."""
    ran = next(
        (
            m
            for m in inp.metrics
            if m.code == "BANK_TO_GST_RATIO"
            and m.period.kind == "RANGE"
            and m.agent == AgentName.FRAUD
        ),
        None,
    )
    if ran is None:
        return None
    if any(f for f in inp.findings if _is_open_fraud_flag(f)):
        return None
    ev_ids = _grounded(inp, ran.input_ev_ids)
    if ev_ids is None:
        return None
    return _claim(
        inp,
        "CLAIM_NO_FRAUD_SIGNALS",
        SECTION_FRAUD,
        placeholders={},
        ev_ids=ev_ids,
        basis=FactBasis.OBSERVED,
    )


def _is_open_fraud_flag(f: Finding) -> bool:
    return (
        f.agent == AgentName.FRAUD
        and f.status == ObjectionStatus.OPEN
        and f.basis in _REAL_FLAG_BASES
    )


def _fraud_claims(inp: ClaimInputs) -> list[Claim]:
    claims: list[Claim] = []
    for f in sorted(inp.findings, key=lambda x: (x.code, x.finding_id)):
        if f.agent != AgentName.FRAUD or f.status != ObjectionStatus.OPEN:
            continue
        if f.basis == FactBasis.MISSING:
            claims.append(_missing(inp, f.code))
        elif f.basis in _REAL_FLAG_BASES:
            ev_ids = _grounded(inp, f.ev_ids)
            if ev_ids is None:
                claims.append(_missing(inp, f"evidence for {f.code}"))
                continue
            claims.append(
                _claim(
                    inp,
                    "CLAIM_FRAUD_FLAG",
                    SECTION_FRAUD,
                    placeholders={
                        "CODE": _spec("TEXT", f.code),
                        "TXN_COUNT": _spec("COUNT", str(len(ev_ids))),
                    },
                    ev_ids=ev_ids,
                    basis=f.basis,
                    key=f.finding_id,
                )
            )
    return claims


def _risk_grade(inp: ClaimInputs) -> Claim:
    risk = inp.risk
    if risk is None or risk.grade == RiskGrade.INCONCLUSIVE:
        return _missing(inp, "the risk grade")
    ev_ids = _grounded(inp, [ev for fac in risk.factors for ev in fac.ev_ids])
    if ev_ids is None:
        return _missing(inp, "the risk grade")
    return _claim(
        inp,
        "CLAIM_RISK_GRADE",
        SECTION_CREDIT_RISK,
        placeholders={"GRADE": _spec("TEXT", risk.grade.value)},
        ev_ids=ev_ids,
        basis=FactBasis.CALCULATED,
    )


def _latest_policy(inp: ClaimInputs) -> list[PolicyResult]:
    by_rule: dict[str, PolicyResult] = {}
    for r in inp.policy_results:
        by_rule[r.rule_id] = r  # a later stage replaces an earlier one for the same rule
    return [by_rule[k] for k in sorted(by_rule)]


def _policy_claims(inp: ClaimInputs) -> list[Claim]:
    results = _latest_policy(inp)
    if not results:
        return [_missing(inp, "the policy results")]
    claims: list[Claim] = []
    passed = [r for r in results if r.outcome == "PASS"]
    summary_ev = _grounded(inp, [ev for r in passed for ev in r.input_ev_ids])
    if summary_ev is None:
        claims.append(_missing(inp, "the policy pass summary"))
    else:
        claims.append(
            _claim(
                inp,
                "CLAIM_POLICY_PASS_SUMMARY",
                SECTION_POLICY,
                placeholders={
                    "PASS_COUNT": _spec("COUNT", str(len(passed))),
                    "TOTAL": _spec("COUNT", str(len(results))),
                },
                ev_ids=summary_ev,
                basis=FactBasis.CALCULATED,
            )
        )
    for r in results:
        if r.outcome == "FAIL":
            ev_ids = _grounded(inp, r.input_ev_ids)
            claims.append(
                _claim(
                    inp,
                    "CLAIM_POLICY_FAIL",
                    SECTION_POLICY,
                    placeholders={
                        "RULE": _spec("TEXT", r.rule_id),
                        "OBSERVED": _spec("TEXT", r.value_shown),
                        "LIMIT": _spec("TEXT", r.threshold_shown),
                    },
                    ev_ids=ev_ids or (),
                    basis=FactBasis.CALCULATED if ev_ids else FactBasis.MISSING,
                    key=r.rule_id,
                )
            )
        elif r.outcome == "UNKNOWN":
            claims.append(_missing(inp, f"the input of rule {r.rule_id}"))
    return claims


def _proposal_claims(inp: ClaimInputs) -> list[Claim]:
    if not inp.proposals:
        return [_missing(inp, "the proposed structure")]
    proposal = inp.proposals[-1]
    no_loan = (
        str(proposal.binding_constraint) == "NONE_FEASIBLE"
    )  # its amounts are zeros, not a loan
    ev_ids: tuple[str, ...] | None = None
    for app in inp.applications:
        ev_ids = _grounded(inp, list(app.field_ev_ids.values()))
        if ev_ids:
            break
    if ev_ids is None:
        return [_missing(inp, "the proposed structure")]
    sized = [
        _claim(
            inp,
            "CLAIM_PROPOSAL",
            SECTION_PROPOSAL,
            placeholders={
                "AMOUNT": _spec("PAISE", format_inr(proposal.amount_paise)),
                "TENURE": _spec("COUNT", str(proposal.tenure_months)),
                "EMI": _spec("PAISE", format_inr(proposal.emi_paise)),
            },
            ev_ids=ev_ids,
            basis=FactBasis.CALCULATED,
        ),
    ]
    limit = [
        _claim(
            inp,
            "CLAIM_BINDING_CONSTRAINT",
            SECTION_PROPOSAL,
            placeholders={"CONSTRAINT": _spec("TEXT", str(proposal.binding_constraint))},
            ev_ids=ev_ids,
            basis=FactBasis.CALCULATED,
        ),
    ]
    return limit if no_loan else sized + limit


def _objection_claims(inp: ClaimInputs) -> list[Claim]:
    """One claim per (state, objection code), so eleven objections of one code are one sentence,
    not eleven identical ones. Its evidence is the union of theirs; the review packet still lists
    every objection."""
    groups: dict[tuple[str, str], list[Objection]] = {}
    for o in sorted(inp.objections, key=lambda x: x.objection_id):
        if o.status == ObjectionStatus.OPEN:
            key = objection_words(o.code, o.blocker_class.value)
            groups.setdefault(("CLAIM_OBJECTION_OPEN", key), []).append(o)
        elif o.status == ObjectionStatus.CLEARED and o.answer_text:
            groups.setdefault(("CLAIM_OBJECTION_ANSWERED", o.code), []).append(o)
    claims: list[Claim] = []
    for (claim_code, obj_code), members in sorted(groups.items()):
        ev_ids = _grounded(inp, [ev for o in members for ev in o.ev_ids])
        claims.append(
            _claim(
                inp,
                claim_code,
                SECTION_OBJECTIONS,
                placeholders={"CODE": _spec("TEXT", obj_code)},
                ev_ids=ev_ids or (),
                basis=FactBasis.OBSERVED if ev_ids else FactBasis.MISSING,
                key=obj_code,
            )
        )
    return claims


def build_claims(inp: ClaimInputs) -> tuple[Claim, ...]:
    """All claims for one run, in a fixed order (sections in document order, then by key), so the
    same stored facts always give the same list."""
    claims: list[Claim] = [_requested_amount(inp)]
    claims += [
        _from_metric(
            inp,
            code="CLAIM_ABB",
            section=SECTION_CASH_FLOW,
            metric_code="ABB",
            period_kind="RANGE",
            name="ABB",
            kind="PAISE",
            fmt=_paise,
            what="the average bank balance",
        ),
        _from_metric(
            inp,
            code="CLAIM_INFLOW_TREND",
            section=SECTION_CASH_FLOW,
            metric_code="AVG_MONTHLY_TURNOVER",
            period_kind="RANGE",
            name="AVG_TURNOVER",
            kind="PAISE",
            fmt=_paise,
            what="the average monthly turnover",
        ),
        _from_metric(
            inp,
            code="CLAIM_CASH_SHARE",
            section=SECTION_CASH_FLOW,
            metric_code="CASH_DEPOSIT_SHARE",
            period_kind="RANGE",
            name="CASH_SHARE",
            kind="PERCENT_BP",
            fmt=_percent_bp,
            what="the cash share of deposits",
        ),
        _from_metric(
            inp,
            code="CLAIM_BOUNCES",
            section=SECTION_CASH_FLOW,
            metric_code="BOUNCE_COUNT",
            period_kind="RANGE",
            name="BOUNCES",
            kind="COUNT",
            fmt=_count,
            what="the returned instruments",
        ),
        _from_metric(
            inp,
            code="CLAIM_DSCR",
            section=SECTION_CASH_FLOW,
            metric_code="DSCR",
            period_kind="FY",
            name="DSCR",
            kind="RATIO",
            fmt=ratio_text,
            what="the debt service coverage ratio",
        ),
        _from_metric(
            inp,
            code="CLAIM_GST_BANK_RECON",
            section=SECTION_FRAUD,
            metric_code="BANK_TO_GST_RATIO",
            period_kind="RANGE",
            name="RATIO",
            kind="RATIO",
            fmt=ratio_text,
            what="the comparison of bank inflow with GST turnover",
            agent=AgentName.FRAUD,
        ),
    ]
    claims += _fraud_claims(inp)
    no_signals = _no_fraud_signals(inp)
    if no_signals is not None:
        claims.append(no_signals)
    claims.append(_risk_grade(inp))
    claims += _policy_claims(inp)
    claims += _proposal_claims(inp)
    claims += _objection_claims(inp)
    return tuple(claims)
