"""Tests for kernel.finance.dscr (T-DSCR-04..06, -09..-13, T-PROXY-xx, P-PROXY-01).

Golden values are the worked examples of finance_design.md 2.4 and 2.6 (rupees x 100).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from fractions import Fraction
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from saakshya.contracts.parsed import FinancialStatements
from saakshya.contracts.transactions import Transaction
from saakshya.kernel.finance.cashflow import Flows, classify_credits, monthly_flows
from saakshya.kernel.finance.dscr import (
    DSCR_FIELDS,
    dscr_bank_proxy,
    dscr_from_financials,
    fallback_fy_start,
)
from saakshya.kernel.finance.emi import EmiOutflow, MonthEmi, detect_emi_series, emi_outflow
from saakshya.kernel.finance.numeric import (
    MAX_PAISE,
    FinanceInputError,
    Inconclusive,
    InconclusiveReason,
)
from saakshya.kernel.finance.periods import (
    coverage_of,
    fy_period,
    month_period,
    range_period,
)

pytestmark = pytest.mark.unit

RS = 100
LAKH = 100_000 * RS
ACCT = "a" * 64
FIELD_EV = {f: f"ev:BBBBBB:F:p001:r{n:03d}" for n, f in enumerate(DSCR_FIELDS, start=1)}


def fs(**overrides: Any) -> FinancialStatements:
    fields: dict[str, Any] = {
        "period": fy_period(2025),
        "months_in_period": 12,
        "audited": True,
        "revenue_from_operations_paise": 100 * LAKH,
        "profit_after_tax_paise": 12 * LAKH,
        "depreciation_paise": 3 * LAKH,
        "finance_cost_paise": 5 * LAKH,
        "current_maturities_ltd_paise": 10 * LAKH,
        "field_ev_ids": dict(FIELD_EV),
    }
    fields.update(overrides)
    return FinancialStatements.model_validate(fields)


# ------------------------------------------------------------------------------ DSCR (FY)


def test_t_dscr_04_full_year_statement_gives_the_worked_example() -> None:
    result = dscr_from_financials([fs()], fallback_fy_start=None)
    assert result is not None
    assert result.value == Decimal("1.3333")
    assert result.status == "OK"
    assert result.period == fy_period(2025)
    assert result.input_ev_ids == tuple(sorted(FIELD_EV.values()))
    assert result.missing_evidence_fields == ()


def test_t_dscr_05_no_financials() -> None:
    result = dscr_from_financials([], fallback_fy_start=2024)
    assert result is not None
    assert result.value == Inconclusive(InconclusiveReason.NO_FINANCIALS, "financial_statements")
    assert result.status == "INCONCLUSIVE"
    assert result.period == fy_period(2024)
    assert result.input_ev_ids == ()
    assert dscr_from_financials([], fallback_fy_start=None) is None


def test_t_dscr_06_part_year_is_partial_and_not_annualised() -> None:
    half = fs(period=range_period(date(2025, 4, 1), date(2025, 9, 30)), months_in_period=6)
    result = dscr_from_financials([half], fallback_fy_start=None)
    assert result is not None
    assert result.value == Decimal("1.3333")  # same inputs, no scaling to 12 months
    assert result.status == "PARTIAL"
    assert result.period == fy_period(2025)


def test_t_dscr_09_missing_principal_is_never_a_guessed_zero() -> None:
    result = dscr_from_financials([fs(current_maturities_ltd_paise=None)], None)
    assert result is not None
    assert result.value == Inconclusive(
        InconclusiveReason.MISSING_INPUT, "current_maturities_ltd_paise"
    )


def test_t_dscr_10_evidence_per_field() -> None:
    partial_ev = {k: v for k, v in FIELD_EV.items() if k != "current_maturities_ltd_paise"}
    result = dscr_from_financials([fs(field_ev_ids=partial_ev)], None)
    assert result is not None
    assert result.value == Decimal("1.3333")
    assert result.input_ev_ids == tuple(sorted(partial_ev.values()))
    assert result.missing_evidence_fields == ("current_maturities_ltd_paise",)
    # no evidence at all: never a CALCULATED value without inputs
    bare = dscr_from_financials([fs(field_ev_ids={})], None)
    assert bare is not None
    assert bare.value == Inconclusive(InconclusiveReason.MISSING_INPUT, "field_ev_ids")
    assert bare.status == "INCONCLUSIVE"


def test_t_dscr_11_choice_of_statement() -> None:
    older_full = fs(period=fy_period(2024), profit_after_tax_paise=-8 * LAKH)
    newer_part = fs(period=range_period(date(2025, 4, 1), date(2025, 9, 30)), months_in_period=6)
    result = dscr_from_financials([newer_part, older_full], None)
    assert result is not None
    assert (result.period, result.value) == (fy_period(2024), Decimal("0.0000"))  # T-DSCR-02
    # the same statement twice is one statement
    same = dscr_from_financials([fs(), fs()], None)
    assert same is not None and same.value == Decimal("1.3333")
    # two different statements for one FY: conflict, never first-wins
    clash = dscr_from_financials([fs(), fs(profit_after_tax_paise=-10 * LAKH)], None)
    assert clash is not None
    assert clash.value == Inconclusive(
        InconclusiveReason.MISSING_INPUT, "conflicting_financial_statements"
    )
    assert clash.period == fy_period(2025)


def test_t_dscr_12_no_debt_service_is_inconclusive_never_infinite() -> None:
    debt_free = fs(finance_cost_paise=0, current_maturities_ltd_paise=0)
    result = dscr_from_financials([debt_free], None)
    assert result is not None
    assert result.value == Inconclusive(InconclusiveReason.ZERO_DENOMINATOR, "debt_service")
    assert result.status == "INCONCLUSIVE"


def test_t_dscr_13_negative_cash_profit_is_a_true_number() -> None:
    result = dscr_from_financials([fs(profit_after_tax_paise=-10 * LAKH)], None)
    assert result is not None
    assert result.value == Decimal("-0.1333")  # T-DSCR-03
    assert result.status == "OK"


@settings(max_examples=80, deadline=None)
@given(
    st.integers(min_value=-(10**12), max_value=10**12),
    st.integers(min_value=0, max_value=10**12),
    st.integers(min_value=0, max_value=10**12),
    st.integers(min_value=0, max_value=10**12),
    st.sampled_from([12, 12, 12, 6, 11]),  # mostly full years, so the formula branch is exercised
    st.booleans(),
)
def test_p_dscr_01_matches_the_formula_by_hand(
    pat: int, dep: int, fin: int, principal: int, months: int, older_first: bool
) -> None:
    # W2-SW-02 acceptance: a property test for the FY DSCR. Expected value by hand: exact
    # fraction, 4 dp, ties to even (Python's round on a Fraction is half-even).
    latest = fs(
        profit_after_tax_paise=pat,
        depreciation_paise=dep,
        finance_cost_paise=fin,
        current_maturities_ltd_paise=principal,
        months_in_period=months,
    )
    older = fs(period=fy_period(2024), profit_after_tax_paise=pat - 1)
    statements = [older, latest] if older_first else [latest, older]
    result = dscr_from_financials(statements, fallback_fy_start=None)
    assert result is not None
    if months < 12:  # a full older year beats a part year (2.4, "latest full financial year")
        assert result.period == fy_period(2024)
        return
    assert result.period == fy_period(2025)
    debt_service = fin + principal
    if debt_service == 0:
        assert result.value == Inconclusive(InconclusiveReason.ZERO_DENOMINATOR, "debt_service")
        assert result.status == "INCONCLUSIVE"
        return
    scaled = round(Fraction((pat + dep + fin) * 10_000, debt_service))
    assert result.value == Decimal(scaled).scaleb(-4)
    assert result.status == "OK"
    assert result.input_ev_ids == tuple(sorted(FIELD_EV.values()))


# ------------------------------------------------------------------------------ DSCR_BANK_PROXY

STMT = "STMT1"


def row(k: int, when: date, direction: str, rupees: int, text: str) -> Transaction:
    return Transaction.model_validate(
        {
            "ev_id": f"ev:AAAAAA:T:p{k // 1000 + 1:03d}:r{k % 1000:03d}",
            "statement_id": STMT,
            "account_holder_key": "HOLDER-1",
            "account_no_hash": ACCT,
            "seq": k,
            "txn_date": when,
            "direction": direction,
            "amount_paise": rupees * RS,
            "narration": text,
        }
    )


def _proxy_case(other_debits: list[int], emi_rupees: int) -> tuple[list[Transaction], Any]:
    rows: list[Transaction] = []
    k = 0
    for m, other in enumerate(other_debits, start=1):
        rows.append(row(k := k + 1, date(2026, m, 2), "CR", 10_00_000, "NEFT FROM BUYER CO"))
        if emi_rupees:
            rows.append(row(k := k + 1, date(2026, m, 5), "DR", emi_rupees, "NACH DR HDFC LOAN"))
        rows.append(row(k := k + 1, date(2026, m, 20), "DR", other, "NEFT TO SUPPLIER CO"))
    last = len(other_debits)
    periods = {STMT: (date(2026, 1, 1), month_period(2026, last).end)}
    classes = classify_credits(rows, periods, frozenset(), frozenset())
    flows = monthly_flows(rows, periods, classes)
    full = coverage_of(periods.values()).full_months
    return rows, (flows, full)


def test_t_proxy_01_worked_example() -> None:
    # 6 full months; business credits Rs 60,00,000; debits Rs 55,00,000 of which EMI 6,00,000
    rows, (flows, full) = _proxy_case([8_00_000] * 5 + [9_00_000], 1_00_000)
    emi = emi_outflow(detect_emi_series(rows), rows, full)
    result = dscr_bank_proxy(flows, emi, full)
    assert result.value == Decimal("1.8333")
    assert result.months == full
    assert len(result.input_ev_ids) == 18  # every credit and debit of the six months


def test_t_proxy_02_no_emi_detected_is_inconclusive() -> None:
    rows, (flows, full) = _proxy_case([8_00_000] * 3, 0)
    emi = emi_outflow(detect_emi_series(rows), rows, full)
    result = dscr_bank_proxy(flows, emi, full)
    assert isinstance(result.value, Inconclusive)
    assert result.value.reason is InconclusiveReason.ZERO_DENOMINATOR
    assert result.input_ev_ids == ()


def test_t_proxy_03_no_full_month() -> None:
    emi = emi_outflow((), (), ())
    result = dscr_bank_proxy((), emi, ())
    assert result.value == Inconclusive(InconclusiveReason.INSUFFICIENT_PERIOD, "months")


def test_t_proxy_04_inputs_must_cover_the_same_months() -> None:
    rows, (flows, full) = _proxy_case([8_00_000] * 3, 1_00_000)
    emi_two = emi_outflow(detect_emi_series(rows), rows, full[:2])
    with pytest.raises(FinanceInputError):
        dscr_bank_proxy(flows, emi_two, full)
    with pytest.raises(FinanceInputError):
        dscr_bank_proxy(flows[:2], emi_outflow((), rows, full), full)


@settings(max_examples=40, deadline=None)
@given(
    st.lists(st.integers(min_value=1, max_value=20_00_000), min_size=3, max_size=8),
    st.integers(min_value=1_000, max_value=2_00_000),
)
def test_p_proxy_01_matches_the_formula_by_hand(others: list[int], emi_rupees: int) -> None:
    rows, (flows, full) = _proxy_case(others, emi_rupees)
    emi = emi_outflow(detect_emi_series(rows), rows, full)
    result = dscr_bank_proxy(flows, emi, full)
    months = len(others)
    business = 10_00_000 * months
    debits = sum(others) + emi_rupees * months
    expected = Decimal(business - (debits - emi_rupees * months)) / (emi_rupees * months)
    assert result.value == expected.quantize(Decimal("0.0001"))


def test_t_proxy_05_totals_above_the_paise_cap_are_overflow() -> None:
    june = month_period(2026, 6)
    huge = Flows(june, MAX_PAISE + 1, 1, MAX_PAISE + 1, (), (), (), ())
    emi = EmiOutflow((MonthEmi(june, 1, ()),), 1, ())
    result = dscr_bank_proxy([huge], emi, [june])
    assert result.value == Inconclusive(InconclusiveReason.OVERFLOW, "dscr_bank_proxy")


def test_t_dscr_14_fallback_fy_for_a_case_without_financials() -> None:
    # scenario A's window: FY2025-26 ended on its last day
    assert fallback_fy_start(date(2025, 4, 1), date(2026, 3, 31)) == 2025
    # 15 months: FY2025-26 ended inside the window
    assert fallback_fy_start(date(2025, 1, 1), date(2026, 3, 31)) == 2025
    # a window ending mid-year: the FY before, if it ended inside the window
    assert fallback_fy_start(date(2025, 1, 1), date(2025, 6, 30)) == 2024
    # scenario B's quarter (Apr-Jun 2025): no FY ended inside, so the FY of the start
    assert fallback_fy_start(date(2025, 4, 1), date(2025, 6, 30)) == 2025
    with pytest.raises(FinanceInputError):
        fallback_fy_start(date(2025, 6, 30), date(2025, 4, 1))
