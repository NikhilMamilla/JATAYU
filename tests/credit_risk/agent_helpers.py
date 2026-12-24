"""Shared helpers for the Credit-Risk agent tests (Rishith). All data is synthetic.

TEST INPUT, labelled: the synthetic scenarios do not yet carry everything the real agent reads, so some tests add
it here and say so. Each addition names the upstream item that will make it unnecessary:
- Cash-Flow metrics (ABB, BOUNCE_COUNT, CASH_DEPOSIT_SHARE, MONTHS_COVERED, DSCR): Sathwik's real Cash-Flow
  agent (W2-SW-03). Fraud's RANGE BANK_TO_GST_RATIO and fraud findings: the real Fraud agent (W2-SW-07).
- `complete_identity_documents`: the generator writes the bureau report as `report_kind="UNKNOWN"` with no
  `history_months`, cites no evidence for the application's name, PAN, GSTIN and commencement date, and writes the
  Udyam number as `UDYAM-SYN-0001` (not the portal format). The scenario generator update (Sathwik's W2-SW-12, due Fri 11 Dec)
  and the parsers (W3-RS-07) replace this.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from synthetic.generator.bundle import CaseBundle

from saakshya.contracts.agent_io import AgentContext, AgentInput, Budget
from saakshya.contracts.enums import AgentName, FactBasis, MetricStatus, Severity
from saakshya.contracts.findings import Finding
from saakshya.contracts.ids import make_ev_id
from saakshya.contracts.metrics import Metric
from saakshya.contracts.parsed import (
    BankStatement,
    BureauReport,
    FinancialStatements,
    GstReturn,
    KycPack,
    LoanApplication,
    UdyamRecord,
)
from saakshya.contracts.period import Period
from saakshya.contracts.risk import RiskAssessment

TODAY = datetime(2026, 12, 8, 10, 0, 0, tzinfo=UTC)
RANGE = Period(
    kind="RANGE", start=date(2025, 4, 1), end=date(2026, 3, 31), label="2025-04-01..2026-03-31"
)
FY = Period(kind="FY", start=date(2025, 4, 1), end=date(2026, 3, 31), label="FY2025-26")


class FixedClock:
    def now(self) -> datetime:
        return TODAY


@dataclass
class FakeReader:
    """A `CaseReader` over in-memory records. Methods the agent must not need are absent on purpose."""

    kyc: tuple[KycPack, ...] = ()
    udyam: tuple[UdyamRecord, ...] = ()
    bureau: tuple[BureauReport, ...] = ()
    applications: tuple[LoanApplication, ...] = ()
    metric_list: tuple[Metric, ...] = ()
    finding_list: tuple[Finding, ...] = ()

    def kyc_packs(self) -> tuple[KycPack, ...]:
        return self.kyc

    def udyam_records(self) -> tuple[UdyamRecord, ...]:
        return self.udyam

    def bureau_reports(self) -> tuple[BureauReport, ...]:
        return self.bureau

    def loan_applications(self) -> tuple[LoanApplication, ...]:
        return self.applications

    # Read only for the printed name (the same business on every paper); empty here: these tests are about the rest.
    def gst_returns(self) -> tuple[GstReturn, ...]:
        return ()

    def financial_statements(self) -> tuple[FinancialStatements, ...]:
        return ()

    def bank_statements(self) -> tuple[BankStatement, ...]:
        return ()

    def metrics(self) -> tuple[Metric, ...]:
        return self.metric_list

    def findings(self) -> tuple[Finding, ...]:
        return self.finding_list


@dataclass
class RecordingWriter:
    findings: list[Finding] = field(default_factory=list)
    metrics: list[Metric] = field(default_factory=list)
    assessments: list[RiskAssessment] = field(default_factory=list)

    def write_finding(self, finding: Finding) -> None:
        self.findings.append(finding)

    def write_metric(self, metric: Metric) -> None:
        self.metrics.append(metric)

    def write_risk_assessment(self, risk_assessment: RiskAssessment) -> None:
        self.assessments.append(risk_assessment)


class Untouchable:
    """Fails on any use. Stands in for ports the agent must never touch (`ctx.llm` and friends)."""

    def __init__(self, name: str) -> None:
        object.__setattr__(self, "_name", name)

    def __getattr__(self, attr: str) -> Any:
        raise AssertionError(
            f"the agent touched ctx.{object.__getattribute__(self, '_name')}.{attr}"
        )

    def __call__(self, *args: object, **kwargs: object) -> Any:
        raise AssertionError(f"the agent called ctx.{object.__getattribute__(self, '_name')}")


def context(reader: object, writer: object) -> AgentContext:
    return AgentContext(
        case=reader,  # type: ignore[arg-type]
        out=writer,  # type: ignore[arg-type]
        clock=FixedClock(),
        budget=Budget(max_tokens=0, max_llm_calls=0, max_wall_s=120),
        llm=Untouchable("llm"),
        resolver=Untouchable("resolver"),
        formulas=Untouchable("formulas"),
        policy=Untouchable("policy"),
    )


def agent_input(case_id: str, run_no: int = 1) -> AgentInput:
    return AgentInput(
        case_id=case_id,
        run_id=f"RUN-{case_id}-{run_no:04d}",
        run_no=run_no,
        agent=AgentName.CREDIT_RISK,
        correlation_id="corr-cr-1",
        policy_hash="a" * 64,
        budget=Budget(max_tokens=0, max_llm_calls=0, max_wall_s=120),
        attempt=1,
    )


def _sha(bundle: CaseBundle, doc_id: str) -> str:
    return next(d.sha256 for d in bundle.documents if d.doc_id == doc_id)


def _with_evidence(
    model: Any, bundle: CaseBundle, fields: tuple[str, ...], **update: object
) -> Any:
    """Copy `model` (validated again) with `update`, adding kind-F evidence for `fields` on the same document."""
    sha = _sha(bundle, model.doc_id)
    ev = dict(model.field_ev_ids)
    for row, name in enumerate(fields, start=50):
        ev.setdefault(name, make_ev_id(sha, "F", 1, row))
    data = {**model.model_dump(), **update, "field_ev_ids": ev}
    return type(model).model_validate(data)


def complete_identity_documents(bundle: CaseBundle) -> FakeReader:
    """TEST INPUT (see module docstring): the bundle's identity documents, completed the way the parsers will
    deliver them. Values are unchanged except the three named gaps (bureau kind and history, Udyam number)."""
    (application,) = bundle.loan_applications
    (bureau,) = bundle.bureau_reports
    (udyam,) = bundle.udyam_records
    (kyc,) = bundle.kyc_packs
    application = _with_evidence(
        application, bundle, ("applicant_name", "pan", "gstin", "date_of_commencement")
    )
    bureau = _with_evidence(
        bureau,
        bundle,
        (
            "history_months",
            "dpd30_12m_count",
            "dpd90_24m_count",
            "utilisation_bp",
            "enquiries_6m_count",
            "pan",
            "report_date",
        ),
        report_kind="COMMERCIAL",
        history_months=60,
    )
    udyam = _with_evidence(
        udyam, bundle, ("pan", "enterprise_class"), registration_number="UDYAM-MH-01-0000001"
    )
    return FakeReader(kyc=(kyc,), udyam=(udyam,), bureau=(bureau,), applications=(application,))


def _t_ev(bundle: CaseBundle, n: int) -> str:
    """A kind-T evidence id of this bundle (falls back to a well-formed synthetic id)."""
    t_ids = sorted(e.ev_id for e in bundle.evidence if e.kind == "T")
    return t_ids[n % len(t_ids)] if t_ids else make_ev_id("e" * 64, "T", 1, n)


def injected_metrics(
    bundle: CaseBundle, *, fraud_ran: bool = True, run_no: int = 1
) -> tuple[Metric, ...]:
    """TEST INPUT: what the real Cash-Flow and Fraud agents will write (values from the R4 strong profile)."""
    specs: list[tuple[str, int | Decimal, str, AgentName, Period]] = [
        ("ABB", 84_250_000, "PAISE", AgentName.CASH_FLOW, RANGE),
        ("BOUNCE_COUNT", 0, "COUNT", AgentName.CASH_FLOW, RANGE),
        ("CASH_DEPOSIT_SHARE", 1200, "BPS", AgentName.CASH_FLOW, RANGE),
        ("MONTHS_COVERED", 12, "MONTHS", AgentName.CASH_FLOW, RANGE),
        ("DSCR", Decimal("3.3333"), "RATIO", AgentName.CASH_FLOW, FY),
    ]
    if fraud_ran:
        specs.append(("BANK_TO_GST_RATIO", Decimal("0.9700"), "RATIO", AgentName.FRAUD, RANGE))
    return tuple(
        Metric(
            metric_id=f"TEST-MET-{bundle.case_id}-{code}"[:64],
            code=code,
            value=value,
            unit=unit,  # type: ignore[arg-type]
            formula_id=f"test.{code.lower()}",
            formula_version=1,
            input_ev_ids=(_t_ev(bundle, n),),
            period=period,
            status=MetricStatus.OK,
            agent=agent,
            run_no=run_no,
        )
        for n, (code, value, unit, agent, period) in enumerate(specs)
    )


def injected_fraud_finding(bundle: CaseBundle, severity: Severity, n: int = 1) -> Finding:
    """TEST INPUT: one OPEN circular-trading finding as the real Fraud agent will write it."""
    return Finding(
        finding_id=f"TEST-FND-{severity.value}-{n}",
        code="CIRCULAR_TRADING",
        severity=severity,
        basis=FactBasis.RISK_INDICATOR,
        agent=AgentName.FRAUD,
        run_no=1,
        summary="synthetic circular trading (test input)",
        params={
            "cycle_len": 3,
            "cycle_party_keys": "A>B>C",
            "cycle_total_paise": 100,
            "amount_spread_bp": 100,
            "elapsed_days": 10,
            "match_level": "EXACT",
        },
        ev_ids=(_t_ev(bundle, 10 + n),),
    )
