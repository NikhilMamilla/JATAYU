"""Scorecard fact table: contract records in, scorecard `Fact`s out (credit_risk_design.md section 8).

Owner: Rishith. Pure and deterministic: no I/O, no wall clock (today comes from `ctx.clock`), no LLM.
The real Credit-Risk agent (Week 2) calls `build_fact_table` with what `ctx.case` returns; until then the agent
stays a STUB and this module is exercised by tests only.

Rules (contracts 0.2.3, CCR-003/004 supplement A6-A9):
- A6/A9: each metric fact reads exactly one candidate: same code, written by its producer agent, for this run,
  with the expected `Period` kind (RANGE; FY for DSCR). Zero candidates -> MISSING. More than one -> MISSING,
  never first-wins, named in `missing` as "AMBIGUOUS_METRIC:<code>". The result never depends on list order.
- A7: FRAUD_CRITICAL_COUNT / FRAUD_HIGH_COUNT count OPEN findings with agent == FRAUD only (Intake scan
  findings are not counted). Missing when the Fraud agent did not complete.
- A8: VINTAGE_MONTHS = whole calendar months from LoanApplication.date_of_commencement to today.
- Bureau: only a COMMERCIAL report is the applicant's; CONSUMER and UNKNOWN reports are never used. KYC: only
  a pack with subject == APPLICANT is the applicant's; UNKNOWN is never used. Exactly one, or MISSING.
`missing` entries are "<REASON>:<name>" strings, sorted, for `AgentOutput.missing`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Final

from saakshya.contracts.enums import AgentName, MetricStatus, ObjectionStatus, Severity
from saakshya.contracts.findings import Finding
from saakshya.contracts.metrics import Metric
from saakshya.contracts.parsed import BureauReport, KycPack, LoanApplication
from saakshya.contracts.period import PeriodKind
from saakshya.kernel.scoring.engine import Fact
from saakshya.kernel.scoring.schema import KNOWN_FACTS
from saakshya.kernel.scoring.vintage import whole_calendar_months


@dataclass(frozen=True)
class MetricSource:
    code: str
    agent: AgentName
    period_kind: PeriodKind


METRIC_SOURCES: Final[tuple[MetricSource, ...]] = (
    MetricSource("ABB", AgentName.CASH_FLOW, "RANGE"),
    MetricSource("BOUNCE_COUNT", AgentName.CASH_FLOW, "RANGE"),
    MetricSource("CASH_DEPOSIT_SHARE", AgentName.CASH_FLOW, "RANGE"),
    MetricSource("MONTHS_COVERED", AgentName.CASH_FLOW, "RANGE"),
    MetricSource("DSCR", AgentName.CASH_FLOW, "FY"),  # never DSCR_BANK_PROXY or DSCR_PROFORMA
    MetricSource("BANK_TO_GST_RATIO", AgentName.FRAUD, "RANGE"),
)
"""Scorecard fact name == metric code for these six (design rows 8-13)."""

BUREAU_FIELDS: Final[tuple[tuple[str, str], ...]] = (
    ("BUREAU_SCORE", "bureau_score"),
    ("BUREAU_HISTORY_MONTHS", "history_months"),
    ("BUREAU_DPD30_12M", "dpd30_12m_count"),
    ("BUREAU_DPD90_24M", "dpd90_24m_count"),
    ("BUREAU_UTILISATION_BP", "utilisation_bp"),
    ("BUREAU_ENQUIRIES_6M", "enquiries_6m_count"),
)
"""(scorecard fact, `BureauReport` field) - design rows 1-6. Evidence key = field name (addendum A3)."""

FRAUD_COUNTS: Final[tuple[tuple[str, Severity], ...]] = (
    ("FRAUD_CRITICAL_COUNT", Severity.CRITICAL),
    ("FRAUD_HIGH_COUNT", Severity.HIGH),
)


@dataclass(frozen=True)
class FactTable:
    facts: Mapping[str, Fact]
    """Present facts only; an absent key is a MISSING fact for the engine."""
    missing: tuple[str, ...]
    """Sorted "<REASON>:<name>" entries for `AgentOutput.missing`."""
    counted_finding_ids: Mapping[str, tuple[str, ...]]
    """FRAUD_*_COUNT -> the sorted finding ids counted (for `RiskCap.finding_ids`)."""
    applicant_kyc: KycPack | None
    """The applicant's KYC pack for the identity checks (rows 16-20), or None (then KYC_MATCH is missing)."""


