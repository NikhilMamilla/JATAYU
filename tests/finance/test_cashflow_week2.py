"""Tests for the Week 2 calculators in kernel.finance.cashflow (T-AVGT-xx, T-RC-xx, T-COV-xx;
W2-SW-10: T-SPK-xx, P-SPK-01 ``MONTH_END_SPIKE_RATIO``, T-CON-xx, P-CON-01 ``INFLOW_CONCENTRATION``).

Golden values are the worked examples of finance_design.md 2.8, 2.12b, 2.14 and 2.16
(rupees x 100).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from datetime import date
from decimal import Decimal
from fractions import Fraction
from random import Random

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from saakshya.contracts.transactions import Transaction
from saakshya.kernel.finance.bounces import bounce_events
from saakshya.kernel.finance.cashflow import (
    CreditClass,
    Flows,
    avg_monthly_turnover,
    classify_credits,
    coverage_status,
    inflow_concentration,
    month_end_spikes,
    monthly_flows,
    reclassify_returned_payments,
    total_inflow_adjusted,
)
from saakshya.kernel.finance.numeric import FinanceInputError, Inconclusive, InconclusiveReason
from saakshya.kernel.finance.periods import Coverage, coverage_of, month_period, range_period

pytestmark = pytest.mark.unit

RS = 100
ACCT = "a" * 64
STMT = "STMT1"


def row(
    k: int, when: date, direction: str, paise: int, text: str = "NEFT FROM BUYER"
) -> Transaction:
    return Transaction.model_validate(
        {
            "ev_id": f"ev:AAAAAA:T:p001:r{k:03d}",
            "statement_id": STMT,
            "account_holder_key": "HOLDER-1",
            "account_no_hash": ACCT,
            "seq": k,
            "txn_date": when,
            "direction": direction,
            "amount_paise": paise,
            "narration": text,
        }
    )


def _flows(
    rows: list[Transaction], start: date, end: date
) -> tuple[tuple[Flows, ...], Coverage, Mapping[str, CreditClass]]:
    periods = {STMT: (start, end)}
    classes = classify_credits(rows, periods, frozenset(), frozenset())
    return monthly_flows(rows, periods, classes), coverage_of(periods.values()), classes


# ------------------------------------------------------------------------------ AVG_MONTHLY_TURNOVER


def test_t_avgt_01_worked_example() -> None:
    rows = [
        row(1, date(2026, 1, 10), "CR", 10_00_000 * RS),
        row(2, date(2026, 2, 10), "CR", 12_00_000 * RS),
        row(3, date(2026, 3, 10), "CR", 11_00_000 * RS),
    ]
    flows, cov, _ = _flows(rows, date(2026, 1, 1), date(2026, 3, 31))
    result = avg_monthly_turnover(flows, cov.full_months)
    assert result.value == 11_00_000 * RS
    assert result.business_ev_ids == tuple(r.ev_id for r in rows)
    assert len(result.months) == 3


def test_t_avgt_01b_half_up() -> None:
    rows = [
        row(1, date(2026, 1, 10), "CR", 100),
        row(2, date(2026, 2, 10), "CR", 101),
        row(3, date(2026, 3, 10), "CR", 101),
    ]
    flows, cov, _ = _flows(rows, date(2026, 1, 1), date(2026, 3, 31))
    assert avg_monthly_turnover(flows, cov.full_months).value == 101  # 100.67 -> 101


def test_t_avgt_02_partial_months_are_left_out_and_none_is_inconclusive() -> None:
    rows = [
        row(1, date(2026, 1, 20), "CR", 5_00_000 * RS),  # January is partial (from the 15th)
        row(2, date(2026, 2, 10), "CR", 12_00_000 * RS),
        row(3, date(2026, 3, 10), "CR", 10_00_000 * RS),
    ]
    flows, cov, _ = _flows(rows, date(2026, 1, 15), date(2026, 3, 31))
    result = avg_monthly_turnover(flows, cov.full_months)
    assert result.value == 11_00_000 * RS
    assert result.business_ev_ids == (rows[1].ev_id, rows[2].ev_id)
    nothing = avg_monthly_turnover(flows, ())
    assert nothing.value == Inconclusive(InconclusiveReason.INSUFFICIENT_PERIOD, "months")
    with pytest.raises(FinanceInputError):
        avg_monthly_turnover(flows, [month_period(2026, 7)])


@settings(max_examples=60, deadline=None)
@given(
    st.lists(
        st.lists(st.integers(min_value=1, max_value=10**9), min_size=0, max_size=3),
        min_size=1,
        max_size=12,
    ),
    st.randoms(use_true_random=False),
)
def test_p_avgt_01_half_up_mean_of_full_months_whatever_the_order(
    months: list[list[int]], rng: Random
) -> None:
    # W2-SW-02 acceptance: a property test for AVG_MONTHLY_TURNOVER. Months are full calendar
    # months from Apr 2025; a month may have no credit (turnover 0, still counted).
    rows: list[Transaction] = []
    for m, amounts in enumerate(months):
        year, month = 2025 + (3 + m) // 12, (3 + m) % 12 + 1
        for d, amount in enumerate(amounts):
            rows.append(row(len(rows) + 1, date(year, month, 1 + d), "CR", amount))
    last = month_period(2025 + (2 + len(months)) // 12, (2 + len(months)) % 12 + 1)
    flows, cov, _ = _flows(rows, date(2025, 4, 1), last.end)
    result = avg_monthly_turnover(flows, cov.full_months)
    totals = [sum(amounts) for amounts in months]
    n, total = len(totals), sum(totals)
    assert result.value == (2 * total + n) // (2 * n)  # half-up, worked by hand
    assert min(totals) <= result.value <= max(totals)
    assert len(result.months) == n
    assert set(result.business_ev_ids) == {r.ev_id for r in rows}
    shuffled = list(flows)
    rng.shuffle(shuffled)
    assert avg_monthly_turnover(shuffled, reversed(cov.full_months)) == result


# ------------------------------------------------------------------------------ TOTAL_INFLOW_ADJ


def _rc_rows() -> list[Transaction]:
    return [
        row(1, date(2026, 6, 2), "CR", 2_35_000 * RS),
        row(2, date(2026, 6, 9), "CR", 40_000 * RS, "NEFT FROM ROUND CO"),
        row(3, date(2026, 6, 16), "CR", 25_000 * RS, "NEFT FROM ROUND CO"),
        row(4, date(2026, 6, 20), "CR", 50_000 * RS, "LOAN DISBURSAL"),
        row(5, date(2026, 6, 25), "DR", 10_000 * RS, "NEFT TO SUPPLIER"),
    ]


def test_t_rc_01_worked_example() -> None:
    rows = _rc_rows()
    _, _, classes = _flows(rows, date(2026, 6, 1), date(2026, 6, 30))
    result = total_inflow_adjusted(rows, classes, [rows[1].ev_id, rows[2].ev_id])
    assert result.business_paise == 3_00_000 * RS
    assert result.value == 2_35_000 * RS
    assert result.excluded_paise == 65_000 * RS
    assert result.kept_ev_ids == (rows[0].ev_id,)
    assert result.excluded_ev_ids == (rows[1].ev_id, rows[2].ev_id)
    assert result.bad_ev_ids == ()


def test_t_rc_02_unknown_or_debit_id_fails_closed() -> None:
    rows = _rc_rows()
    _, _, classes = _flows(rows, date(2026, 6, 1), date(2026, 6, 30))
    unknown = "ev:FFFFFF:T:p001:r001"
    result = total_inflow_adjusted(rows, classes, [rows[1].ev_id, unknown, rows[4].ev_id])
    assert result.value == Inconclusive(InconclusiveReason.MISSING_INPUT, "recheck_ev_ids")
    assert result.bad_ev_ids == tuple(sorted([unknown, rows[4].ev_id]))


def test_t_rc_03_empty_duplicates_and_already_excluded() -> None:
    rows = _rc_rows()
    _, _, classes = _flows(rows, date(2026, 6, 1), date(2026, 6, 30))
    assert classes[rows[3].ev_id] is CreditClass.EX_LOAN_DISBURSAL
    assert total_inflow_adjusted(rows, classes, []).value == 3_00_000 * RS
    twice = total_inflow_adjusted(rows, classes, [rows[1].ev_id, rows[1].ev_id])
    assert twice.value == 2_60_000 * RS
    # a flagged credit that was never turnover is not subtracted a second time
    loan = total_inflow_adjusted(rows, classes, [rows[3].ev_id])
    assert loan.value == 3_00_000 * RS
    assert loan.already_excluded_ev_ids == (rows[3].ev_id,)


@settings(max_examples=60, deadline=None)
@given(st.lists(st.booleans(), min_size=4, max_size=4))
def test_p_rc_01_value_plus_excluded_is_business(flags: list[bool]) -> None:
    rows = _rc_rows()
    _, _, classes = _flows(rows, date(2026, 6, 1), date(2026, 6, 30))
    flagged = [r.ev_id for r, f in zip(rows[:4], flags, strict=True) if f]
    result = total_inflow_adjusted(rows, classes, flagged)
    assert isinstance(result.value, int)
    assert result.value + result.excluded_paise == result.business_paise
    assert set(result.excluded_ev_ids) | set(result.already_excluded_ev_ids) == set(flagged)
    assert total_inflow_adjusted(list(reversed(rows)), classes, reversed(flagged)) == result


# ------------------------------------------------------------------------------ coverage status


def test_t_cov_01_range_status() -> None:
    year = coverage_of([(date(2025, 4, 1), date(2026, 3, 31))])
    assert coverage_status(year, 12) == "OK"
    assert coverage_status(year, 13) == "PARTIAL"
    quarter = coverage_of([(date(2025, 4, 1), date(2025, 6, 30))])
    assert coverage_status(quarter, 12) == "PARTIAL"
    assert coverage_status(quarter, 3) == "OK"
    gap = coverage_of(
        [(date(2025, 4, 1), date(2025, 5, 31)), (date(2025, 7, 1), date(2025, 8, 31))]
    )
    assert gap.gap_months and coverage_status(gap, 1) == "PARTIAL"
    with pytest.raises(FinanceInputError):
        coverage_status(year, 0)


# ------------------------------------------------------------------------------ rule 7


def test_t_cls_09_own_bounced_payment_credit_leg_is_not_turnover() -> None:
    rows = [
        row(1, date(2026, 6, 2), "CR", 5_00_000 * RS),
        row(2, date(2026, 6, 10), "DR", 40_000 * RS, "NACH DR ACME LEASING 551"),
        row(3, date(2026, 6, 10), "CR", 40_000 * RS, "NACH RTN INSUFF BAL 551"),
        row(4, date(2026, 6, 14), "CR", 20_000 * RS, "CHQ DEP 7781"),
        row(5, date(2026, 6, 16), "DR", 20_000 * RS, "O/W CHQ RET 7781 FUNDS INSUFFICIENT"),
        row(6, date(2026, 6, 10), "DR", 590 * RS, "RETURN CHGS 551"),  # debit leg, no class
    ]
    _, _, classes = _flows(rows, date(2026, 6, 1), date(2026, 6, 30))
    assert classes[rows[2].ev_id] is CreditClass.BUSINESS  # rules 1-6 cannot tell
    after = reclassify_returned_payments(classes, bounce_events(rows))
    assert after[rows[2].ev_id] is CreditClass.EX_RETURNED_PAYMENT
    assert after[rows[3].ev_id] is CreditClass.BUSINESS  # a received cheque's deposit stays
    assert after[rows[0].ev_id] is CreditClass.BUSINESS
    assert rows[5].ev_id not in after  # the charges leg is a debit: never classified
    assert classes[rows[2].ev_id] is CreditClass.BUSINESS  # the input mapping is not changed


# ------------------------------------------------------------------------------ MONTH_END_SPIKE_RATIO


def _spikes(rows: list[Transaction], start: date, end: date, last_days: int = 3) -> tuple:
    flows, _, _ = _flows(rows, start, end)
    return month_end_spikes(rows, flows, {STMT: (start, end)}, last_days)


def test_t_spk_01_worked_example() -> None:
    # finance design 2.14: June credits Rs 10,00,000, of which 28-30 June Rs 4,50,000 -> 4500 bp
    rows = [
        row(1, date(2026, 6, 5), "CR", 5_50_000 * RS),
        row(2, date(2026, 6, 29), "CR", 4_50_000 * RS),
        row(3, date(2026, 6, 30), "DR", 9_00_000 * RS),  # month-end debits never count
    ]
    (june,) = _spikes(rows, date(2026, 6, 1), date(2026, 6, 30))
    assert (june.period, june.share, june.status) == (month_period(2026, 6), 4500, "OK")
    assert june.tail_ev_ids == (rows[1].ev_id,)
    assert (june.tail_paise, june.month_paise) == (4_50_000 * RS, 10_00_000 * RS)


def test_t_spk_02_month_without_credits_is_inconclusive() -> None:
    # finance design 5, row 41: zero denominator; a month-end debit is not a credit
    debits_only = [row(1, date(2026, 6, 29), "DR", 1_000)]
    (dry,) = _spikes(debits_only, date(2026, 6, 1), date(2026, 6, 30))
    assert dry.share == Inconclusive(InconclusiveReason.ZERO_DENOMINATOR, "whole_paise")


def test_t_spk_03_last_days_not_covered_is_inconclusive_a_partial_month_is_not() -> None:
    # finance design 5, row 42: a statement ending 28 Jun does not show 29-30 Jun
    early_end = [row(1, date(2026, 6, 20), "CR", 1_000)]
    (cut,) = _spikes(early_end, date(2026, 6, 1), date(2026, 6, 28))
    assert cut.share == Inconclusive(InconclusiveReason.INSUFFICIENT_PERIOD, "month_end_days")
    # a statement from 15 Jun shows the last days: the value stands, the month is PARTIAL
    late_start = [row(1, date(2026, 6, 20), "CR", 1_000), row(2, date(2026, 6, 30), "CR", 3_000)]
    (june,) = _spikes(late_start, date(2026, 6, 15), date(2026, 6, 30))
    assert (june.share, june.status) == (7500, "PARTIAL")


def test_t_spk_04_boundary_days_and_leap_february() -> None:
    rows = [
        row(1, date(2028, 2, 26), "CR", 100),  # 26 Feb is outside the last 3 days of Feb 2028
        row(2, date(2028, 2, 27), "CR", 300),  # 27-29 Feb are the last 3 days (leap year)
    ]
    (feb,) = _spikes(rows, date(2028, 2, 1), date(2028, 2, 29))
    assert (feb.share, feb.tail_ev_ids) == (7500, (rows[1].ev_id,))
    (one_day,) = _spikes(rows, date(2028, 2, 1), date(2028, 2, 29), last_days=1)
    assert one_day.share == 0


def test_t_spk_05_inputs_are_checked() -> None:
    rows = [row(1, date(2026, 6, 29), "CR", 1_000)]
    flows, _, _ = _flows(rows, date(2026, 6, 1), date(2026, 6, 30))
    periods = {STMT: (date(2026, 6, 1), date(2026, 6, 30))}
    for bad in (0, 29, True):
        with pytest.raises(FinanceInputError):
            month_end_spikes(rows, flows, periods, bad)
    with pytest.raises(FinanceInputError):
        month_end_spikes([], flows, periods, 3)  # flows of rows that were not passed
    whole = replace(flows[0], period=range_period(date(2026, 6, 1), date(2026, 6, 30)))
    with pytest.raises(FinanceInputError):
        month_end_spikes(rows, (whole,), periods, 3)  # RANGE flows: one value per month only


@settings(max_examples=60, deadline=None)
@given(
    st.lists(
        st.tuples(
            st.integers(min_value=1, max_value=30), st.integers(min_value=1, max_value=10**9)
        ),
        min_size=1,
        max_size=12,
    ),
    st.integers(min_value=1, max_value=28),
)
def test_p_spk_01_share_of_the_last_days_by_hand(credits: list[tuple[int, int]], n: int) -> None:
    rows = [row(k + 1, date(2026, 6, day), "CR", paise) for k, (day, paise) in enumerate(credits)]
    (june,) = _spikes(rows, date(2026, 6, 1), date(2026, 6, 30), last_days=n)
    total = sum(paise for _, paise in credits)
    tail = sum(paise for day, paise in credits if day > 30 - n)
    assert june.share == round(Fraction(tail * 10_000, total))  # half-even, worked by hand
    assert 0 <= june.share <= 10_000
    assert _spikes(list(reversed(rows)), date(2026, 6, 1), date(2026, 6, 30), n) == (june,)


# ------------------------------------------------------------------------------ INFLOW_CONCENTRATION


def _concentration(rows: list[Transaction], party_of: dict[str, str]) -> object:
    _, _, classes = _flows(rows, date(2026, 6, 1), date(2026, 6, 30))
    return inflow_concentration(rows, classes, party_of)


def test_t_con_01_worked_example() -> None:
    # finance design 2.16 (R-SK-02 note section 3): business credits Rs 50,00,000
    rows = [
        row(1, date(2026, 6, 2), "CR", 12_00_000 * RS, "NEFT FROM SHAKTI TEXTILES PVT LTD"),
        row(2, date(2026, 6, 9), "CR", 8_00_000 * RS, "NEFT FROM M/S SHAKTI TEXTILES"),
        row(3, date(2026, 6, 12), "CR", 15_00_000 * RS, "NEFT FROM MEHTA STEEL WORKS"),
        row(4, date(2026, 6, 15), "CR", 5_00_000 * RS, "CASH DEP BRANCH"),
        row(5, date(2026, 6, 20), "CR", 10_00_000 * RS, "NEFT CR"),
        row(6, date(2026, 6, 25), "CR", 7_00_000 * RS, "LOAN DISBURSAL"),  # not turnover
    ]
    party_of = {
        rows[0].ev_id: "SYN-X",
        rows[1].ev_id: "SYN-X",  # one EXACT node, two spellings
        rows[2].ev_id: "SYN-Y",
        rows[3].ev_id: "NAME:CASH DEPOSIT",  # a cash row is never attributed, even if named
    }
    result = _concentration(rows, party_of)
    assert result.value == Decimal("0.4000")
    assert (result.top_party, result.top_paise) == ("SYN-X", 20_00_000 * RS)
    assert result.business_paise == 50_00_000 * RS
    assert result.top_ev_ids == (rows[0].ev_id, rows[1].ev_id)
    assert result.business_ev_ids == tuple(r.ev_id for r in rows[:5])  # not the loan


def test_t_con_02_rounded_up_at_the_policy_boundary() -> None:
    x, y = row(1, date(2026, 6, 2), "CR", 2_000_001), row(2, date(2026, 6, 3), "CR", 1_999_999)
    over = _concentration([x, y], {x.ev_id: "SYN-X", y.ev_id: "SYN-Y"})
    assert over.value == Decimal("0.5001")  # half-even would show 0.5000 and pass a 0.50 limit
    a, b = row(1, date(2026, 6, 2), "CR", 2_000_000), row(2, date(2026, 6, 3), "CR", 2_000_000)
    tie = _concentration([a, b], {a.ev_id: "SYN-B", b.ev_id: "SYN-A"})
    assert (tie.value, tie.top_party) == (Decimal("0.5000"), "SYN-A")  # tie: smaller key
    one = _concentration([a], {a.ev_id: "SYN-A"})
    assert one.value == Decimal("1.0000")


def test_t_con_03_nothing_to_measure_is_inconclusive_never_zero() -> None:
    unnamed = [row(1, date(2026, 6, 2), "CR", 1_000), row(2, date(2026, 6, 3), "CR", 2_000)]
    result = _concentration(unnamed, {})
    assert result.value == Inconclusive(InconclusiveReason.MISSING_INPUT, "counterparty")
    assert result.business_paise == 3_000 and result.top_ev_ids == ()
    assert result.business_ev_ids == (unnamed[0].ev_id, unnamed[1].ev_id)
    cash = [row(1, date(2026, 6, 2), "CR", 1_000, "CASH DEP")]
    only_cash = _concentration(cash, {cash[0].ev_id: "SYN-X"})
    assert only_cash.value == Inconclusive(InconclusiveReason.MISSING_INPUT, "counterparty")
    loan = [row(1, date(2026, 6, 2), "CR", 1_000, "LOAN DISBURSAL")]
    none = _concentration(loan, {loan[0].ev_id: "SYN-BANK"})
    assert none.value == Inconclusive(InconclusiveReason.ZERO_DENOMINATOR, "business_credits")
    with pytest.raises(FinanceInputError):
        inflow_concentration(unnamed, {}, {})  # classes must cover every credit


@settings(max_examples=60, deadline=None)
@given(
    st.lists(
        st.tuples(
            st.integers(min_value=1, max_value=10**9), st.sampled_from(["A", "B", "C", None])
        ),
        min_size=1,
        max_size=12,
    )
)
def test_p_con_01_never_understated_and_order_free(credits: list[tuple[int, str | None]]) -> None:
    rows = [row(k + 1, date(2026, 6, 1 + k), "CR", paise) for k, (paise, _) in enumerate(credits)]
    party_of = {r.ev_id: f"SYN-{p}" for r, (_, p) in zip(rows, credits, strict=True) if p}
    result = _concentration(rows, party_of)
    total = sum(paise for paise, _ in credits)
    sums: dict[str, int] = {}
    for paise, party in credits:
        if party:
            sums[party] = sums.get(party, 0) + paise
    if not sums:
        assert isinstance(result.value, Inconclusive)
        return
    top = max(sums.values())
    assert isinstance(result.value, Decimal)
    exact = Fraction(top, total)
    assert exact <= Fraction(result.value) < exact + Fraction(1, 10_000)  # up, by under 1 step
    assert Fraction(result.value) <= 1
    assert _concentration(list(reversed(rows)), party_of) == result
