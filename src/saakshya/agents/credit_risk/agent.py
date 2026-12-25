"""Agent 4: Credit Risk. Deterministic grade and identity facts; no LLM. Never decides: Policy and the officer do.

Owner: Rishith. Allowed imports: contracts, kernel, ports (and this package). Design: credit_risk_design.md.
Status (W2-RS-02, Week 2): REAL.
- `make_run(loaded, pinned_hash=...)` is the full agent: read through `ctx.case`, build the fact table
  (`facts.py`), run the identity checks (`checks.py`), score with the pinned scorecard (`kernel.scoring`), and
  write through `ctx.out`: findings, the `KYC_MATCH` and `UDYAM_VALID` metrics, and the `RiskAssessment`.
- `run` (what the registry finds today) does everything except the grade. The scorecard cannot reach the agent
  through `AgentContext`, and agents do no file I/O, so until the orchestrator builds
  `make_run_from_text(<scorecard text>, pinned_hash=SCORECARD_V1_HASH)` at worker start, `run` writes the
  identity facts and findings, writes NO `RiskAssessment`, and reports INCONCLUSIVE with `SCORECARD_NOT_WIRED`.
  Nothing is graded without a pinned scorecard.
Failure ladder (design section 4):
- no bureau report or short history: thin-file card, finding `BUREAU_MISSING_THIN_FILE`;
- too much weight missing, or a knock-out fact (KYC, fraud counts) missing: grade INCONCLUSIVE, `RISK_INCONCLUSIVE`;
- scorecard invalid or its hash is not the pinned one: status FAILED, nothing written.
Fraud counts are read only when the Fraud agent finished this run, shown by its one RANGE `BANK_TO_GST_RATIO`
metric (decision A6: written exactly once per run, even when INCONCLUSIVE). Otherwise they are missing, and the
fraud knock-outs make the grade INCONCLUSIVE instead of assuming zero. Decided by Nikhil (Sun 6 Dec 2026): "Fraud
finished this run" means a RANGE `BANK_TO_GST_RATIO` metric exists for the run, in any status; a failed Fraud agent
is shown to the officer by the Challenger's `CHK_AGENT_FAILED` objection, not by this agent.
A fact that cites no evidence is not scored (`NO_EVIDENCE:<fact>` in `missing`): every scored factor must cite
evidence (contract rule on `RiskFactorResult`). Knock-out facts are exempt: a zero fraud count cites nothing.
Ids are deterministic (case, run, record key), so a rerun writes identical records.
Never raises. Never touches `ctx.llm`. Error messages carry the exception class only, never values.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterable
from datetime import date, datetime, timedelta
from typing import Final

from saakshya.agents.credit_risk.checks import FlagResult, Issue, kyc_match, udyam_valid
from saakshya.agents.credit_risk.facts import FactTable, build_fact_table
from saakshya.contracts.agent_io import AgentContext, AgentError, AgentInput, AgentOutput
from saakshya.contracts.enums import AgentName, AgentStatus, FactBasis, MetricStatus, Severity
from saakshya.contracts.findings import Finding
from saakshya.contracts.metrics import Metric
from saakshya.contracts.parsed import BureauReport, LoanApplication
from saakshya.contracts.period import Period
from saakshya.contracts.ports import AgentFn
from saakshya.contracts.risk import RiskAssessment, RiskGrade
from saakshya.kernel.scoring import Fact, LoadedScorecard, load_scorecard_from_text, score
from saakshya.kernel.scoring.adapter import to_risk_assessment
from saakshya.kernel.scoring.engine import ScoreResult

IS_STUB: Final = False
AGENT: Final = AgentName.CREDIT_RISK
SCORECARD_V1_HASH: Final = "f5d69ba95f5046a9085bf84fdacf0ceb5b6a1614dcba2df03edb88449901fc7a"
"""Hash of `config/scoring/scorecard_v1.yaml` (SAAKSHYA_MSME 1.1.0, decision W2-RS-08). A test checks the file still
hashes to it; `orchestrator.scorecard_wiring.load_scorecard` refuses to start the worker on any other hash."""
BUREAU_STALE_DAYS: Final = 90
"""`config/app.yaml` `scoring.bureau_stale_days`; the caller passes the configured value once config is wired."""
MISSING_SCORECARD: Final = "SCORECARD_NOT_WIRED"
ERROR_HASH_MISMATCH: Final = "SCORECARD_HASH_MISMATCH"
ERROR_SCORECARD_INVALID: Final = "SCORECARD_INVALID"
ERROR_INTERNAL: Final = "CREDIT_RISK_INTERNAL"
FORMULA_VERSION: Final = 1
FORMULA_IDS: Final = {
    "KYC_MATCH": "credit_risk.kyc_match",
    "UDYAM_VALID": "credit_risk.udyam_valid",
}


def run(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
    """Default `AgentFn`: identity facts and findings only; no grade until the scorecard is wired."""
    return _execute(ctx, inp, None, "", BUREAU_STALE_DAYS)


def make_run(
    loaded: LoadedScorecard, *, pinned_hash: str, bureau_stale_days: int = BUREAU_STALE_DAYS
) -> AgentFn:
    """The full agent, closed over one validated scorecard. Fails closed (status FAILED, nothing written) on every
    call if the scorecard's hash is not `pinned_hash`."""
    if loaded.hash != pinned_hash:
        return _always_failed(ERROR_HASH_MISMATCH)

    def _run(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
        return _execute(ctx, inp, loaded, pinned_hash, bureau_stale_days)

    return _run


def make_run_from_text(
    text: str, *, pinned_hash: str, bureau_stale_days: int = BUREAU_STALE_DAYS
) -> AgentFn:
    """`make_run` from the scorecard's YAML text. Invalid text gives an agent that always fails closed."""
    try:
        loaded = load_scorecard_from_text(text)
    except ValueError:  # ScorecardInvalid and YamlRejected are both ValueErrors
        return _always_failed(ERROR_SCORECARD_INVALID)
    return make_run(loaded, pinned_hash=pinned_hash, bureau_stale_days=bureau_stale_days)


def _always_failed(code: str) -> AgentFn:
    def _run(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
        del ctx
        error = AgentError(code=code, message="scorecard refused", retryable=False)
        return _output(inp, 0, AgentStatus.FAILED, errors=(error,))

    return _run


def _output(
    inp: AgentInput,
    duration_ms: int,
    status: AgentStatus,
    *,
    findings: tuple[Finding, ...] = (),
    metrics: tuple[Metric, ...] = (),
    missing: tuple[str, ...] = (),
    errors: tuple[AgentError, ...] = (),
    risk_assessment: RiskAssessment | None = None,
) -> AgentOutput:
    return AgentOutput(
        case_id=inp.case_id,
        run_id=inp.run_id,
        agent=AGENT,
        status=status,
        findings=findings,
        metrics=metrics,
        missing=missing,
        errors=errors,
        duration_ms=max(0, duration_ms),
        risk_assessment=risk_assessment,
    )


def _execute(
    ctx: AgentContext,
    inp: AgentInput,
    loaded: LoadedScorecard | None,
    pinned_hash: str,
    stale_days: int,
) -> AgentOutput:
    started: datetime | None = None

    def elapsed_ms() -> int:
        start = started
        if start is None:
            return 0
        try:
            return (ctx.clock.now() - start) // timedelta(milliseconds=1)
        except Exception:  # a clock failing at the end never hides the run's real outcome
            return 0

    try:
        started = ctx.clock.now()  # inside the try: a failing clock must not make run raise
        return _assess(ctx, inp, loaded, pinned_hash, stale_days, started.date(), elapsed_ms)
    except Exception as exc:  # the agent must never raise
        error = AgentError(code=ERROR_INTERNAL, message=type(exc).__name__, retryable=False)
        return _output(inp, elapsed_ms(), AgentStatus.FAILED, errors=(error,))


def _record_id(prefix: str, inp: AgentInput, key: str) -> str:
    digest = hashlib.sha256(f"{inp.case_id}|{inp.run_no}|{key}".encode()).hexdigest()
    return f"{prefix}-{digest[:40]}"


def _single[T](items: Iterable[T]) -> T | None:
    values = tuple(items)
    return values[0] if len(values) == 1 else None


def _assess(
    ctx: AgentContext,
    inp: AgentInput,
    loaded: LoadedScorecard | None,
    pinned_hash: str,
    stale_days: int,
    today: date,
    elapsed_ms: Callable[[], int],
) -> AgentOutput:
    case = ctx.case
    metrics_in = case.metrics()
    bureau_reports = case.bureau_reports()
    applications = case.loan_applications()
    fraud_completed = any(
        m.code == "BANK_TO_GST_RATIO"
        and m.agent == AgentName.FRAUD
        and m.run_no == inp.run_no
        and m.period.kind == "RANGE"
        for m in metrics_in
    )
    table = build_fact_table(
        run_no=inp.run_no,
        today=today,
        metrics=metrics_in,
        findings=case.findings(),
        bureau_reports=bureau_reports,
        loan_applications=applications,
        kyc_packs=case.kyc_packs(),
        fraud_completed=fraud_completed,
    )
    application: LoanApplication | None = _single(applications)
    bureau: BureauReport | None = _single(
        r for r in bureau_reports if r.report_kind == "COMMERCIAL"
    )
    kyc = kyc_match(
        applicant_kyc=table.applicant_kyc,
        application=application,
        bureau=bureau,
        gst_returns=case.gst_returns(),
        accounts=case.financial_statements(),
        statements=case.bank_statements(),
    )
    udyam = udyam_valid(records=case.udyam_records(), applicant_kyc=table.applicant_kyc)

    issues: list[Issue] = [*kyc.issues, *udyam.issues]
    missing: set[str] = {*table.missing, *kyc.missing, *udyam.missing}
    stale = _stale_issue(bureau, today, stale_days, missing)
    if stale is not None:
        issues.append(stale)

    result: ScoreResult | None = None
    if loaded is None:
        missing.add(MISSING_SCORECARD)
    else:
        result = score(loaded, _scorable_facts(table, kyc, loaded, missing))
        issues.extend(_score_issues(result, table, loaded))

    issues.sort(key=lambda i: i.key)
    findings = tuple(_finding(issue, inp) for issue in issues)
    id_by_key = {issue.key: f.finding_id for issue, f in zip(issues, findings, strict=True)}
    metrics = (
        _flag_metric("KYC_MATCH", kyc, inp, today, id_by_key),
        _flag_metric("UDYAM_VALID", udyam, inp, today, id_by_key),
    )
    assessment: RiskAssessment | None = None
    if result is not None and loaded is not None:
        mismatch_ids = tuple(
            sorted(id_by_key[i.key] for i in kyc.issues if i.code == "KYC_IDENTITY_MISMATCH")
        )
        ids_by_fact = {**table.counted_finding_ids, "KYC_MATCH": mismatch_ids}
        cap_ids = {k.code: ids_by_fact.get(k.fact, ()) for k in loaded.scorecard.knockouts}
        assessment = to_risk_assessment(
            result,
            case_id=inp.case_id,
            run_no=inp.run_no,
            cap_finding_ids=cap_ids,
            expected_scorecard_hash=pinned_hash,
        )

    for finding in findings:
        ctx.out.write_finding(finding)
    for metric in metrics:
        ctx.out.write_metric(metric)
    if assessment is not None:
        ctx.out.write_risk_assessment(assessment)

    graded = assessment is not None and assessment.grade != RiskGrade.INCONCLUSIVE
    return _output(
        inp,
        elapsed_ms(),
        AgentStatus.OK if graded else AgentStatus.INCONCLUSIVE,
        findings=findings,
        metrics=metrics,
        missing=tuple(sorted(missing)),
        risk_assessment=assessment,
    )


def _scorable_facts(
    table: FactTable, kyc: FlagResult, loaded: LoadedScorecard, missing: set[str]
) -> dict[str, Fact]:
    """Facts for the engine: the fact table plus `KYC_MATCH`, minus any non-knock-out fact without evidence."""
    knockout_facts = {k.fact for k in loaded.scorecard.knockouts}
    facts: dict[str, Fact] = {}
    for name, fact in table.facts.items():
        if not fact.ev_ids and name not in knockout_facts:
            missing.add(f"NO_EVIDENCE:{name}")
            continue
        facts[name] = fact
    if kyc.value is not None:
        facts["KYC_MATCH"] = Fact(kyc.value, kyc.ev_ids)
    return facts


def _stale_issue(
    bureau: BureauReport | None, today: date, limit_days: int, missing: set[str]
) -> Issue | None:
    if bureau is None or bureau.report_date is None:
        return None
    age = (today - bureau.report_date).days
    if age < 0:
        missing.add("INVALID_DATE:BUREAU_REPORT_DATE")
        return None
    if age <= limit_days:
        return None
    ev = bureau.field_ev_ids.get("report_date")
    if ev is None:
        missing.add("NO_EVIDENCE:BUREAU_REPORT_DATE")
        return None
    return Issue(
        code="BUREAU_STALE",
        severity=Severity.MEDIUM if age > 2 * limit_days else Severity.LOW,
        basis=FactBasis.CALCULATED,
        summary=f"Bureau report is {age} days old; the limit is {limit_days} days.",
        params={"report_age_days": age, "limit_days": limit_days},
        ev_ids=(ev,),
        key="BUREAU_STALE",
    )


def _score_issues(result: ScoreResult, table: FactTable, loaded: LoadedScorecard) -> list[Issue]:
    issues: list[Issue] = []
    if result.thin_file:
        history = table.facts.get("BUREAU_HISTORY_MONTHS")
        cited: tuple[str, ...]
        if history is None or not history.ev_ids:
            reason, months, cited = "NO_BUREAU_HISTORY", 0, ()  # 0 = nothing usable printed
        else:
            reason, months, cited = "HISTORY_BELOW_MINIMUM", int(history.value), history.ev_ids
        issues.append(
            Issue(
                code="BUREAU_MISSING_THIN_FILE",
                severity=Severity.INFO,
                basis=FactBasis.MISSING,
                summary="No usable commercial bureau history; the thin-file card was used "
                "(best grade B).",
                params={"history_months": months, "no_txn_reason": reason},
                ev_ids=cited,
                key="BUREAU_MISSING_THIN_FILE",
            )
        )
    if result.grade == "INCONCLUSIVE":
        issues.append(
            Issue(
                code="RISK_INCONCLUSIVE",
                severity=Severity.HIGH,
                basis=FactBasis.MISSING,
                summary="No risk grade: required data is missing.",
                params={
                    "scored_weight_pct": result.scored_weight_pct,
                    "min_scored_weight_pct": loaded.scorecard.min_scored_weight_pct,
                    "no_txn_reason": result.inconclusive_reason or "INCONCLUSIVE",
                },
                ev_ids=(),
                key="RISK_INCONCLUSIVE",
            )
        )
    return issues


def _finding(issue: Issue, inp: AgentInput) -> Finding:
    return Finding(
        finding_id=_record_id("CRF", inp, issue.key),
        code=issue.code,
        severity=issue.severity,
        basis=issue.basis,
        agent=AGENT,
        run_no=inp.run_no,
        summary=issue.summary,
        params=dict(issue.params),
        ev_ids=issue.ev_ids,
    )


def _flag_metric(
    code: str, flag: FlagResult, inp: AgentInput, today: date, id_by_key: dict[str, str]
) -> Metric:
    inconclusive = flag.value is None
    return Metric(
        metric_id=_record_id("CRM", inp, code),
        code=code,
        value=flag.value,
        unit="BOOL",
        formula_id=FORMULA_IDS[code],
        formula_version=FORMULA_VERSION,
        input_ev_ids=() if inconclusive else flag.ev_ids,
        period=Period(
            kind="RANGE", start=today, end=today, label=f"{today.isoformat()}..{today.isoformat()}"
        ),
        status=MetricStatus.INCONCLUSIVE if inconclusive else MetricStatus.OK,
        inconclusive_reason="MISSING_INPUT" if inconclusive else None,
        related_finding_ids=tuple(sorted(id_by_key[i.key] for i in flag.issues)),
        agent=AGENT,
        run_no=inp.run_no,
    )
