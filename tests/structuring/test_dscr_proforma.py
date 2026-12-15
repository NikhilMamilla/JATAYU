"""T-STR-10..: the named DSCR_PROFORMA helper. CFADS goes in the profit field and everything else
is zero; the existing debt service goes in the principal field; the proposed loan adds its first
year's interest and principal. Expected values are worked by hand."""

from __future__ import annotations

from fractions import Fraction

import pytest

from saakshya.agents.structuring.dscr_proforma import existing_dscr_request, proforma_dscr
from saakshya.kernel.finance.registry import KernelFormulaPort

pytestmark = pytest.mark.unit

FORMULAS = KernelFormulaPort()


def test_t_str_10_the_existing_request_puts_cfads_in_the_profit_field_and_zeros_elsewhere() -> None:
    req = existing_dscr_request(
        cfads_annual_paise=240_000_000, existing_debt_service_annual_paise=30_000_000
    )
    assert (
        req.profit_after_tax_paise,
        req.depreciation_paise,
        req.finance_cost_paise,
        req.principal_repayment_paise,
    ) == (240_000_000, 0, 0, 30_000_000)


def test_t_str_11_a_zero_rate_loan_adds_only_principal() -> None:
    # 120,000,000 over 12 months at 0 %: EMI 10,000,000, first year pays all 120,000,000 principal,
    # no interest. Debt service 120,000,000 against CFADS 240,000,000: DSCR 2.0000.
    result = proforma_dscr(
        FORMULAS,
        cfads_annual_paise=240_000_000,
        existing_debt_service_annual_paise=0,
        amount_paise=120_000_000,
        rate_bps=0,
        tenure_months=12,
    )
    assert (result.formula_id, result.status, result.value_text) == (
        "DSCR_PROFORMA",
        "OK",
        "2.0000",
    )


def test_t_str_12_existing_debt_service_stays_in_the_denominator() -> None:
    # Same loan, plus 120,000,000 of existing debt service: 240,000,000 / 240,000,000 = 1.0000.
    result = proforma_dscr(
        FORMULAS,
        cfads_annual_paise=240_000_000,
        existing_debt_service_annual_paise=120_000_000,
        amount_paise=120_000_000,
        rate_bps=0,
        tenure_months=12,
    )
    assert result.value_text == "1.0000"


def test_t_str_13_interest_is_added_to_the_denominator_not_taken_from_cfads() -> None:
    # 12,000,000 at 12 % (1200 bp) over 12 months: monthly rate 1 %. The first-year interest and
    # principal are worked here with exact fractions (EMI rounded up to whole paise, both totals
    # rounded up), independently of the kernel, and the DSCR is CFADS over their sum.
    principal, months, rate = 12_000_000, 12, Fraction(1, 100)
    growth = (1 + rate) ** months
    emi_exact = principal * rate * growth / (growth - 1)
    emi = _ceil(emi_exact)
    balance, interest_total, principal_total = Fraction(principal), Fraction(0), Fraction(0)
    for _ in range(months):
        interest = balance * rate
        paid = min(Fraction(emi), balance + interest)
        interest_total += interest
        principal_total += paid - interest
        balance -= paid - interest
    denominator = _ceil(interest_total) + _ceil(principal_total)
    result = proforma_dscr(
        FORMULAS,
        cfads_annual_paise=24_000_000,
        existing_debt_service_annual_paise=0,
        amount_paise=principal,
        rate_bps=1200,
        tenure_months=months,
    )
    assert result.status == "OK" and result.value_text is not None
    assert abs(Fraction(result.value_text) - Fraction(24_000_000, denominator)) <= Fraction(
        1, 10_000
    )


def _ceil(value: Fraction) -> int:
    return -(-value.numerator // value.denominator)


@pytest.mark.parametrize(
    ("amount", "tenure", "existing"),
    [(0, 12, 0), (-1, 12, 0), (1_000_000, 0, 0), (1_000_000, 12, -1)],
)
def test_t_str_14_unusable_inputs_give_inconclusive_never_an_exception(
    amount: int, tenure: int, existing: int
) -> None:
    result = proforma_dscr(
        FORMULAS,
        cfads_annual_paise=24_000_000,
        existing_debt_service_annual_paise=existing,
        amount_paise=amount,
        rate_bps=1200,
        tenure_months=tenure,
    )
    assert (result.formula_id, result.status, result.value_text) == (
        "DSCR_PROFORMA",
        "INCONCLUSIVE",
        None,
    )
    assert result.reason
