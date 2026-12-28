"""benchmarks.accuracy.recalc_loan: an independent check of the loan calculations.

Owner: Sathwik. Written from the definitions in docs/architecture/finance/finance_design.md
(sections 1.2, 2.1, 2.2, 2.4, 2.4b, 2.5) and docs/architecture/structuring/planner_interface.md,
NOT from the kernel: this module imports nothing from `saakshya` at all (a test checks it), so a
shared mistake cannot make both sides agree. Exact rationals (`fractions.Fraction`) throughout; every
rounding is done here, once, as the definition says.

Where the method differs from the kernel on purpose, so that agreement means something:
- the annuity factor is the SUM of the discount factors, a = sum over k = 1..n of (1 + r)^-k, not the
  closed form (g - 1) / (r g). EMI = P / a rounded UP; the largest principal for an EMI is E a
  rounded DOWN (finance_design 2.1 and 2.2);
- the first-year interest and principal come from a month-by-month schedule written here (2.4b);
- a ratio is rounded half-even to 4 places by integer arithmetic on the exact fraction (1.2);
- the largest loan that keeps the minimum cover is found from its definition: the largest principal
  whose pro-forma DSCR, as stored, is at least the minimum. The kernel instead takes the route
  capacity -> largest principal for that EMI (2.5 then 2.2). The two are compared, not assumed equal.

Inputs are integers in paise, the rate in basis points a year (monthly rate = rate / 120000), the
tenure in months. Out-of-range inputs raise `ValueError`: this is a test oracle, not a service.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import Final

MONTHLY_RATE_DENOMINATOR: Final = 12 * 100 * 100  # 12 months, percent, basis points
RATIO_PLACES: Final = 4
MAX_RATE_BPS: Final = 6_000
MAX_TENURE_MONTHS: Final = 360
MONTHS_PER_YEAR: Final = 12


def _check(rate_bps: int, months: int) -> Fraction:
    if not 0 <= rate_bps <= MAX_RATE_BPS:
        raise ValueError("rate_bps out of range")
    if not 1 <= months <= MAX_TENURE_MONTHS:
        raise ValueError("months out of range")
    return Fraction(rate_bps, MONTHLY_RATE_DENOMINATOR)


def _ceil(value: Fraction) -> int:
    return -((-value.numerator) // value.denominator)


def _floor(value: Fraction) -> int:
    return value.numerator // value.denominator


def annuity_factor(rate_bps: int, months: int) -> Fraction:
    """Present value of 1 paid at the end of each of `months` months: the sum of (1 + r)^-k."""
    r = _check(rate_bps, months)
    discount = 1 / (1 + r)
    factor, term = Fraction(0), Fraction(1)
    for _ in range(months):
        term *= discount
        factor += term
    return factor


def emi(principal_paise: int, rate_bps: int, months: int) -> int:
    """The fixed monthly instalment that repays the principal over `months`, interest on the
    reducing balance, rounded UP to the paisa (finance_design 2.1)."""
    if principal_paise < 1:
        raise ValueError("principal must be at least one paisa")
    return _ceil(principal_paise / annuity_factor(rate_bps, months))


def max_principal(emi_paise: int, rate_bps: int, months: int) -> int:
    """The largest principal whose exact instalment fits `emi_paise`, rounded DOWN (2.2)."""
    if emi_paise < 0:
        raise ValueError("an instalment is never negative")
    return _floor(emi_paise * annuity_factor(rate_bps, months))


def balance_after(principal_paise: int, rate_bps: int, months: int, payment_paise: int) -> Fraction:
    """What is still owed after paying `payment_paise` at the end of every month for `months`
    months, interest charged on the balance each month (exact; negative means overpaid)."""
    r = _check(rate_bps, months)
    balance = Fraction(principal_paise)
    for _ in range(months):
        balance = balance * (1 + r) - payment_paise
    return balance


@dataclass(frozen=True, slots=True)
class FirstYear:
    """Interest and principal paid in the loan's first 12 months (its whole life if shorter)."""

    interest_paise: int
    principal_paise: int


