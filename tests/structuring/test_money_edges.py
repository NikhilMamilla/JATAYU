"""The loan calculation at its edges: no income, no debt, one paisa, and loans far beyond any real one. It answers with
exact whole paise or says that it can't tell. It never crashes and never offers more than was asked for."""

from __future__ import annotations

from fractions import Fraction

import pytest
from tests.structuring.planner_support import LAKH, PORT, capacity, emi, inputs, principal

from saakshya.agents.structuring.planner import plan
from saakshya.contracts.formulas import DscrReq, EmiAmortReq, SafeDivReq
from saakshya.kernel.finance.numeric import MAX_PAISE

pytestmark = pytest.mark.unit
CRORE = 100 * LAKH


@pytest.mark.parametrize("cfads", [0, -1, -500 * CRORE])
def test_a_business_without_income_gets_no_loan(cfads: int) -> None:
    result = plan(inputs(cfads_annual_paise=cfads), PORT)
    assert result.chosen is None and result.reasons == ("CAPACITY_NOT_POSITIVE",)


def test_a_share_of_zero_sales_is_unknown_and_not_zero() -> None:
    result = PORT.calc(SafeDivReq(numerator=5, denominator=0, places=4))
    assert result.status == "INCONCLUSIVE" and result.value_text is None


def test_dscr_without_any_debt_is_unknown_and_not_endless() -> None:
    result = PORT.calc(
        DscrReq(
            profit_after_tax_paise=LAKH,
            depreciation_paise=0,
            finance_cost_paise=0,
            principal_repayment_paise=0,
        )
    )
    assert result.status == "INCONCLUSIVE" and result.value_text is None


@pytest.mark.parametrize("asked", [5_000 * CRORE, 100_000 * CRORE, MAX_PAISE // 2])
def test_a_very_large_loan_is_exact_to_the_paisa(asked: int) -> None:
    x = inputs(
        requested_amount_paise=asked,
        policy_max_amount_paise=MAX_PAISE,
        cfads_annual_paise=MAX_PAISE,
        max_scenarios=3,
    )
    result = plan(x, PORT)
    if result.chosen is None:
        assert result.reasons  # it says why, it does not guess
        return
    best = result.chosen
    assert 0 < best.amount_paise <= asked
    # The instalment, worked out here with exact fractions.
    r, n = Fraction(best.rate_bps, 120_000), best.tenure_months
    growth = (1 + r) ** n
    exact = best.amount_paise * r * growth / (growth - 1)
    assert 0 <= best.emi_paise - exact < 1
    assert best.emi_paise <= capacity(x)


@pytest.mark.parametrize("amount", [1, 99, LAKH, 7_777_77, MAX_PAISE // 100])
@pytest.mark.parametrize("tenure", [1, 12, 60, 360])
def test_the_instalments_pay_the_loan_back(amount: int, tenure: int) -> None:
    """Also for 1 paisa and for a hundredth of the highest amount."""
    monthly = emi(amount, 1500, tenure)
    owed = Fraction(amount)
    for _ in range(tenure):
        owed = owed * (1 + Fraction(1500, 120_000)) - monthly
    assert owed <= 0
    assert principal(monthly, 1500, tenure) >= amount


def test_more_than_the_limit_is_refused() -> None:
    result = PORT.calc(EmiAmortReq(principal_paise=MAX_PAISE + 1, rate_bps=1500, tenure_months=12))
    assert result.status == "INCONCLUSIVE" and result.value_text is None


def test_the_highest_amount_survives_the_trip_to_the_screen() -> None:
    """A browser keeps whole numbers exact only up to 2**53."""
    assert MAX_PAISE < 2**53
