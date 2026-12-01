"""kernel.finance.amortisation: EMI_AMORT and MAX_PRINCIPAL_FOR_EMI (version 1).

Owner: Sathwik
Allowed imports: the standard library (``fractions``) and ``kernel.finance.numeric``.
Status: IMPLEMENTED (Week 1, Wed 2 Dec 2026). Called by Saket's Structuring agent via FormulaPort.

Maths (reducing-balance loan, monthly instalments, annual rate in basis points)
    r   = rate_bps / 10000 / 12 = rate_bps / 120000          (monthly rate, exact rational)
    g   = (1 + r) ** n
    EMI = P * r * g / (g - 1)              if r > 0;   EMI = P / n   if r = 0
    P   = EMI * (g - 1) / (r * g)          if r > 0;   P   = EMI * n if r = 0

Exactness (spike F1): everything is computed in exact rational arithmetic (``fractions.Fraction``)
and rounded exactly ONCE, at the end. A 50-digit Decimal was wrong by one paise on 33 % of loans
whose true EMI is a whole number of paise, because the monthly rate itself had been rounded.

Rounding
- EMI rounds UP to the paise: the modelled payment is never understated.
- Maximum principal rounds DOWN to the paise: the offered amount never exceeds capacity.

Guarantees (derived in docs/architecture/finance/finance_design.md, tested in tests/finance)
- G1 ``emi_amort(max_principal_for_emi(E)) <= E``      (an offered loan never exceeds capacity)
- G2 ``emi_amort(max_principal_for_emi(E)) >= E - 1``  (and wastes at most one paise of it)
- G3 ``P <= max_principal_for_emi(emi_amort(P)) < P + n``
- G4 ``emi_amort(P) * n >= P``                         (instalments repay at least the principal)
(G1/G2 need ``max_principal_for_emi(E) >= 1``, since a principal of 0 has no EMI.)

Valid inputs (anything else returns ``Inconclusive``; a wrong type raises ``FinanceInputError``)
- principal: int paise 1..MAX_PAISE; EMI capacity: int paise 0..MAX_PAISE
- rate_bps: int 0..MAX_RATE_BPS (6000 = 60 % a year; higher is not a loan we model)
- tenure_months: int 1..MAX_TENURE_MONTHS (360)
- a result above MAX_PAISE is OVERFLOW
"""

from __future__ import annotations

from fractions import Fraction
from typing import Final

from saakshya.kernel.finance.numeric import (
    MAX_PAISE,
    Inconclusive,
    InconclusiveReason,
    ensure_int_in_range,
)

FORMULA_VERSION: Final = 1
MAX_RATE_BPS: Final = 6000
"""60 % a year. Higher rates return INCONCLUSIVE (OUT_OF_RANGE) instead of a number."""
MAX_TENURE_MONTHS: Final = 360
"""30 years. Longer tenures return INCONCLUSIVE (OUT_OF_RANGE)."""
_MONTHLY_RATE_DENOMINATOR: Final = 120_000  # 10000 bp per unit * 12 months


def _rate_and_tenure(
    rate_bps: int | None, tenure_months: int | None
) -> tuple[int, int] | Inconclusive:
    rate = ensure_int_in_range(rate_bps, "rate_bps", 0, MAX_RATE_BPS)
    if isinstance(rate, Inconclusive):
        return rate
    tenure = ensure_int_in_range(tenure_months, "tenure_months", 1, MAX_TENURE_MONTHS)
    if isinstance(tenure, Inconclusive):
        return tenure
    return rate, tenure


def _ceil(value: Fraction) -> int:
    return -(-value.numerator // value.denominator)


def _floor(value: Fraction) -> int:
    return value.numerator // value.denominator


def emi_amort(
    principal_paise: int | None, rate_bps: int | None, tenure_months: int | None
) -> int | Inconclusive:
    """Monthly instalment in paise, rounded UP, for a reducing-balance loan (EMI_AMORT v1).

    Example: Rs 1,00,000 at 12 % a year over 12 months -> 888488 paise (exact value
    888487.886... paise, rounded up). Returns Inconclusive for a missing, negative, zero or
    out-of-range input, or OVERFLOW when the EMI would exceed MAX_PAISE.
    """
    principal = ensure_int_in_range(principal_paise, "principal_paise", 1, MAX_PAISE)
    if isinstance(principal, Inconclusive):
        return principal
    checked = _rate_and_tenure(rate_bps, tenure_months)
    if isinstance(checked, Inconclusive):
        return checked
    rate, tenure = checked
    if rate == 0:
        emi = Fraction(principal, tenure)
    else:
        r = Fraction(rate, _MONTHLY_RATE_DENOMINATOR)
        growth = (1 + r) ** tenure
        emi = principal * r * growth / (growth - 1)
    result = _ceil(emi)
    if result > MAX_PAISE:
        return Inconclusive(InconclusiveReason.OVERFLOW, "emi")
    return result


def max_principal_for_emi(
    emi_capacity_paise: int | None, rate_bps: int | None, tenure_months: int | None
) -> int | Inconclusive:
    """Largest principal in paise, rounded DOWN, whose exact EMI fits the capacity (v1).

    Formula MAX_PRINCIPAL_FOR_EMI. A capacity of 0 gives principal 0 (a valid answer: nothing
    can be lent). Example: capacity 1,212,000 paise at 12 % for 1 month -> 1,200,000 paise.
    Returns Inconclusive for a missing, negative or out-of-range input, or OVERFLOW when the
    principal would exceed MAX_PAISE.
    """
    capacity = ensure_int_in_range(emi_capacity_paise, "emi_capacity_paise", 0, MAX_PAISE)
    if isinstance(capacity, Inconclusive):
        return capacity
    checked = _rate_and_tenure(rate_bps, tenure_months)
    if isinstance(checked, Inconclusive):
        return checked
    rate, tenure = checked
    if rate == 0:
        principal = Fraction(capacity * tenure)
    else:
        r = Fraction(rate, _MONTHLY_RATE_DENOMINATOR)
        growth = (1 + r) ** tenure
        principal = capacity * (growth - 1) / (r * growth)
    result = _floor(principal)
    if result > MAX_PAISE:
        return Inconclusive(InconclusiveReason.OVERFLOW, "principal")
    return result
