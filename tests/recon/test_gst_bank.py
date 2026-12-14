"""Tests for kernel.recon.gst_bank (T-REC-xx, T-ALN-xx, P-REC-xx).

Worked examples are recon_design.md 8.1 and the board's W2-SW-04 acceptance test (rupees x 100).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from saakshya.contracts.enums import Severity
from saakshya.contracts.parsed import GstReturn
from saakshya.contracts.period import Period
from saakshya.contracts.transactions import Transaction
from saakshya.kernel.finance.cashflow import Flows, classify_credits, monthly_flows
from saakshya.kernel.finance.numeric import FinanceInputError, Inconclusive, InconclusiveReason
from saakshya.kernel.finance.periods import (
    coverage_of,
    fy_period,
    fy_quarter_period,
    month_period,
    range_period,
)
from saakshya.kernel.recon.gst_bank import (
    Direction,
    GapReason,
    ReconStatus,
    compare,
    diff_bp,
    gst_invoice_value,
    months_of,
    reconcile_gst_bank,
    severity,
)

pytestmark = pytest.mark.unit

RS = 100
CRORE = 1_00_00_000 * RS
LAKH = 1_00_000 * RS
ACCT = "a" * 64
STMT = "STMT1"
GSTIN = "b" * 64


# ------------------------------------------------------------------------------ compare


def test_t_rec_01_within_tolerance() -> None:
    # bank Rs 1.08 cr vs GST invoice value Rs 1.18 cr -> 847.46 -> 847 bp, WITHIN
    c = compare(118 * CRORE // 100, 108 * CRORE // 100)
    assert (c.status, c.diff_bp, c.direction) == (
        ReconStatus.WITHIN,
        847,
        Direction.BANK_BELOW_GST,
    )
    assert severity(c, 118, 108) is None


def test_t_rec_02_outside_medium_bank_below_gst() -> None:
    gst, bank = 118 * CRORE // 100, 95 * CRORE // 100  # 23 / 118 = 1949 bp
    c = compare(gst, bank)
    assert (c.status, c.diff_bp, c.direction) == (
        ReconStatus.OUTSIDE,
        1949,
        Direction.BANK_BELOW_GST,
    )
    assert severity(c, gst, bank) is Severity.MEDIUM


def test_t_rec_03_boundary_exactly_1000_bp_and_one_paisa_more() -> None:
    assert compare(100_000, 90_000).status is ReconStatus.WITHIN  # exactly 1000 bp
    one_more = compare(100_000, 89_999)  # 1000.1 bp: displays as 1000, decided exactly
    assert (one_more.status, one_more.diff_bp) == (ReconStatus.OUTSIDE, 1000)
    # the 2 x tolerance boundary is exact too
    edge = compare(100_000, 80_000)
    assert severity(edge, 100_000, 80_000) is Severity.MEDIUM
    beyond = compare(100_000, 79_999)
    assert severity(beyond, 100_000, 79_999) is Severity.HIGH


def test_t_rec_04_unit_anomaly_suppresses_the_mismatch() -> None:
    # GST Rs 1,20,00,000 vs a value written in lakh and read as rupees ("120")
    c = compare(1_20_00_000 * RS, 120 * RS)
    assert (c.status, c.unit_factor) == (ReconStatus.UNIT_ANOMALY, 100_000)
    assert severity(c, 1_20_00_000 * RS, 120 * RS) is None
    # paise vs rupees inside the 5 % band, and 10x is never a unit anomaly
    assert compare(10_000, 104).unit_factor == 100
    ten = compare(1_000_000, 100_000)
    assert (ten.status, ten.unit_factor) == (ReconStatus.OUTSIDE, None)


def test_t_rec_05_one_point_three_five_times_is_high() -> None:
    # bank 1.35 x GST: 35 / 135 = 2592.59 -> 2593 bp, HIGH (answers Rishith's P14: caps at D)
    c = compare(100 * LAKH, 135 * LAKH)
    assert (c.status, c.diff_bp, c.direction) == (
        ReconStatus.OUTSIDE,
        2593,
        Direction.BANK_ABOVE_GST,
    )
    assert severity(c, 100 * LAKH, 135 * LAKH) is Severity.HIGH


def test_t_rec_06_round_trip_raises_severity_only_when_bank_is_above() -> None:
    above_medium = compare(100_000, 115_000)
    assert severity(above_medium, 100_000, 115_000, round_trip_on_same_credits=True) is (
        Severity.HIGH
    )
    above_high = compare(100_000, 135_000)
    assert severity(above_high, 100_000, 135_000, round_trip_on_same_credits=True) is (
        Severity.CRITICAL
    )
    below = compare(118_000, 95_000)
    assert severity(below, 118_000, 95_000, round_trip_on_same_credits=True) is Severity.MEDIUM


def test_t_rec_07_zero_sides() -> None:
    both = compare(0, 0)
    assert both.status is ReconStatus.INCONCLUSIVE
    assert both.diff_bp == Inconclusive(InconclusiveReason.ZERO_DENOMINATOR, "both_sides_zero")
    nil_return = compare(0, 5_000)  # a nil GST return against real bank credits: a signal
    assert (nil_return.status, nil_return.diff_bp) == (ReconStatus.OUTSIDE, 10_000)
    assert severity(nil_return, 0, 5_000) is Severity.HIGH
    assert compare(7, 7).direction is None


def test_t_rec_08_arguments_are_checked() -> None:
    with pytest.raises(FinanceInputError):
        diff_bp(-1, 5)
    with pytest.raises(FinanceInputError):
        diff_bp(True, 5)
    with pytest.raises(FinanceInputError):
        compare(1, 1, tolerance_bp=10_001)
    with pytest.raises(FinanceInputError):
        compare(1, 1, band_bp=-1)


# ------------------------------------------------------------------------------ alignment

_counter = iter(range(1, 10**6))


def gst(period: Period, taxable: int, **overrides: Any) -> GstReturn:
    fields: dict[str, Any] = {
        "form": "GSTR3B",
        "gstin_hash": GSTIN,
        "period": period,
        "filing_frequency": "MONTHLY" if period.kind == "MONTH" else "QUARTERLY",
        "filing_status": "FILED",
        "taxable_outward_paise": taxable,
        "igst_paise": 0,
        "cgst_paise": taxable * 9 // 100,
        "sgst_paise": taxable * 9 // 100,
        "field_ev_ids": {
            "taxable_outward_paise": f"ev:CCCCCC:F:p001:r{next(_counter) % 999 + 1:03d}"
        },
    }
    fields.update(overrides)
    return GstReturn.model_validate(fields)


def _credit(k: int, when: date, paise: int) -> Transaction:
    return Transaction.model_validate(
        {
            "ev_id": f"ev:AAAAAA:T:p{k // 1000 + 1:03d}:r{k % 1000:03d}",
            "statement_id": STMT,
            "account_holder_key": "HOLDER-1",
            "account_no_hash": ACCT,
            "seq": k,
            "txn_date": when,
            "direction": "CR",
            "amount_paise": paise,
            "narration": "NEFT FROM BUYER CO",
        }
    )


def bank(
    start: date, end: date, per_month: int
) -> tuple[tuple[Flows, ...], tuple[Period, ...], Period]:
    """One business credit of ``per_month`` on the 10th of every month in [start, end]."""
    rows: list[Transaction] = []
    cursor = date(start.year, start.month, 1)
    k = 0
    while cursor <= end:
        day = date(cursor.year, cursor.month, 10)
        if start <= day <= end:
            rows.append(_credit(k := k + 1, day, per_month))
        cursor = date(cursor.year + cursor.month // 12, cursor.month % 12 + 1, 1)
    periods = {STMT: (start, end)}
    classes = classify_credits(rows, periods, frozenset(), frozenset())
    flows = monthly_flows(rows, periods, classes)
    return flows, coverage_of(periods.values()).full_months, range_period(start, end)


def test_t_aln_01_fy_summary_return_against_twelve_full_months() -> None:
    # scenario A's shape: one FY GSTR-3B (taxable Rs 10 lakh + 18 % tax) vs 12 full bank months
    flows, full, window = bank(date(2025, 4, 1), date(2026, 3, 31), 1_00_000 * RS)
    ret = gst(fy_period(2025), 10 * LAKH)
    result = reconcile_gst_bank(flows, full, [ret], window)
    (only,) = result.windows
    assert only.period == fy_period(2025)
    assert (only.gst.paise, only.bank_paise) == (11_80_000 * RS, 12_00_000 * RS)
    assert only.comparison.status is ReconStatus.WITHIN  # 20,000 / 12,00,000 = 167 bp
    assert only.comparison.diff_bp == 167
    assert result.ratio.value == Decimal("1.0169")  # 12,00,000 / 11,80,000
    assert (result.ratio.status, result.ratio.period) == ("OK", window)
    assert result.gaps == () and result.missing_filings == ()
    assert set(only.gst.ev_ids) <= set(result.ratio.ev_ids)


def test_t_aln_02_monthly_returns_one_window_each_and_bank_above() -> None:
    flows, full, window = bank(date(2025, 4, 1), date(2025, 6, 30), 1_35_000 * RS)
    returns = [
        gst(month_period(2025, m), 1_00_000 * RS, cgst_paise=0, sgst_paise=0) for m in (4, 5, 6)
    ]
    result = reconcile_gst_bank(flows, full, list(reversed(returns)), window)
    assert [w.period for w in result.windows] == [month_period(2025, m) for m in (4, 5, 6)]
    assert {w.comparison.diff_bp for w in result.windows} == {2593}
    assert result.ratio.value == Decimal("1.3500")
    assert result.ratio.comparison is not None
    assert result.ratio.comparison.direction is Direction.BANK_ABOVE_GST


def test_t_aln_03_never_pro_rate_a_longer_return() -> None:
    # 3 bank months against an FY return: no window, the ratio has no aligned month
    flows, full, window = bank(date(2025, 4, 1), date(2025, 6, 30), 1_00_000 * RS)
    result = reconcile_gst_bank(flows, full, [gst(fy_period(2025), 10 * LAKH)], window)
    assert result.windows == ()
    assert [(g.period.label, g.reason) for g in result.gaps] == [
        ("FY2025-26", GapReason.NO_ALIGNED_WINDOW)
    ]
    assert result.ratio.value == Inconclusive(
        InconclusiveReason.INSUFFICIENT_PERIOD, "aligned_months"
    )
    assert result.ratio.status == "INCONCLUSIVE" and result.ratio.period == window


def test_t_aln_04_no_gst_at_all_is_one_missing_filing() -> None:
    # scenario B's shape: three full months, no GST return
    flows, full, window = bank(date(2025, 4, 1), date(2025, 6, 30), 1_00_000 * RS)
    result = reconcile_gst_bank(flows, full, [], window)
    assert [(g.period, g.reason) for g in result.missing_filings] == [
        (range_period(date(2025, 4, 1), date(2025, 6, 30)), GapReason.MISSING_FILING)
    ]
    assert result.ratio.status == "INCONCLUSIVE"
    # no full month and no GST: nothing to call missing
    flows, full, window = bank(date(2025, 4, 5), date(2025, 4, 20), 1_00_000 * RS)
    assert full == ()
    empty = reconcile_gst_bank(flows, full, [], window)
    assert empty.missing_filings == () and empty.gaps == ()
    assert empty.ratio.status == "INCONCLUSIVE"


def test_t_aln_05_period_gap_is_intakes_and_outside_the_series_is_ours() -> None:
    flows, full, window = bank(date(2025, 4, 1), date(2025, 9, 30), 1_00_000 * RS)
    returns = [gst(month_period(2025, m), 1_00_000 * RS) for m in (4, 6, 7)]
    result = reconcile_gst_bank(flows, full, returns, window)
    assert [(g.period.label, g.reason) for g in result.gaps] == [("2025-05", GapReason.PERIOD_GAP)]
    assert [g.period.label for g in result.missing_filings] == ["2025-08", "2025-09"]
    assert result.ratio.status == "PARTIAL"


def test_t_aln_06_quarterly_filer_and_partial_window_months() -> None:
    # bank 15 Mar to 30 Sep 2025: March is partial; Q1 filed, Q2 not uploaded (outside series)
    flows, full, window = bank(date(2025, 3, 15), date(2025, 9, 30), 1_00_000 * RS)
    result = reconcile_gst_bank(flows, full, [gst(fy_quarter_period(2025, 1), 3 * LAKH)], window)
    assert [w.period for w in result.windows] == [fy_quarter_period(2025, 1)]
    assert [g.period for g in result.missing_filings] == [fy_quarter_period(2025, 2)]
    assert result.ratio.status == "PARTIAL"  # March and Q2 are not aligned


def test_t_aln_07_filing_status_and_duplicates() -> None:
    flows, full, window = bank(date(2025, 4, 1), date(2025, 6, 30), 1_00_000 * RS)
    april, may, june = (month_period(2025, m) for m in (4, 5, 6))
    returns = [
        gst(april, 1_00_000 * RS, filing_status="NOT_FILED"),
        gst(may, 1_00_000 * RS, filing_status="UNKNOWN"),
        gst(june, 1_00_000 * RS),
        gst(june, 90_000 * RS),  # a second, different June return: never first-wins
    ]
    result = reconcile_gst_bank(flows, full, returns, window)
    assert result.windows == ()
    assert [(g.period, g.reason) for g in result.missing_filings] == [
        (april, GapReason.MISSING_FILING)
    ]
    assert [(g.period, g.reason) for g in result.gaps] == [
        (may, GapReason.FILING_STATUS_UNKNOWN),
        (june, GapReason.DUPLICATE_PERIOD),
        (june, GapReason.DUPLICATE_PERIOD),
    ]
    # the same return twice is one return
    twice = reconcile_gst_bank(flows, full, [gst(june, 1, field_ev_ids={})] * 2, window)
    assert len(twice.windows) == 1


def test_t_aln_08_gst_side_zero_and_odd_periods() -> None:
    flows, full, window = bank(date(2025, 4, 1), date(2025, 4, 30), 1_00_000 * RS)
    zero = gst(month_period(2025, 4), 0, cgst_paise=0, sgst_paise=0)
    result = reconcile_gst_bank(flows, full, [zero], window)
    assert result.ratio.value == Inconclusive(InconclusiveReason.ZERO_DENOMINATOR, "")
    assert result.windows[0].comparison.status is ReconStatus.OUTSIDE
    # a return that does not run whole months, one outside the bank months, and a GSTR-1
    odd = gst(range_period(date(2025, 4, 5), date(2025, 4, 30)), 1)
    later = gst(month_period(2026, 1), 1)
    gstr1 = gst(month_period(2025, 4), 1_00_000 * RS, form="GSTR1")
    other = reconcile_gst_bank(flows, full, [odd, later, gstr1], window)
    assert [(g.period, g.reason) for g in other.gaps] == [(odd.period, GapReason.NO_ALIGNED_WINDOW)]
    assert other.windows == ()
    assert months_of(odd.period) is None
    assert months_of(range_period(date(2025, 4, 1), date(2025, 5, 30))) is None


def test_t_aln_09_invoice_value_lists_missing_parts() -> None:
    ret = gst(month_period(2025, 4), 1_000, igst_paise=None, cess_paise=5)
    value = gst_invoice_value(ret)
    assert value.paise == 1_000 + 90 + 90 + 5
    assert "igst_paise" in value.missing_parts and "zero_rated_paise" in value.missing_parts
    assert value.ev_ids == (ret.field_ev_ids["taxable_outward_paise"],)


def test_t_aln_10_inputs_are_checked() -> None:
    flows, full, window = bank(date(2025, 4, 1), date(2025, 5, 31), 1_00_000 * RS)
    with pytest.raises(FinanceInputError):
        reconcile_gst_bank(flows[:1], full, [], window)
    with pytest.raises(FinanceInputError):
        reconcile_gst_bank(flows, full, [], window, tolerance_bp=-1)


# ------------------------------------------------------------------------------ properties

_paise = st.integers(min_value=0, max_value=10**12)


@settings(max_examples=200, deadline=None)
@given(_paise, _paise)
def test_p_rec_01_diff_is_symmetric_bounded_and_matches_the_exact_rule(a: int, b: int) -> None:
    d = diff_bp(a, b)
    assert d == diff_bp(b, a)
    if a == b == 0:
        assert isinstance(d, Inconclusive)
        return
    assert isinstance(d, int) and 0 <= d <= 10_000
    c = compare(a, b)
    exact_within = abs(a - b) * 10_000 <= 1_000 * max(a, b)
    assert (c.status is ReconStatus.WITHIN) == exact_within


@settings(max_examples=40, deadline=None)
@given(st.permutations(list(range(4))))
def test_p_rec_02_return_order_never_changes_the_result(order: list[int]) -> None:
    flows, full, window = bank(date(2025, 4, 1), date(2025, 9, 30), 1_00_000 * RS)
    returns = [
        gst(month_period(2025, 4), 90_000 * RS, field_ev_ids={}),
        gst(month_period(2025, 5), 1_00_000 * RS, field_ev_ids={}),
        gst(month_period(2025, 7), 1_00_000 * RS, field_ev_ids={}),
        gst(month_period(2025, 7), 80_000 * RS, field_ev_ids={}),
    ]
    baseline = reconcile_gst_bank(flows, full, returns, window)
    assert reconcile_gst_bank(flows, full, [returns[i] for i in order], window) == baseline
