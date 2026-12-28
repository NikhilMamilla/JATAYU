"""Build policy facts from what is already in the store. Pure given a `CaseReader` and a date.

Owner: Saket. Allowed imports: standard library, contracts, kernel. Status: IMPLEMENTED (pre-structuring and proposal facts).

Rules of this module (fail closed):
- A fact is present only when exactly one clear source exists. A metric that is INCONCLUSIVE, has no
  value, or appears more than once for the same code (ambiguous period) gives NO fact, so a HARD
  rule on it is UNKNOWN and blocks.
- No fact is invented. `SECTOR_CODE` comes from the Udyam `nic_code` through the policy bundle's
  `sector_map` (longest prefix, evidence id required).
- `INFLOW_CONCENTRATION` (R-SW-10) is present only when exactly one metric of that code exists and it
  is Cash-Flow's, status OK, unit RATIO, period kind RANGE, value a `Decimal` in 0..1 (or a
  non-bool int, which the store returns for 1.0000 and 0.0000; it becomes `Decimal(value)`). It is
  passed on unchanged (no rounding). INCONCLUSIVE, PARTIAL, a wrong unit or period, a non-Decimal,
  an out-of-range value or two rows give no fact, so POL-CON-001 is UNKNOWN (SOFT, WARN).
- Facts of the PROPOSAL stage (amount, tenure, DSCR_PROFORMA) come from Structuring's proposal and
  its `DSCR_PROFORMA` metric; `build_proposal_facts` builds them. Exactly one proposal must exist
  for the run, else there is no fact and the HARD rule is UNKNOWN (blocks).
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from decimal import Decimal

from saakshya.contracts.enums import AgentName, MetricStatus, ObjectionStatus, Severity
from saakshya.contracts.ids import CaseId
from saakshya.contracts.metrics import Metric
from saakshya.contracts.ports import CaseReader
from saakshya.contracts.risk import RiskGrade
from saakshya.kernel.policy.sector import sector_for_nic

FactValue = int | Decimal | bool | str
BOUNCE_METRIC = "BOUNCE_COUNT"
INFLOW_METRIC = "INFLOW_CONCENTRATION"
BPS_PER_UNIT = 10_000
_MEDIUM_PLUS = frozenset({Severity.MEDIUM, Severity.HIGH, Severity.CRITICAL})


def _single(metrics: tuple[Metric, ...], code: str) -> Metric | None:
    """The one usable metric with this code, else None (none, inconclusive, or ambiguous)."""
    matching = [m for m in metrics if m.code == code]
    if len(matching) != 1:
        return None
    metric = matching[0]
    if metric.status is MetricStatus.INCONCLUSIVE or metric.value is None:
        return None
    return metric


def _as_ratio(value: object) -> Decimal | None:
    """A RATIO metric value as a Decimal. The store reads a whole-number ratio back as an int (1.0000
    returns as 1, 0.0000 as 0), so a non-bool int is accepted and converted exactly; a bool, a float
    or anything else is not a ratio (a `Metric` already turns a bool into a number)."""
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int) and not isinstance(value, bool):
        return Decimal(value)
    return None


def _months_between(start: date, end: date) -> int | None:
    if end < start:
        return None
    months = (end.year - start.year) * 12 + (end.month - start.month)
    return months - (1 if end.day < start.day else 0)


def build_pre_structuring_facts(
    case: CaseReader,
    case_id: CaseId,
    run_no: int,
    today: date,
    sector_map: Mapping[str, str] | None = None,
) -> tuple[dict[str, FactValue], dict[str, tuple[str, ...]]]:
    """Return (facts, ev_ids by fact code) for the PRE_STRUCTURING rules. `today` comes from the
    injected clock, never from the system. `sector_map` is the policy bundle's NIC-prefix table."""
    facts: dict[str, FactValue] = {}
    ev: dict[str, tuple[str, ...]] = {}
    metrics = case.metrics()

    def take(code: str, fact: str) -> Metric | None:
        metric = _single(metrics, code)
        if metric is not None:
            ev[fact] = tuple(metric.input_ev_ids)
        return metric

    bounce = take(BOUNCE_METRIC, "BOUNCE_COUNT")
    # The rule says "at most N in 6 months": a count over fewer months, or with a month missing, says
    # nothing about the rest. Only an OK metric (6 full months, no holes) is a fact; otherwise the
    # HARD rule is UNKNOWN and blocks until the missing statements are given.
    if bounce is not None and bounce.status is MetricStatus.OK and isinstance(bounce.value, int):
        facts["BOUNCE_COUNT"] = bounce.value
    for code in ("KYC_MATCH", "UDYAM_VALID"):
        flag = take(code, code)
        if flag is not None and flag.value in (0, 1):
            facts[code] = flag.value == 1
    cash = take("CASH_DEPOSIT_SHARE", "CASH_DEPOSIT_SHARE")
    if cash is not None and cash.unit == "BPS" and isinstance(cash.value, int):
        # CASH_DEPOSIT_SHARE is BPS, an int (CCR-003 section 5; 2500 = 25 percent). The rule's
        # threshold is a ratio ("0.40"), so convert exactly. Any other unit gives no fact.
        facts["CASH_DEPOSIT_SHARE"] = Decimal(cash.value) / Decimal(BPS_PER_UNIT)

    inflow = _single(metrics, INFLOW_METRIC)
    share = _as_ratio(inflow.value) if inflow is not None else None
    if (
        inflow is not None
        and share is not None
        and inflow.status is MetricStatus.OK
        and inflow.agent == AgentName.CASH_FLOW
        and inflow.unit == "RATIO"
        and inflow.period.kind == "RANGE"
        and Decimal(0) <= share <= Decimal(1)
    ):
        facts["INFLOW_CONCENTRATION"] = share
        ev["INFLOW_CONCENTRATION"] = tuple(inflow.input_ev_ids)

    # SECTOR_CODE: exactly one Udyam record, a NIC code that hits the bundle's map by longest prefix,
    # and an evidence id for that field. Anything else gives no fact (POL-SEC-001 UNKNOWN, blocks).
    udyam = case.udyam_records()
    if sector_map and len(udyam) == 1:
        sector = sector_for_nic(sector_map, udyam[0].nic_code)
        nic_ev = udyam[0].field_ev_ids.get("nic_code")
        if sector is not None and nic_ev:
            facts["SECTOR_CODE"] = sector
            ev["SECTOR_CODE"] = (nic_ev,)

    apps = case.loan_applications()
    if len(apps) == 1 and apps[0].date_of_commencement is not None:
        age = _months_between(apps[0].date_of_commencement, today)
        if age is not None:
            facts["BUSINESS_AGE_MONTHS"] = age
            ref = apps[0].field_ev_ids.get("date_of_commencement")
            ev["BUSINESS_AGE_MONTHS"] = (ref,) if ref else ()

    bureaus = case.bureau_reports()
    if len(bureaus) == 1:
        report = bureaus[0]
        if report.bureau_score is not None and report.bureau_score >= 0:
            facts["BUREAU_SCORE"] = report.bureau_score
            ref = report.field_ev_ids.get("bureau_score")
            ev["BUREAU_SCORE"] = (ref,) if ref else ()
        if report.report_date is not None and report.report_date <= today:
            facts["BUREAU_AGE_DAYS"] = (today - report.report_date).days
            ref = report.field_ev_ids.get("report_date")
            ev["BUREAU_AGE_DAYS"] = (ref,) if ref else ()

    # An assessment whose grade is INCONCLUSIVE is not a grade: pricing needs a real one (POL-RSK-001).
    assessment = case.get_risk_assessment(case_id, run_no)
    facts["RISK_GRADE_AVAILABLE"] = (
        assessment is not None and assessment.grade != RiskGrade.INCONCLUSIVE
    )

    # POL-FRD-001: OPEN CRITICAL findings written by the Fraud agent, this run. Same rule as the
    # scorecard's FRAUD_CRITICAL_COUNT (A7): Intake and other agents' findings are not counted. The
    # count is only a fact when Fraud finished (its RANGE BANK_TO_GST_RATIO exists, in any status):
    # otherwise 0 would be a guess, the fact is absent and the HARD rule is UNKNOWN (blocks).
    fraud_done = any(
        m.code == "BANK_TO_GST_RATIO"
        and m.agent == AgentName.FRAUD
        and m.run_no == run_no
        and m.period.kind == "RANGE"
        for m in metrics
    )
    if fraud_done:
        critical = [
            f
            for f in case.findings()
            if f.agent == AgentName.FRAUD
            and f.status == ObjectionStatus.OPEN
            and f.severity == Severity.CRITICAL
            and f.run_no == run_no
        ]
        facts["FRAUD_CRITICAL_COUNT"] = len(critical)
        ev["FRAUD_CRITICAL_COUNT"] = tuple(sorted({e for f in critical for e in f.ev_ids}))

    mismatch = [
        f for f in case.findings() if f.code == "GST_BANK_MISMATCH" and f.severity in _MEDIUM_PLUS
    ]
    if mismatch:
        facts["GST_BANK_MISMATCH_MEDIUM_PLUS"] = True
        ev["GST_BANK_MISMATCH_MEDIUM_PLUS"] = tuple(sorted({e for f in mismatch for e in f.ev_ids}))
    elif _single(metrics, "BANK_TO_GST_RATIO") is not None:
        facts["GST_BANK_MISMATCH_MEDIUM_PLUS"] = False  # the check ran and found nothing
    return facts, ev


