"""Tests for kernel.finance.amortisation: EMI_AMORT and MAX_PRINCIPAL_FOR_EMI (T-AMT-xx, P-AMT-xx).

Golden values are derived by hand in the comments (r = rate_bps / 120000 per month), independent
of the code. P-AMT-06 checks EMIs with a different algorithm: a month-by-month repayment schedule.
"""

from __future__ import annotations

from fractions import Fraction

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from saakshya.kernel.finance.amortisation import (
    MAX_RATE_BPS,
    MAX_TENURE_MONTHS,
    emi_amort,
    max_principal_for_emi,
)
from saakshya.kernel.finance.numeric import (
    MAX_PAISE,
    FinanceInputError,
    Inconclusive,
    InconclusiveReason,
)

pytestmark = pytest.mark.unit

R = InconclusiveReason
PROPS = settings(max_examples=300, deadline=None, database=None)

principals = st.integers(min_value=1, max_value=10**12)  # up to Rs 1,000 crore
rates = st.integers(min_value=0, max_value=MAX_RATE_BPS)
tenures = st.integers(min_value=1, max_value=MAX_TENURE_MONTHS)


# ------------------------------------------------------------------------------ EMI golden values


@pytest.mark.parametrize(
    ("principal", "rate", "tenure", "expected"),
    [
        # A1 zero rate: 1,200,000 / 12 = 100,000 exactly.
        (1_200_000, 0, 12, 100_000),
        # A2 zero rate: 1,000,000 / 3 = 333,333.33 -> up -> 333,334.
        (1_000_000, 0, 3, 333_334),
        # A3 one month at 12 %: r = 1200/120000 = 0.01; EMI = P (1 + r) = 1,200,000 * 1.01.
        (1_200_000, 1200, 1, 1_212_000),
        # A4 one month at 1 bp: r = 1/120000; P r = 1; EMI = 120,000 + 1 exactly.
        #    (50-digit Decimal returned 120,002 here: spike F1, E2b.)
        (120_000, 1, 1, 120_001),
        # A5 two months at 12 %: r = 0.01, g = 1.0201; r g / (g - 1) = 0.010201 / 0.0201
        #    = 10201 / 20100 = 0.5075124378...; * 1,000,000 = 507,512.4378 -> up -> 507,513.
        (1_000_000, 1200, 2, 507_513),
        # A6 three months at 12 %: g = 1.030301; r g / (g - 1) = 0.01030301 / 0.030301
        #    = 1030301 / 3030100 = 0.34002211148...; * 3,000,000 = 1,020,066.33 -> up -> 1,020,067.
        (3_000_000, 1200, 3, 1_020_067),
        # A7 Rs 1,00,000 at 12 % for 12 months: g = 1.01^12 = 1.12682503013...;
        #    EMI = 1000 * g / (g - 1) rupees = 8884.8788... rupees = 888,487.88 paise -> 888,488.
        #    (Matches the widely published EMI of Rs 8,884.88 before rounding up.)
        (10_000_000, 1200, 12, 888_488),
    ],
)
def test_t_amt_01_emi_golden_values(principal: int, rate: int, tenure: int, expected: int) -> None:
    assert emi_amort(principal, rate, tenure) == expected


def test_t_amt_02_emi_published_table_cross_check() -> None:
    # Rs 10,00,000 at 10.5 % for 60 months: published EMI tables give about Rs 21,494.
    # Hand estimate: r = 0.00875, g = 1.00875^60 = 1.6866 (via logs); EMI = 8750 * g / (g - 1)
    # = 21,493.9 rupees. A loose band only (hand precision is about one rupee).
    emi = emi_amort(100_000_000, 1050, 60)
    assert isinstance(emi, int)
    assert 2_149_300 <= emi <= 2_149_500


@pytest.mark.parametrize(
    ("principal", "rate", "tenure", "expected"),
    [
        (1, 0, 1, 1),  # one paise, one month, no interest
        (1, 0, 360, 1),  # 1/360 paise -> up -> 1
        (1, MAX_RATE_BPS, 1, 2),  # 1 * 1.05 = 1.05 -> up -> 2
        (1, 1, 360, 1),  # a tiny fraction of a paise -> up -> 1
        (1_000_000_000, 0, 360, 2_777_778),  # Rs 1 crore / 360 = 2,777,777.78 -> 2,777,778
        (MAX_PAISE, 0, 1, MAX_PAISE),  # the largest principal at zero rate is accepted
    ],
)
def test_t_amt_03_emi_boundaries(principal: int, rate: int, tenure: int, expected: int) -> None:
    assert emi_amort(principal, rate, tenure) == expected


