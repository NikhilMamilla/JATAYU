"""kernel.finance.registry: the ``FormulaPort`` implementation and the formula catalogue.

Owner: Sathwik
Allowed imports: contracts, the standard library and ``kernel.finance.*``.
Status: DONE (2 Dec 2026) against contracts v0.2.2 (decisions A9, A18). ``calc(request)`` takes
the typed contract requests (``contracts.formulas``) and returns the contract ``FormulaResult``;
the local stand-in result type is gone.

Formulas (all version 1):
- ``EMI_AMORT``, ``MAX_PRINCIPAL_FOR_EMI``: ``kernel.finance.amortisation`` (exact ``Fraction``).
- ``DSCR``: ``(PAT + depreciation + finance cost) / (finance cost + principal repayment)``,
  4 dp half-even (finance_design.md 2.4). Debt service 0 gives INCONCLUSIVE
  ``ZERO_DENOMINATOR``, never 0 and never infinity. A negative result is a true value.
- ``DSCR_PROFORMA`` (decisions A18): the DSCR with the proposed loan's first-year service added.
  ``proforma_dscr_request`` builds the ``DscrReq`` Structuring sends through ``calc``;
  ``dscr_proforma`` computes it in one call and labels the result ``DSCR_PROFORMA``.
- ``DSCR_EMI_CAPACITY``: ``floor((CFADS / min_dscr - existing DS) / 12)``, floored at 0, exact
  rational maths (finance_design.md 2.5). ``min_dscr`` must be > 0 and <= 10.
- ``SAFE_DIV``: exact division quantised to ``places`` (0..20), half-even.
- ``BPS_TO_RATIO``: 1000 bp -> ``0.1000``.

Failure behaviour: a request that passes the contract validators never raises here. Every data
or range problem returns ``status="INCONCLUSIVE"``, ``value_text=None`` and a reason of the form
``REASON`` or ``REASON:argument``; never 0, never infinity. Money is integer paise by type: the
request fields are ``*_paise: int`` and the contract forbids extra fields, so a rupee amount
cannot be passed under another name, and a fractional amount is rejected by the contract.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from types import MappingProxyType
from typing import Final

from saakshya.contracts.formulas import (
    BpsToRatioReq,
    DscrEmiCapacityReq,
    DscrReq,
    EmiAmortReq,
    FormulaRequest,
    FormulaResult,
    FormulaResultUnit,
    MaxPrincipalReq,
    SafeDivReq,
)
from saakshya.kernel.finance.amortisation import (
    FORMULA_VERSION as AMORT_VERSION,
)
from saakshya.kernel.finance.amortisation import (
    emi_amort,
    max_principal_for_emi,
)
from saakshya.kernel.finance.numeric import (
    MAX_ABS_BPS,
    MAX_PAISE,
    MAX_PLACES,
    RATIO_PLACES,
    Inconclusive,
    InconclusiveReason,
    bps_to_ratio,
    quantize_ratio,
    safe_div,
)

FORMULA_VERSION: Final = 1
MAX_MIN_DSCR: Final = Fraction(10)
MONTHS_PER_YEAR: Final = 12
_MONTHLY_RATE_DENOMINATOR: Final = 120_000  # 10000 bp per unit * 12 months (as amortisation)


@dataclass(frozen=True, slots=True)
class FormulaSpec:
    """One catalogued formula: id, version and output unit."""

    formula_id: str
    version: int
    unit: FormulaResultUnit


FORMULAS: Final[Mapping[str, FormulaSpec]] = MappingProxyType(
    {
        spec.formula_id: spec
        for spec in (
            FormulaSpec("EMI_AMORT", AMORT_VERSION, "PAISE"),
            FormulaSpec("MAX_PRINCIPAL_FOR_EMI", AMORT_VERSION, "PAISE"),
            FormulaSpec("DSCR", FORMULA_VERSION, "RATIO"),
            FormulaSpec("DSCR_PROFORMA", FORMULA_VERSION, "RATIO"),
            FormulaSpec("DSCR_EMI_CAPACITY", FORMULA_VERSION, "PAISE"),
            FormulaSpec("SAFE_DIV", FORMULA_VERSION, "RATIO"),
            FormulaSpec("BPS_TO_RATIO", FORMULA_VERSION, "RATIO"),
        )
    }
)


def _result(formula_id: str, value: int | Decimal | Inconclusive) -> FormulaResult:
    spec = FORMULAS[formula_id]
    if isinstance(value, Inconclusive):
        reason = f"{value.reason.value}:{value.detail}" if value.detail else value.reason.value
        return FormulaResult(
            formula_id=formula_id,
            formula_version=spec.version,
            status="INCONCLUSIVE",
            value_text=None,
            unit=spec.unit,
            reason=reason,
        )
    return FormulaResult(
        formula_id=formula_id,
        formula_version=spec.version,
        status="OK",
        value_text=str(value),
        unit=spec.unit,
        reason=None,
    )


def _out_of_range(name: str) -> Inconclusive:
    return Inconclusive(InconclusiveReason.OUT_OF_RANGE, name)


# ------------------------------------------------------------------------------ DSCR family


def _dscr_value(req: DscrReq) -> Decimal | Inconclusive:
    cfads = req.profit_after_tax_paise + req.depreciation_paise + req.finance_cost_paise
    debt_service = req.finance_cost_paise + req.principal_repayment_paise
    if debt_service == 0:
        return Inconclusive(InconclusiveReason.ZERO_DENOMINATOR, "debt_service")
    if abs(cfads) > MAX_PAISE or debt_service > MAX_PAISE:
        return Inconclusive(InconclusiveReason.OVERFLOW, "dscr_inputs")
    quotient = safe_div(cfads, debt_service)
    if isinstance(quotient, Inconclusive):  # pragma: no cover - inputs bounded above
        return quotient
    return quantize_ratio(quotient, RATIO_PLACES)


def dscr_value(req: DscrReq) -> Decimal | Inconclusive:
    """``DSCR`` v1 as a value (finance_design.md 2.4), for the Cash-Flow agent's FY metric."""
    return _dscr_value(req)