def first_year_service(principal_paise: int, rate_bps: int, months: int) -> FirstYear:
    """Month by month at the instalment of `emi`; the last instalment pays only what is left.
    Each total is rounded UP to the paisa: debt service is never understated (2.4b)."""
    instalment = emi(principal_paise, rate_bps, months)
    r = Fraction(rate_bps, MONTHLY_RATE_DENOMINATOR)
    owed = Fraction(principal_paise)
    paid_interest = paid_principal = Fraction(0)
    for _ in range(min(MONTHS_PER_YEAR, months)):
        interest = owed * r
        principal_part = min(instalment - interest, owed)
        paid_interest += interest
        paid_principal += principal_part
        owed -= principal_part
    return FirstYear(_ceil(paid_interest), _ceil(paid_principal))


def ratio(value: Fraction) -> Decimal:
    """A ratio as stored: 4 decimal places, ties to the even last digit (finance_design 1.2)."""
    scaled = value * 10**RATIO_PLACES
    whole = _floor(scaled)
    rest = scaled - whole
    if rest > Fraction(1, 2) or (rest == Fraction(1, 2) and whole % 2 == 1):
        whole += 1
    return Decimal(whole).scaleb(-RATIO_PLACES)


def dscr(cfads_paise: int, debt_service_paise: int) -> Decimal | None:
    """CFADS over debt service, as stored. None when there is no debt service (never 0, never
    infinity: finance_design 2.4)."""
    if debt_service_paise < 0:
        raise ValueError("debt service is never negative")
    if debt_service_paise == 0:
        return None
    return ratio(Fraction(cfads_paise, debt_service_paise))


def dscr_from_statements(
    profit_after_tax_paise: int,
    depreciation_paise: int,
    finance_cost_paise: int,
    principal_repayment_paise: int,
) -> Decimal | None:
    """CFADS = profit after tax + depreciation + finance cost; debt service = finance cost +
    principal repayment (2.4)."""
    cfads = profit_after_tax_paise + depreciation_paise + finance_cost_paise
    return dscr(cfads, finance_cost_paise + principal_repayment_paise)


def proforma_dscr(
    profit_after_tax_paise: int,
    depreciation_paise: int,
    finance_cost_paise: int,
    principal_repayment_paise: int,
    loan_paise: int,
    rate_bps: int,
    months: int,
) -> Decimal | None:
    """The DSCR of the first year with the proposed loan (2.4b): CFADS does not change (the loan's
    interest is taken off profit and added back as finance cost); debt service grows by the
    loan's first-year interest and principal."""
    year = first_year_service(loan_paise, rate_bps, months)
    cfads = profit_after_tax_paise + depreciation_paise + finance_cost_paise
    service = (
        finance_cost_paise + principal_repayment_paise + year.interest_paise + year.principal_paise
    )
    return dscr(cfads, service)


def emi_capacity(cfads_paise: int, existing_debt_service_paise: int, min_dscr: str) -> int:
    """The largest extra monthly instalment that keeps CFADS / debt service at the minimum:
    (CFADS / min - existing) / 12, rounded DOWN, and 0 when nothing is left (2.5)."""
    minimum = Fraction(Decimal(min_dscr))
    if minimum <= 0:
        raise ValueError("the minimum cover must be above zero")
    yearly = Fraction(cfads_paise) / minimum - existing_debt_service_paise
    if yearly <= 0:
        return 0
    return _floor(yearly / MONTHS_PER_YEAR)


def largest_loan(
    cfads_paise: int,
    existing_debt_service_paise: int,
    min_dscr: str,
    rate_bps: int,
    months: int,
    *,
    finance_cost_paise: int = 0,
    upper_paise: int = 10**13,
) -> int:
    """The largest principal whose pro-forma DSCR, as stored, is at least `min_dscr`; 0 if not even
    one paisa can be lent. Found by halving, because the cover never rises as the loan grows."""
    if not 0 <= finance_cost_paise <= existing_debt_service_paise:
        raise ValueError("the finance cost is a part of the existing debt service")
    minimum = Decimal(min_dscr)
    profit = (
        cfads_paise - finance_cost_paise
    )  # depreciation folded into profit: CFADS is what counts
    repayment = existing_debt_service_paise - finance_cost_paise

    def keeps_cover(loan: int) -> bool:
        cover = proforma_dscr(profit, 0, finance_cost_paise, repayment, loan, rate_bps, months)
        return cover is not None and cover >= minimum

    if not keeps_cover(1):
        return 0
    low, high = 1, upper_paise
    if keeps_cover(high):
        return high
    while high - low > 1:  # keeps_cover(low) and not keeps_cover(high)
        middle = (low + high) // 2
        if keeps_cover(middle):
            low = middle
        else:
            high = middle
    return low