@pytest.mark.parametrize(
    ("principal", "rate", "tenure", "reason", "detail"),
    [
        (0, 1200, 12, R.OUT_OF_RANGE, "principal_paise"),
        (-5, 1200, 12, R.NEGATIVE_INPUT, "principal_paise"),
        (MAX_PAISE + 1, 1200, 12, R.OUT_OF_RANGE, "principal_paise"),
        (None, 1200, 12, R.MISSING_INPUT, "principal_paise"),
        (100, -1, 12, R.NEGATIVE_INPUT, "rate_bps"),
        (100, MAX_RATE_BPS + 1, 12, R.OUT_OF_RANGE, "rate_bps"),
        (100, None, 12, R.MISSING_INPUT, "rate_bps"),
        (100, 1200, 0, R.OUT_OF_RANGE, "tenure_months"),
        (100, 1200, MAX_TENURE_MONTHS + 1, R.OUT_OF_RANGE, "tenure_months"),
        (100, 1200, -3, R.NEGATIVE_INPUT, "tenure_months"),
        (100, 1200, None, R.MISSING_INPUT, "tenure_months"),
        # MAX_PAISE at 60 % for one month: EMI = 1.05 * MAX_PAISE > MAX_PAISE.
        (MAX_PAISE, MAX_RATE_BPS, 1, R.OVERFLOW, "emi"),
    ],
)
def test_t_amt_04_emi_invalid_inputs_are_inconclusive(
    principal: int | None, rate: int | None, tenure: int | None, reason: R, detail: str
) -> None:
    assert emi_amort(principal, rate, tenure) == Inconclusive(reason, detail)


@pytest.mark.parametrize("bad", [True, 1.5, "100"])
def test_t_amt_05_wrong_types_are_programmer_errors(bad: object) -> None:
    with pytest.raises(FinanceInputError):
        emi_amort(bad, 1200, 12)  # type: ignore[arg-type]
    with pytest.raises(FinanceInputError):
        emi_amort(100, bad, 12)  # type: ignore[arg-type]
    with pytest.raises(FinanceInputError):
        max_principal_for_emi(100, 1200, bad)  # type: ignore[arg-type]


# ------------------------------------------------------------------------------ max principal


@pytest.mark.parametrize(
    ("capacity", "rate", "tenure", "expected"),
    [
        # M1 zero rate: 100,000 * 12.
        (100_000, 0, 12, 1_200_000),
        # M2 one month at 12 %: 1,212,000 / 1.01 = 1,200,000 exactly.
        (1_212_000, 1200, 1, 1_200_000),
        # M3 one month at 12 %: 1,000,000 / 1.01 = 990,099.0099 -> down -> 990,099.
        (1_000_000, 1200, 1, 990_099),
        # M4 two months at 12 %: P = E (g - 1) / (r g) = 507,513 * 20100 / 10201
        #    = 10,201,011,300 / 10201 = 1,000,001.1077 -> down -> 1,000,001.
        #    (So the EMI of A5, rounded up, can carry 1 paise more than the original 1,000,000.)
        (507_513, 1200, 2, 1_000_001),
        # M5 no capacity: nothing can be lent.
        (0, 1200, 12, 0),
    ],
)
def test_t_amt_06_max_principal_golden_values(
    capacity: int, rate: int, tenure: int, expected: int
) -> None:
    assert max_principal_for_emi(capacity, rate, tenure) == expected


