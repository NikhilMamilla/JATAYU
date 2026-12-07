"""Agent 3: Fraud, STUB against contracts v0.2.2 (CCR-003 section 14.2 item 4).

Owner: Sathwik
Allowed imports: contracts, kernel, ports
Status: STUB (``IS_STUB = True``; 2 Dec 2026, ratio added 6 Dec 2026 in W2-SW-04). No detector
runs yet and no finding is written: reconciliation findings, round-tripping and the cycle search
are W2-SW-05 to W2-SW-07 (recon_design.md). ``missing`` therefore always ends with AGENT_STUB and
the status is never ``ok``.

What it does already:
- writes the run's one RANGE ``BANK_TO_GST_RATIO`` (decision A6) from ``kernel.recon.gst_bank``
  over the applicant statement window, in whatever status the data gives (OK, PARTIAL,
  INCONCLUSIVE ``INSUFFICIENT_PERIOD`` without GST or an aligned month, INCONCLUSIVE
  ``ZERO_DENOMINATOR`` when the GST side is 0). Invariant (recon_design.md 8.1, "the ratio marks
  a finished Fraud run"): every completed run writes it, **last** in its batch, with a
  deterministic id; a failed run writes none. The bank side is raw business credits from
  ``kernel.finance.applicant`` (board 7.1 answer (2)), the same turnover as Cash-Flow's
  ``MONTHLY_TURNOVER``;
- no applicant bank statement -> no ratio (no window to give it a period), status
  ``inconclusive``, ``missing`` includes BANK_STATEMENT;
- no GST return -> ``missing`` includes GST_RETURN;
- statements that break the kernel's case-level rules -> ``failed`` with ``FINANCE_INPUT``; a
  metric that breaks the contract -> ``failed`` with ``METRIC_CONTRACT``; a write failure ->
  ``failed`` with ``STORE_WRITE`` (retryable: a replay writes the same id); a read failure ->
  ``failed`` with ``STUB_INTERNAL`` (retryable); a bug -> ``STUB_INTERNAL`` (not retryable).

``run`` never raises. ``ctx.llm`` is never used. Error messages carry an exception class name
only, never a narration, a name, an amount or exception text.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Final

from pydantic import ValidationError

from saakshya.contracts.agent_io import AgentContext, AgentError, AgentInput, AgentOutput
from saakshya.contracts.enums import AgentName, AgentStatus, MetricStatus
from saakshya.contracts.metrics import Metric
from saakshya.contracts.parsed import BankStatement, GstReturn
from saakshya.contracts.period import Period
from saakshya.contracts.ports import CaseReader
from saakshya.kernel.finance import contract_adapter
from saakshya.kernel.finance.applicant import applicant_bank
from saakshya.kernel.finance.numeric import FinanceInputError, Inconclusive
from saakshya.kernel.recon.gst_bank import (
    DEFAULT_TOLERANCE_BP,
    DEFAULT_UNIT_ANOMALY_BAND_BP,
    reconcile_gst_bank,
)

IS_STUB: Final = True
AGENT: Final = AgentName.FRAUD
FORMULA_VERSION: Final = 1
RATIO_CODE: Final = "BANK_TO_GST_RATIO"
MISSING_STATEMENT: Final = "BANK_STATEMENT"
MISSING_GST: Final = "GST_RETURN"
MISSING_STUB: Final = "AGENT_STUB"
ERROR_FINANCE_INPUT: Final = "FINANCE_INPUT"
ERROR_CONTRACT: Final = "METRIC_CONTRACT"
ERROR_WRITE: Final = "STORE_WRITE"
ERROR_INTERNAL: Final = "STUB_INTERNAL"
PROMOTER_ROLES: Final = frozenset({"DIRECTOR", "PROMOTER", "PARTNER", "PROPRIETOR"})
"""KYC related-person roles whose money in is promoter capital (same as the Cash-Flow agent)."""


@dataclass(frozen=True, slots=True)
class FraudConfig:
    """``config/app.yaml`` ``recon.*`` (pinned by T-FRA-10; agents get no config port yet)."""

    tolerance_bp: int = DEFAULT_TOLERANCE_BP
    unit_anomaly_band_bp: int = DEFAULT_UNIT_ANOMALY_BAND_BP


DEFAULT_CONFIG: Final = FraudConfig()


def metric_id(case_id: str, run_no: int, code: str, period: Period) -> str:
    """Deterministic id: a replay or a re-check round writes the same id (a store no-op)."""
    key = f"{case_id}|{run_no}|{code}|{period.label}|*|{code}|{FORMULA_VERSION}"
    return "MET-" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:40]


@dataclass(frozen=True, slots=True)
class CaseInputs:
    """Everything the agent reads from the case, read once before any calculation."""

    statements: tuple[BankStatement, ...]
    gst_returns: tuple[GstReturn, ...]
    promoter_keys: frozenset[str]


def read_inputs(case: CaseReader) -> CaseInputs:
    """Read the case through the port (a read failure is the store's, reported as such)."""
    return CaseInputs(
        statements=case.bank_statements(),
        gst_returns=case.gst_returns(),
        promoter_keys=frozenset(
            person.party_key
            for pack in case.kyc_packs()
            for person in pack.related_persons
            if person.role in PROMOTER_ROLES
        ),
    )


@dataclass(frozen=True, slots=True)
class Plan:
    """What one run will write. ``records`` come first; ``ratio`` is written after all of them
    (the invariant: its presence means the rest of the run is stored). The stub has no
    detector, so ``records`` is empty until W2-SW-05 to W2-SW-07."""

    records: tuple[Metric, ...]
    ratio: Metric | None
    missing: tuple[str, ...]

    @property
    def metrics(self) -> tuple[Metric, ...]:
        return (*self.records, *(() if self.ratio is None else (self.ratio,)))


def _ratio_metric(inputs: CaseInputs, case_id: str, run_no: int, cfg: FraudConfig) -> Metric | None:
    bank = applicant_bank(inputs.statements, inputs.promoter_keys)
    if bank is None:
        return None
    result = reconcile_gst_bank(
        bank.months,
        bank.coverage.full_months,
        inputs.gst_returns,
        bank.window,
        tolerance_bp=cfg.tolerance_bp,
        band_bp=cfg.unit_anomaly_band_bp,
    )
    ratio = result.ratio
    stored: Decimal | None
    if isinstance(ratio.value, Inconclusive):
        status, stored = MetricStatus.INCONCLUSIVE, None
        reason = contract_adapter.METRIC_REASON[ratio.value.reason]
    else:
        status = MetricStatus.PARTIAL if ratio.status == "PARTIAL" else MetricStatus.OK
        stored, reason = ratio.value, None
    return Metric(
        metric_id=metric_id(case_id, run_no, RATIO_CODE, ratio.period),
        code=RATIO_CODE,
        value=stored,
        unit="RATIO",
        formula_id=RATIO_CODE,
        formula_version=FORMULA_VERSION,
        input_ev_ids=tuple(dict.fromkeys((*ratio.ev_ids, *bank.doc_ev_ids))),
        period=ratio.period,
        status=status,
        inconclusive_reason=reason,
        agent=AGENT,
        run_no=run_no,
    )


def plan(inputs: CaseInputs, case_id: str, run_no: int, cfg: FraudConfig = DEFAULT_CONFIG) -> Plan:
    """Build the run's records in memory. Raises ``FinanceInputError`` on a case-level input
    violation and pydantic ``ValidationError`` on a metric that breaks the contract; writes
    nothing."""
    ratio = _ratio_metric(inputs, case_id, run_no, cfg)
    missing = tuple(
        name
        for name, absent in (
            (MISSING_STATEMENT, ratio is None),
            (MISSING_GST, not inputs.gst_returns),
            (MISSING_STUB, True),
        )
        if absent
    )
    return Plan(records=(), ratio=ratio, missing=missing)


def _error(code: str, exc: Exception, *, retryable: bool) -> AgentError:
    return AgentError(code=code, message=type(exc).__name__, retryable=retryable)


def run(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
    """``AgentFn`` for the Fraud agent (contracts.ports.AgentFn)."""
    started: datetime | None = None
    status = AgentStatus.FAILED
    metrics: tuple[Metric, ...] = ()
    missing: tuple[str, ...] = ()
    errors: tuple[AgentError, ...] = ()
    try:
        started = ctx.clock.now()  # inside the try: a failing clock must not make run raise
        inputs = read_inputs(ctx.case)
    except (
        Exception
    ) as exc:  # e.g. a store read failure: the Fraud stub must never raise; or the clock
        errors = (_error(ERROR_INTERNAL, exc, retryable=True),)
        return _output(ctx, inp, started, status, metrics, missing, errors)
    try:
        built = plan(inputs, inp.case_id, inp.run_no)
    except FinanceInputError as exc:
        errors = (_error(ERROR_FINANCE_INPUT, exc, retryable=False),)
    except ValidationError as exc:
        errors = (_error(ERROR_CONTRACT, exc, retryable=False),)
    except Exception as exc:  # a programmer error in the agent: never raised to the graph
        errors = (_error(ERROR_INTERNAL, exc, retryable=False),)
    else:
        try:
            for record in built.records:
                ctx.out.write_metric(record)
            if built.ratio is not None:  # last: the ratio marks a finished run
                ctx.out.write_metric(built.ratio)
        except Exception as exc:  # a replay rewrites the same ids, so a retry is safe
            errors = (_error(ERROR_WRITE, exc, retryable=True),)
        else:
            status, metrics, missing = AgentStatus.INCONCLUSIVE, built.metrics, built.missing
    return _output(ctx, inp, started, status, metrics, missing, errors)


def _output(
    ctx: AgentContext,
    inp: AgentInput,
    started: datetime | None,
    status: AgentStatus,
    metrics: tuple[Metric, ...],
    missing: tuple[str, ...],
    errors: tuple[AgentError, ...],
) -> AgentOutput:
    elapsed = 0
    if started is not None:
        try:
            elapsed = (ctx.clock.now() - started) // timedelta(milliseconds=1)
        except Exception:  # a clock failing at the end never hides the run's real outcome
            elapsed = 0
    return AgentOutput(
        case_id=inp.case_id,
        run_id=inp.run_id,
        agent=AGENT,
        status=status,
        metrics=metrics,
        missing=missing,
        errors=errors,
        duration_ms=max(0, elapsed),
    )