@dataclass(frozen=True, slots=True)
class FirstYearService:
    """The proposed loan's payments in its first 12 months (or its whole tenure if shorter)."""

    interest_paise: int
    principal_paise: int


def first_year_service(loan: EmiAmortReq) -> FirstYearService | Inconclusive:
    """Exact first-year schedule of a reducing-balance loan paying ``EMI_AMORT`` each month.

    Interest is ``balance * monthly rate`` (exact); the last instalment of a loan shorter than a
    year pays only what is left. Both totals are rounded UP to whole paise, so the debt service
    is never understated. With rate 0 the interest is 0 and the principal is ``EMI * months``,
    capped at the principal.
    """
    emi = emi_amort(loan.principal_paise, loan.rate_bps, loan.tenure_months)
    if isinstance(emi, Inconclusive):
        return emi
    rate = Fraction(loan.rate_bps, _MONTHLY_RATE_DENOMINATOR)
    balance = Fraction(loan.principal_paise)
    interest_total = principal_total = Fraction(0)
    for _ in range(min(MONTHS_PER_YEAR, loan.tenure_months)):
        interest = balance * rate
        payment = min(Fraction(emi), balance + interest)
        interest_total += interest
        principal_total += payment - interest
        balance -= payment - interest
    return FirstYearService(_ceil(interest_total), _ceil(principal_total))