def build_fact_table(
    *,
    run_no: int,
    today: date,
    metrics: Iterable[Metric],
    findings: Iterable[Finding],
    bureau_reports: Iterable[BureauReport],
    loan_applications: Iterable[LoanApplication],
    kyc_packs: Iterable[KycPack],
    fraud_completed: bool,
) -> FactTable:
    """Build every fact the scorecard reads except KYC_MATCH (the identity checks produce that one).
    `today` must be `ctx.clock.now().date()`. `fraud_completed`: the Fraud agent finished this run (if not,
    the fraud counts are missing, so the knock-outs make the grade INCONCLUSIVE instead of assuming zero)."""
    facts: dict[str, Fact] = {}
    missing: set[str] = set()
    metric_list = tuple(metrics)
    for source in METRIC_SOURCES:
        _metric_fact(source, run_no, metric_list, facts, missing)
    _bureau_facts(tuple(bureau_reports), facts, missing)
    _vintage_fact(tuple(loan_applications), today, facts, missing)
    counted = _fraud_counts(run_no, tuple(findings), fraud_completed, facts, missing)
    applicant_kyc = _one(
        [p for p in kyc_packs if p.subject == "APPLICANT"], "KYC_APPLICANT", missing
    )
    if applicant_kyc is None:
        missing.add("MISSING_SOURCE:KYC_MATCH")
    return FactTable(
        facts=dict(sorted(facts.items())),
        missing=tuple(sorted(missing)),
        counted_finding_ids=counted,
        applicant_kyc=applicant_kyc,
    )


def _metric_fact(
    source: MetricSource,
    run_no: int,
    metrics: tuple[Metric, ...],
    facts: dict[str, Fact],
    missing: set[str],
) -> None:
    candidates = [
        m
        for m in metrics
        if m.code == source.code
        and m.agent == source.agent
        and m.run_no == run_no
        and m.period.kind == source.period_kind
    ]
    if not candidates:
        missing.add(f"MISSING_METRIC:{source.code}")
        return
    if len(candidates) > 1:
        missing.add(f"AMBIGUOUS_METRIC:{source.code}")  # never first-wins (A6/A9)
        return
    metric = candidates[0]
    if metric.status == MetricStatus.INCONCLUSIVE or metric.value is None:
        missing.add(f"INCONCLUSIVE_METRIC:{source.code}")
        return
    if metric.unit != KNOWN_FACTS[source.code]:
        missing.add(f"UNIT_MISMATCH:{source.code}")
        return
    value = metric.value
    if source.code in ("DSCR", "BANK_TO_GST_RATIO"):
        value = Decimal(value)
    elif not isinstance(value, int):
        missing.add(f"UNIT_MISMATCH:{source.code}")  # a non-integer paise/count/bps/months value
        return
    facts[source.code] = Fact(value, tuple(sorted(metric.input_ev_ids)))


def _bureau_facts(
    reports: tuple[BureauReport, ...], facts: dict[str, Fact], missing: set[str]
) -> None:
    report = _one([r for r in reports if r.report_kind == "COMMERCIAL"], "BUREAU_REPORT", missing)
    if report is None:
        return  # every bureau fact missing -> the engine uses the thin-file card (design row 22)
    for fact_name, field in BUREAU_FIELDS:
        value = getattr(report, field)
        if value is None:
            missing.add(f"MISSING_FIELD:{fact_name}")
            continue
        ev_id = report.field_ev_ids.get(field)
        facts[fact_name] = Fact(value, (ev_id,) if ev_id else ())


def _vintage_fact(
    applications: tuple[LoanApplication, ...],
    today: date,
    facts: dict[str, Fact],
    missing: set[str],
) -> None:
    application = _one(list(applications), "LOAN_APPLICATION", missing)
    if application is None:
        missing.add("MISSING_SOURCE:VINTAGE_MONTHS")
        return
    if application.date_of_commencement is None:
        missing.add("MISSING_FIELD:VINTAGE_MONTHS")
        return
    months = whole_calendar_months(application.date_of_commencement, today)
    if months is None:
        missing.add("INVALID_DATE:VINTAGE_MONTHS")  # commencement after today
        return
    ev_id = application.field_ev_ids.get("date_of_commencement")
    facts["VINTAGE_MONTHS"] = Fact(months, (ev_id,) if ev_id else ())


def _fraud_counts(
    run_no: int,
    findings: tuple[Finding, ...],
    fraud_completed: bool,
    facts: dict[str, Fact],
    missing: set[str],
) -> dict[str, tuple[str, ...]]:
    counted: dict[str, tuple[str, ...]] = {}
    for fact_name, severity in FRAUD_COUNTS:
        if not fraud_completed:
            missing.add(f"MISSING_SOURCE:{fact_name}")
            continue
        ids = tuple(
            sorted(
                f.finding_id
                for f in findings
                if f.agent == AgentName.FRAUD
                and f.status == ObjectionStatus.OPEN
                and f.severity == severity
                and f.run_no == run_no
            )
        )
        facts[fact_name] = Fact(len(ids))
        counted[fact_name] = ids
    return counted


def _one[T](candidates: list[T], name: str, missing: set[str]) -> T | None:
    """Exactly one candidate, else None with the reason recorded (never first-wins)."""
    if len(candidates) == 1:
        return candidates[0]
    missing.add(f"{'AMBIGUOUS' if candidates else 'MISSING'}_SOURCE:{name}")
    return None
