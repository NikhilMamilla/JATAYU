"""T-RLN-01..: the independent loan calculations (benchmarks/accuracy/recalc_loan.py) against the
written definitions and against the kernel. The kernel is imported here, in the test, never in the
module under test: a shared mistake cannot make both sides agree."""

from __future__ import annotations

import ast
from decimal import Decimal
from pathlib import Path

import pytest
from benchmarks.accuracy import recalc_loan as rl
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from saakshya.contracts.formulas import DscrEmiCapacityReq, DscrReq, EmiAmortReq
from saakshya.kernel.finance import registry
from saakshya.kernel.finance.amortisation import emi_amort, max_principal_for_emi

pytestmark = pytest.mark.unit

LAKH = 100_000 * 100  # paise
SETTINGS = settings(max_examples=2_000, deadline=None, suppress_health_check=[HealthCheck.too_slow])

rates = st.integers(min_value=0, max_value=6_000)
tenures = st.integers(min_value=1, max_value=360)
principals = st.integers(min_value=1, max_value=50 * LAKH * 100)  # up to Rs 50 crore
money = st.integers(min_value=-(10**12), max_value=10**12)
non_negative = st.integers(min_value=0, max_value=10**12)
min_dscrs = st.sampled_from(["1.00", "1.10", "1.20", "1.25", "1.3333", "1.50", "2.00", "0.75"])


def kernel_dscr(pat: int, dep: int, fin: int, rep: int) -> Decimal | None:
    value = registry.dscr_value(
        DscrReq(
            profit_after_tax_paise=pat,
            depreciation_paise=dep,
            finance_cost_paise=fin,
            principal_repayment_paise=rep,
        )
    )
    return value if isinstance(value, Decimal) else None


def kernel_proforma(
    pat: int, dep: int, fin: int, rep: int, p: int, rate: int, n: int
) -> str | None:
    existing = DscrReq(
        profit_after_tax_paise=pat,
        depreciation_paise=dep,
        finance_cost_paise=fin,
        principal_repayment_paise=rep,
    )
    result = registry.dscr_proforma(
        existing, EmiAmortReq(principal_paise=p, rate_bps=rate, tenure_months=n)
    )
    return result.value_text if result.status == "OK" else None


def kernel_capacity(cfads: int, existing: int, min_dscr: str) -> int:
    result = registry.calc(
        DscrEmiCapacityReq(
            cfads_annual_paise=cfads,
            existing_debt_service_annual_paise=existing,
            min_dscr=Decimal(min_dscr),
        )
    )
    assert result.status == "OK" and result.value_text is not None
    return int(result.value_text)


# ------------------------------------------------------------------- worked examples of the design


def test_t_rln_01_emi_worked_examples_of_finance_design_2_1() -> None:
    assert rl.emi(1 * LAKH, 1_200, 12) == 888_488
    assert rl.emi(1_000_000, 1_200, 2) == 507_513


def test_t_rln_02_max_principal_worked_example_of_2_2() -> None:
    assert rl.max_principal(1_212_000, 1_200, 1) == 1_200_000


def test_t_rln_03_dscr_worked_examples_of_2_4() -> None:
    assert rl.dscr_from_statements(12 * LAKH, 3 * LAKH, 5 * LAKH, 10 * LAKH) == Decimal("1.3333")
    assert rl.dscr_from_statements(-8 * LAKH, 3 * LAKH, 5 * LAKH, 10 * LAKH) == Decimal("0.0000")
    assert rl.dscr_from_statements(-10 * LAKH, 3 * LAKH, 5 * LAKH, 10 * LAKH) == Decimal("-0.1333")


def test_t_rln_04_proforma_worked_examples_of_2_4b() -> None:
    rupee = 100
    assert rl.proforma_dscr(10_000 * rupee, 0, 0, 0, 12_000 * rupee, 0, 24) == Decimal("1.6667")
    assert rl.proforma_dscr(24_240 * rupee, 0, 0, 0, 12_000 * rupee, 1_200, 1) == Decimal("2.0000")
    assert rl.proforma_dscr(
        12 * LAKH, 3 * LAKH, 5 * LAKH, 10 * LAKH, 12_000 * rupee, 1_200, 1
    ) == Decimal("1.3226")
    year = rl.first_year_service(1 * LAKH, 1_200, 12)
    assert (year.principal_paise, year.interest_paise) == (1 * LAKH, 661_855)


