"""Tests for the Week 2 calculators in kernel.finance.cashflow (T-AVGT-xx, T-RC-xx, T-COV-xx).

Golden values are the worked examples of finance_design.md 2.8 and 2.12b (rupees x 100).
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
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
    monthly_flows,
    reclassify_returned_payments,
    total_inflow_adjusted,
)
from saakshya.kernel.finance.numeric import FinanceInputError, Inconclusive, InconclusiveReason
from saakshya.kernel.finance.periods import Coverage, coverage_of, month_period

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