@pytest.mark.parametrize(
    ("capacity", "rate", "tenure", "reason", "detail"),
    [
        (-1, 1200, 12, R.NEGATIVE_INPUT, "emi_capacity_paise"),
        (None, 1200, 12, R.MISSING_INPUT, "emi_capacity_paise"),
        (MAX_PAISE + 1, 1200, 12, R.OUT_OF_RANGE, "emi_capacity_paise"),
        (100, MAX_RATE_BPS + 1, 12, R.OUT_OF_RANGE, "rate_bps"),
        (100, 1200, 0, R.OUT_OF_RANGE, "tenure_months"),
        # MAX_PAISE a month for 2 months at zero rate: principal 2 * MAX_PAISE > MAX_PAISE.
        (MAX_PAISE, 0, 2, R.OVERFLOW, "principal"),
    ],
)
def test_t_amt_07_max_principal_invalid_inputs(
    capacity: int | None, rate: int | None, tenure: int | None, reason: R, detail: str
) -> None:
    assert max_principal_for_emi(capacity, rate, tenure) == Inconclusive(reason, detail)


# ------------------------------------------------------------------------------ properties


def _emi(principal: int, rate: int, tenure: int) -> int:
    value = emi_amort(principal, rate, tenure)
    assert isinstance(value, int), value
    return value


def _max_p(capacity: int, rate: int, tenure: int) -> int:
    value = max_principal_for_emi(capacity, rate, tenure)
    assert isinstance(value, int), value
    return value


@PROPS
@given(st.integers(min_value=1, max_value=10**11), rates, tenures)
def test_p_amt_01_offered_loan_never_exceeds_capacity_and_wastes_at_most_one_paise(
    capacity: int, rate: int, tenure: int
) -> None:
    principal = _max_p(capacity, rate, tenure)
    if principal >= 1:
        assert capacity - 1 <= _emi(principal, rate, tenure) <= capacity  # G2, G1


@PROPS
@given(principals, rates, tenures)
def test_p_amt_02_inverse_band(principal: int, rate: int, tenure: int) -> None:
    # G3: the principal that the rounded-up EMI can carry is at least P and less than P + n.
    recovered = _max_p(_emi(principal, rate, tenure), rate, tenure)
    assert principal <= recovered < principal + tenure


@PROPS
@given(principals, rates, tenures)
def test_p_amt_03_instalments_repay_at_least_the_principal(
    principal: int, rate: int, tenure: int
) -> None:
    assert _emi(principal, rate, tenure) * tenure >= principal  # G4


@PROPS
@given(principals, rates, tenures, st.integers(min_value=1, max_value=10**6))
def test_p_amt_04_emi_monotonic_in_principal_and_rate(
    principal: int, rate: int, tenure: int, step: int
) -> None:
    base = _emi(principal, rate, tenure)
    assert _emi(principal + step, rate, tenure) >= base
    assert _emi(principal, min(rate + step, MAX_RATE_BPS), tenure) >= base


@PROPS
@given(principals, rates, st.integers(min_value=1, max_value=MAX_TENURE_MONTHS - 1))
def test_p_amt_05_emi_does_not_rise_with_longer_tenure(
    principal: int, rate: int, tenure: int
) -> None:
    assert _emi(principal, rate, tenure + 1) <= _emi(principal, rate, tenure)


def _balance_after_schedule(principal: int, rate: int, tenure: int, instalment: int) -> Fraction:
    """Independent oracle: apply interest then the instalment, month by month, exactly."""
    monthly = Fraction(rate, 120_000)
    balance = Fraction(principal)
    for _ in range(tenure):
        balance = balance * (1 + monthly) - instalment
    return balance


@settings(max_examples=150, deadline=None, database=None)
@given(principals, rates, st.integers(min_value=1, max_value=48))
def test_p_amt_06_schedule_oracle_emi_is_the_smallest_paise_that_clears_the_loan(
    principal: int, rate: int, tenure: int
) -> None:
    emi = _emi(principal, rate, tenure)
    assert _balance_after_schedule(principal, rate, tenure, emi) <= 0
    assert _balance_after_schedule(principal, rate, tenure, emi - 1) > 0


def test_t_amt_08_schedule_oracle_on_long_tenure_examples() -> None:
    # The oracle is slow for long tenures, so 360 months is checked on a few fixed loans.
    for principal, rate in [(10_000_000, 1200), (5_000_000_000, 850), (123_457, 3599)]:
        emi = _emi(principal, rate, 360)
        assert _balance_after_schedule(principal, rate, 360, emi) <= 0
        assert _balance_after_schedule(principal, rate, 360, emi - 1) > 0
