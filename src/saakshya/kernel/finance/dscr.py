"""kernel.finance.dscr: the ``DSCR`` metric from financial statements and ``DSCR_BANK_PROXY``.

Owner: Sathwik
Allowed imports: contracts, the standard library and ``kernel.finance.*``.
Status: IMPLEMENTED (Week 2). ``DSCR`` v1 is finance_design.md 2.4 (the formula itself is
``registry.dscr_value``, unchanged since Week 1); ``DSCR_BANK_PROXY`` v1 is 2.6.

Which financial statements ``DSCR`` uses (design note 2.4, "latest full financial year"):
each statement belongs to the FY that contains its period's end. The latest FY with a
12-month statement wins; if no statement covers 12 months, the latest part-year statement is used
and the metric is PARTIAL (no annualisation). Two different statements for the chosen FY are a
conflict: the value is Inconclusive (MISSING_INPUT, ``conflicting_financial_statements``), never
first-wins.

Evidence: every used field's F evidence id goes into ``input_ev_ids``. A used field without an
evidence id is listed in ``missing_evidence_fields`` so the agent can report it; if none of the
used fields has an evidence id the value is Inconclusive (MISSING_INPUT, ``field_ev_ids``): a
CALCULATED metric without evidence is never written.

``DSCR_BANK_PROXY`` is always a proxy, under its own code, so it can never satisfy a policy rule
written for ``DSCR``.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Final, Literal

from saakshya.contracts.formulas import DscrReq
from saakshya.contracts.parsed import FinancialStatements
from saakshya.kernel.finance.cashflow import Flows
from saakshya.kernel.finance.emi import EmiOutflow
from saakshya.kernel.finance.numeric import (
    MAX_PAISE,
    FinanceInputError,
    Inconclusive,
    InconclusiveReason,
    quantize_ratio,
    safe_div,
)
from saakshya.kernel.finance.periods import (
    Period,
    fy_bounds,
    fy_period,
    fy_start_year,
    period_sort_key,
)
from saakshya.kernel.finance.registry import dscr_value

DSCR_VERSION: Final = 1
DSCR_BANK_PROXY_VERSION: Final = 1
FULL_YEAR_MONTHS: Final = 12
DSCR_FIELDS: Final = (
    "profit_after_tax_paise",
    "depreciation_paise",
    "finance_cost_paise",
    "current_maturities_ltd_paise",
)
"""The ``FinancialStatements`` fields ``DSCR`` v1 reads (2.4), in the order of the formula."""

MetricStatus = Literal["OK", "PARTIAL", "INCONCLUSIVE"]


@dataclass(frozen=True, slots=True)
class DscrMetric:
    """One FY ``DSCR`` (A9: exactly one per run)."""

    value: Decimal | Inconclusive
    status: MetricStatus
    period: Period
    input_ev_ids: tuple[str, ...]
    missing_evidence_fields: tuple[str, ...]


def _fy_of(statement: FinancialStatements) -> int:
    return fy_start_year(statement.period.end)


def _inconclusive(reason: InconclusiveReason, detail: str, period: Period) -> DscrMetric:
    return DscrMetric(Inconclusive(reason, detail), "INCONCLUSIVE", period, (), ())


def _choose(statements: Sequence[FinancialStatements]) -> tuple[FinancialStatements, ...]:
    """The statements of the latest FY with a 12-month statement, else of the latest FY."""
    full = [s for s in statements if s.months_in_period == FULL_YEAR_MONTHS]
    pool = full or list(statements)
    latest = max(_fy_of(s) for s in pool)
    chosen = {s.model_dump_json(): s for s in pool if _fy_of(s) == latest}
    return tuple(chosen[k] for k in sorted(chosen))


def fallback_fy_start(window_start: date, window_end: date) -> int:
    """The FY a ``DSCR`` without financial statements is written on (A9 needs exactly one).

    The latest FY that ended inside the bank statement window (the year a lender would ask the
    financial statements for); if no FY ended inside it, the FY of the window's start.
    """
    if window_start > window_end:
        raise FinanceInputError("window_start is after window_end")
    year = fy_start_year(window_end)
    if window_end < fy_bounds(year)[1]:
        year -= 1
    if fy_bounds(year)[1] < window_start:
        return fy_start_year(window_start)
    return year


def dscr_from_financials(
    statements: Iterable[FinancialStatements], fallback_fy_start: int | None
) -> DscrMetric | None:
    """``DSCR`` for the latest full FY (module docstring), or None when there is nothing to anchor.

    No financial statements: Inconclusive (NO_FINANCIALS) on the FY starting in
    ``fallback_fy_start`` (the agent passes the latest FY that ended inside the bank statement
    window, or the FY of the window's start if none ended); if that is None too, None (nothing
    is written). ``current_maturities_ltd_paise`` missing: Inconclusive (MISSING_INPUT), never a
    guessed 0. Debt service 0: Inconclusive (ZERO_DENOMINATOR) from the formula.
    """
    items = tuple(statements)
    if not items:
        if fallback_fy_start is None:
            return None
        return _inconclusive(
            InconclusiveReason.NO_FINANCIALS, "financial_statements", fy_period(fallback_fy_start)
        )
    chosen = _choose(items)
    period = fy_period(_fy_of(chosen[0]))
    if len(chosen) > 1:
        return _inconclusive(
            InconclusiveReason.MISSING_INPUT, "conflicting_financial_statements", period
        )
    (fs,) = chosen
    if fs.current_maturities_ltd_paise is None:
        return _inconclusive(
            InconclusiveReason.MISSING_INPUT, "current_maturities_ltd_paise", period
        )
    ev_ids = tuple(sorted({fs.field_ev_ids[f] for f in DSCR_FIELDS if f in fs.field_ev_ids}))
    missing = tuple(f for f in DSCR_FIELDS if f not in fs.field_ev_ids)
    if not ev_ids:
        return _inconclusive(InconclusiveReason.MISSING_INPUT, "field_ev_ids", period)
    value = dscr_value(
        DscrReq(
            profit_after_tax_paise=fs.profit_after_tax_paise,
            depreciation_paise=fs.depreciation_paise,
            finance_cost_paise=fs.finance_cost_paise,
            principal_repayment_paise=fs.current_maturities_ltd_paise,
        )
    )
    if isinstance(value, Inconclusive):
        return DscrMetric(value, "INCONCLUSIVE", period, (), missing)
    status: MetricStatus = "OK" if fs.months_in_period == FULL_YEAR_MONTHS else "PARTIAL"
    return DscrMetric(value, status, period, ev_ids, missing)


@dataclass(frozen=True, slots=True)
class BankProxy:
    """``DSCR_BANK_PROXY`` over the full months covered (design note 2.6)."""

    value: Decimal | Inconclusive
    months: tuple[Period, ...]
    input_ev_ids: tuple[str, ...]


def dscr_bank_proxy(
    flows: Iterable[Flows], emi: EmiOutflow, full_months: Iterable[Period]
) -> BankProxy:
    """``(business credits - (debits - EMI debits)) / EMI debits`` over the full months, 4 dp.

    ``flows`` are ``monthly_flows`` and ``emi`` is ``emi_outflow`` over the same full months.
    No full month -> Inconclusive (INSUFFICIENT_PERIOD); no EMI detected -> Inconclusive
    (ZERO_DENOMINATOR), never infinity or 0. The RANGE status (OK or PARTIAL) is the agent's,
    from ``cashflow.coverage_status``.
    """
    months = tuple(sorted(set(full_months), key=period_sort_key))
    if not months:
        return BankProxy(Inconclusive(InconclusiveReason.INSUFFICIENT_PERIOD, "months"), (), ())
    labels = {m.label for m in months}
    used = [f for f in flows if f.period.label in labels]
    emi_months = {m.period.label: m for m in emi.monthly}
    if len(used) != len(months) or not labels <= set(emi_months):
        raise FinanceInputError("flows and emi must cover every full month")
    business = sum(f.turnover for f in used)
    debits = sum(f.total_outflow for f in used)
    emi_total = sum(emi_months[label].emi_paise for label in sorted(labels))
    if max(business, debits) > MAX_PAISE:
        return BankProxy(Inconclusive(InconclusiveReason.OVERFLOW, "dscr_bank_proxy"), months, ())
    quotient = safe_div(business - (debits - emi_total), emi_total)
    if isinstance(quotient, Inconclusive):
        return BankProxy(quotient, months, ())
    value = quantize_ratio(quotient)
    ev_ids = tuple(e for f in used for e in (*f.business_ev_ids, *f.debit_ev_ids))
    return BankProxy(value, months, ev_ids)