def build_proposal_facts(
    case: CaseReader,
) -> tuple[dict[str, FactValue], dict[str, tuple[str, ...]]]:
    """Return (facts, ev_ids by fact code) for the PROPOSAL-stage rules (policy pass 2).

    `PROPOSED_AMOUNT` and `PROPOSED_TENURE_MONTHS` come from the one `LoanProposal` of the run;
    zero or several proposals give no fact. `DSCR_PROFORMA` comes from the metric of that code
    written by Structuring (the proposal has no field for it); a whole-number value read back as an int
    (2.0000 returns as 2) counts, as for `INFLOW_CONCENTRATION`; an INCONCLUSIVE, missing or
    ambiguous metric gives no fact. A proposal has no evidence ids of its own, so those facts cite
    none; the metric's own input evidence is cited for `DSCR_PROFORMA`."""
    facts: dict[str, FactValue] = {}
    ev: dict[str, tuple[str, ...]] = {}
    proposals = case.proposals()
    if len(proposals) == 1:
        facts["PROPOSED_AMOUNT"] = proposals[0].amount_paise
        facts["PROPOSED_TENURE_MONTHS"] = proposals[0].tenure_months
        ev["PROPOSED_AMOUNT"] = ()
        ev["PROPOSED_TENURE_MONTHS"] = ()
    proforma = _single(case.metrics(), "DSCR_PROFORMA")
    dscr = _as_ratio(proforma.value) if proforma is not None else None
    if proforma is not None and dscr is not None:
        facts["DSCR_PROFORMA"] = dscr
        ev["DSCR_PROFORMA"] = tuple(proforma.input_ev_ids)
    return facts, ev