def test_t_rln_05_capacity_worked_example_of_2_5() -> None:
    assert rl.emi_capacity(20 * LAKH, 15 * LAKH, "1.25") == 833_333


def test_t_rln_06_the_module_never_imports_the_kernel_or_an_agent() -> None:
    tree = ast.parse(Path(rl.__file__).read_text(encoding="utf-8"))
    imported = {
        node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
    } | {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    assert not any(name.startswith("saakshya.kernel") for name in imported)
    assert not any(name.startswith("saakshya.agents") for name in imported)
    assert not any(name.startswith("saakshya") for name in imported)  # not even contracts


# ----------------------------------------------------------------- 2,000 generated inputs each


@SETTINGS
@given(principals, rates, tenures)
def test_t_rln_07_emi_equals_the_kernel(p: int, rate: int, n: int) -> None:
    assert rl.emi(p, rate, n) == emi_amort(p, rate, n)


@SETTINGS
@given(st.integers(min_value=0, max_value=10**10), rates, tenures)
def test_t_rln_08_max_principal_equals_the_kernel(capacity: int, rate: int, n: int) -> None:
    assert rl.max_principal(capacity, rate, n) == max_principal_for_emi(capacity, rate, n)


@SETTINGS
@given(money, non_negative, non_negative, non_negative)
def test_t_rln_09_dscr_equals_the_kernel(pat: int, dep: int, fin: int, rep: int) -> None:
    assert rl.dscr_from_statements(pat, dep, fin, rep) == kernel_dscr(pat, dep, fin, rep)


@SETTINGS
@given(money, non_negative, non_negative, non_negative, principals, rates, tenures)
def test_t_rln_10_proforma_dscr_and_year_one_service_equal_the_kernel(
    pat: int, dep: int, fin: int, rep: int, p: int, rate: int, n: int
) -> None:
    mine = rl.proforma_dscr(pat, dep, fin, rep, p, rate, n)
    theirs = kernel_proforma(pat, dep, fin, rep, p, rate, n)
    assert (None if mine is None else str(mine)) == theirs
    service = registry.first_year_service(
        EmiAmortReq(principal_paise=p, rate_bps=rate, tenure_months=n)
    )
    year = rl.first_year_service(p, rate, n)
    assert isinstance(service, registry.FirstYearService)
    assert (year.interest_paise, year.principal_paise) == (
        service.interest_paise,
        service.principal_paise,
    )


@SETTINGS
@given(money, non_negative, min_dscrs)
def test_t_rln_11_emi_capacity_equals_the_kernel(cfads: int, existing: int, min_dscr: str) -> None:
    assert rl.emi_capacity(cfads, existing, min_dscr) == kernel_capacity(cfads, existing, min_dscr)


# ----------------------------------------------------------------------------- named edges

EDGE_LOANS = [
    (10_000 * 100, 0, 12),  # Rs 10,000, zero rate
    (10_000 * 100, 1_200, 1),  # one month
    (10_000 * 100, 1_800, 120),  # 120 months
    (50 * LAKH, 0, 1),
    (50 * LAKH, 2_200, 120),
    (50 * LAKH, 1_100, 36),
    (1, 6_000, 360),  # one paisa, the highest rate, the longest tenure
]


@pytest.mark.parametrize(("p", "rate", "n"), EDGE_LOANS)
def test_t_rln_12_named_loans_equal_the_kernel_and_their_schedule_clears(
    p: int, rate: int, n: int
) -> None:
    emi = rl.emi(p, rate, n)
    assert emi == emi_amort(p, rate, n)
    assert rl.balance_after(p, rate, n, emi) <= 0  # the instalment repays the loan
    if emi > 1:
        assert rl.balance_after(p, rate, n, emi - 1) > 0  # one paisa less does not
    theirs = max_principal_for_emi(emi, rate, n)
    assert isinstance(theirs, int)
    assert rl.max_principal(emi, rate, n) == theirs >= p


def test_t_rln_13_zero_debt_service_has_no_dscr_on_either_side() -> None:
    assert rl.dscr_from_statements(5 * LAKH, 0, 0, 0) is None
    assert kernel_dscr(5 * LAKH, 0, 0, 0) is None


def test_t_rln_14_negative_cash_flow_gives_a_negative_dscr_and_no_capacity() -> None:
    assert rl.dscr_from_statements(-30 * LAKH, 1 * LAKH, 2 * LAKH, 3 * LAKH) == kernel_dscr(
        -30 * LAKH, 1 * LAKH, 2 * LAKH, 3 * LAKH
    )
    assert rl.emi_capacity(-1, 0, "1.25") == kernel_capacity(-1, 0, "1.25") == 0
    assert rl.largest_loan(-1, 0, "1.25", 1_100, 36) == 0


@pytest.mark.parametrize("delta", [-1, 0, 1])
def test_t_rln_15_cover_exactly_at_the_limit_and_one_paisa_either_side(delta: int) -> None:
    # CFADS / 1.25 - DS = 12 x 100,000 exactly when CFADS = 1.25 x (DS + 1,200,000)
    existing = 3 * LAKH
    cfads = (existing + 1_200_000) * 5 // 4 + delta
    mine, theirs = (
        rl.emi_capacity(cfads, existing, "1.25"),
        kernel_capacity(cfads, existing, "1.25"),
    )
    assert mine == theirs == (100_000 if delta >= 0 else 99_999)
    # DSCR exactly at 1.25, and one paisa either side of the debt service: the stored 4 dp value
    # is 1.2500 in all three (1.249996875 and 1.250003125 round to it), on both sides
    mine_dscr = rl.dscr(5 * LAKH, 4 * LAKH + delta)
    assert mine_dscr == kernel_dscr(5 * LAKH, 0, 0, 4 * LAKH + delta) == Decimal("1.2500")
    # with a small enough debt service one paisa does move the stored value: 5 / 4 = 1.25 exactly,
    # 5 / 3.99... and 5 / 4.01... are 1.2531 and 1.2469
    assert rl.dscr(500, 400 + delta) == kernel_dscr(500, 0, 0, 400 + delta)
    assert (
        rl.dscr(500, 400 + delta)
        == {-1: Decimal("1.2531"), 0: Decimal("1.2500"), 1: Decimal("1.2469")}[delta]
    )


# ------------------------------------------------------------- the largest loan keeps the cover


@settings(max_examples=300, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    st.integers(min_value=1 * LAKH, max_value=500 * LAKH),
    st.integers(min_value=0, max_value=200 * LAKH),
    st.integers(min_value=0, max_value=100 * LAKH),
    st.sampled_from([1_100, 1_300, 1_500, 1_800, 2_200]),
    st.sampled_from([12, 24, 36, 48, 60]),
)
def test_t_rln_16_the_kernel_route_never_lends_more_than_the_cover_allows(
    cfads: int, existing: int, finance_cost: int, rate: int, n: int
) -> None:
    """Structuring's route (capacity, then the largest principal for it) against the definition:
    the largest principal whose pro-forma DSCR, as stored, is at least the minimum."""
    finance_cost = min(finance_cost, existing)
    capacity = kernel_capacity(cfads, existing, "1.25")
    largest = rl.largest_loan(cfads, existing, "1.25", rate, n, finance_cost_paise=finance_cost)
    if capacity == 0:
        assert largest >= 0
        return
    offered = max_principal_for_emi(capacity, rate, n)
    assert isinstance(offered, int)
    assert offered <= largest
    if offered > 0:
        pat = cfads - finance_cost  # depreciation 0: CFADS = PAT + finance cost
        cover = rl.proforma_dscr(pat, 0, finance_cost, existing - finance_cost, offered, rate, n)
        assert cover is not None and cover >= Decimal("1.25")