def _ceil(value: Fraction) -> int:
    return -(-value.numerator // value.denominator)


def proforma_dscr_request(existing: DscrReq, proposed: EmiAmortReq) -> DscrReq | Inconclusive:
    """The ``DscrReq`` for ``DSCR_PROFORMA``: the existing figures plus the proposed loan.

    The loan's first-year interest is added to ``finance_cost_paise`` and taken off
    ``profit_after_tax_paise`` (interest is paid out of profit), so CFADS is unchanged; its
    first-year principal is added to ``principal_repayment_paise``. Only debt service grows.
    """
    service = first_year_service(proposed)
    if isinstance(service, Inconclusive):
        return service
    return DscrReq(
        profit_after_tax_paise=existing.profit_after_tax_paise - service.interest_paise,
        depreciation_paise=existing.depreciation_paise,
        finance_cost_paise=existing.finance_cost_paise + service.interest_paise,
        principal_repayment_paise=existing.principal_repayment_paise + service.principal_paise,
    )


def dscr_proforma(existing: DscrReq, proposed: EmiAmortReq) -> FormulaResult:
    """``DSCR_PROFORMA`` in one call (decisions A18); same value as ``calc`` on the pro-forma
    request, labelled with its own formula id."""
    request = proforma_dscr_request(existing, proposed)
    if isinstance(request, Inconclusive):
        return _result("DSCR_PROFORMA", request)
    return _result("DSCR_PROFORMA", _dscr_value(request))


def _emi_capacity(req: DscrEmiCapacityReq) -> int | Inconclusive:
    if not req.min_dscr.is_finite():
        return Inconclusive(InconclusiveReason.NON_FINITE, "min_dscr")
    min_dscr = Fraction(req.min_dscr)
    if not 0 < min_dscr <= MAX_MIN_DSCR:
        return _out_of_range("min_dscr")
    if abs(req.cfads_annual_paise) > MAX_PAISE:
        return _out_of_range("cfads_annual_paise")
    if req.existing_debt_service_annual_paise > MAX_PAISE:
        return _out_of_range("existing_debt_service_annual_paise")
    annual = req.cfads_annual_paise / min_dscr - req.existing_debt_service_annual_paise
    if annual <= 0:
        return 0  # an honest "cannot borrow more", not an error
    monthly = annual / MONTHS_PER_YEAR
    return monthly.numerator // monthly.denominator


# ------------------------------------------------------------------------------ helpers


def _safe_div(req: SafeDivReq) -> Decimal | Inconclusive:
    if req.places > MAX_PLACES:
        return _out_of_range("places")
    quotient = safe_div(req.numerator, req.denominator)
    if isinstance(quotient, Inconclusive):
        return quotient
    return quantize_ratio(quotient, req.places)


def _bps_to_ratio(req: BpsToRatioReq) -> Decimal | Inconclusive:
    if abs(req.bps) > MAX_ABS_BPS:
        return _out_of_range("bps")
    return bps_to_ratio(req.bps)


# ------------------------------------------------------------------------------ the port


def calc(request: FormulaRequest) -> FormulaResult:
    """Evaluate one typed formula request (``contracts.ports.FormulaPort.calc``)."""
    value: int | Decimal | Inconclusive
    if isinstance(request, EmiAmortReq):
        # rate above MAX_RATE_BPS or tenure above MAX_TENURE_MONTHS -> OUT_OF_RANGE (amortisation)
        value = emi_amort(request.principal_paise, request.rate_bps, request.tenure_months)
    elif isinstance(request, MaxPrincipalReq):
        value = max_principal_for_emi(
            request.emi_capacity_paise, request.rate_bps, request.tenure_months
        )
    elif isinstance(request, DscrReq):
        value = _dscr_value(request)
    elif isinstance(request, DscrEmiCapacityReq):
        value = _emi_capacity(request)
    elif isinstance(request, SafeDivReq):
        value = _safe_div(request)
    else:
        value = _bps_to_ratio(request)
    return _result(request.formula_id, value)


class KernelFormulaPort:
    """``FormulaPort`` backed by ``kernel.finance``: what an ``AgentContext.formulas`` holds."""

    def calc(self, request: FormulaRequest) -> FormulaResult:
        return calc(request)
