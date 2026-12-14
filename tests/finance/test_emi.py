"""Tests for kernel.finance.emi (T-EMI-xx, P-EMI-xx): recurring instalment detection, EMI_OUTFLOW.

Golden values are the worked examples of finance_design.md 2.11 (amounts in rupees x 100).
"""

from __future__ import annotations

from datetime import date

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from saakshya.contracts.enums import ChannelKind
from saakshya.contracts.transactions import Transaction
from saakshya.kernel.finance.emi import (
    EmiSeries,
    detect_emi_series,
    emi_outflow,
    group_key,
    narration_family,
)
from saakshya.kernel.finance.numeric import FinanceInputError, Inconclusive, InconclusiveReason
from saakshya.kernel.finance.periods import month_period

pytestmark = pytest.mark.unit

RS = 100
ACCT = "a" * 64


def debit(
    k: int,
    when: date,
    rupees: int | None = None,
    text: str = "NACH DR HDFC LOAN 7781",
    *,
    paise: int | None = None,
    party: str | None = None,
    channel: ChannelKind | None = None,
    direction: str = "DR",
) -> Transaction:
    amount = paise if paise is not None else (rupees or 0) * RS
    return Transaction.model_validate(
        {
            "ev_id": f"ev:AAAAAA:T:p001:r{k:03d}",
            "statement_id": "STMT1",
            "account_holder_key": "HOLDER-1",
            "account_no_hash": ACCT,
            "seq": k,
            "txn_date": when,
            "direction": direction,
            "amount_paise": amount,
            "narration": text,
            "party_key": party,
            "channel": channel,
        }
    )


def _t_emi_01_rows() -> list[Transaction]:
    return [
        debit(1, date(2026, 1, 5), 25_000),
        debit(2, date(2026, 2, 4), 25_000, "NACH DR HDFC LOAN 7781 REF 99120"),
        debit(3, date(2026, 3, 5), 25_000),
        debit(4, date(2026, 4, 8), 25_000),
    ]


def test_t_emi_01_worked_example_four_instalments() -> None:
    rows = _t_emi_01_rows()
    (series,) = detect_emi_series(rows)
    assert series.ev_ids == tuple(r.ev_id for r in rows)
    assert series.months == tuple(month_period(2026, m) for m in (1, 2, 3, 4))
    assert series.total_paise == 100_000 * RS
    out = emi_outflow([series], rows, [month_period(2026, m) for m in (1, 2, 3, 4)])
    assert out.range_value == 25_000 * RS
    assert [m.emi_paise for m in out.monthly] == [25_000 * RS] * 4


def test_t_emi_02_day_out_of_tolerance_breaks_the_run() -> None:
    # 9 Mar is +4 days from the median day 5: March is not an instalment, so Jan-Feb (2) and
    # Apr (1) are runs shorter than 3 and nothing is detected.
    rows = [
        debit(1, date(2026, 1, 5), 25_000),
        debit(2, date(2026, 2, 5), 25_000),
        debit(3, date(2026, 3, 9), 25_000),
        debit(4, date(2026, 4, 5), 25_000),
    ]
    assert detect_emi_series(rows) == ()


def test_t_emi_03_regular_supplier_without_emi_word_is_not_emi() -> None:
    rows = [debit(m, date(2026, m, 10), 40_000, "NEFT TO SHREE TRADERS") for m in range(1, 7)]
    assert detect_emi_series(rows) == ()


def test_t_emi_04_person_named_emily_is_not_emi() -> None:
    rows = [debit(m, date(2026, m, 1), 15_000, "IMPS TO EMILY D SOUZA") for m in range(1, 7)]
    assert detect_emi_series(rows) == ()


def test_t_emi_05_sip_mandate_is_vetoed_even_with_nach_channel() -> None:
    rows = [
        debit(m, date(2026, m, 7), 5_000, "NACH DR BSE STAR MF SIP", channel=ChannelKind.ECS_NACH)
        for m in range(1, 7)
    ]
    assert detect_emi_series(rows) == ()


def test_t_emi_06_amount_outside_two_percent_is_not_an_instalment() -> None:
    rows = [debit(m, date(2026, m, 5), 25_000) for m in (1, 2, 3)]
    rows.append(debit(4, date(2026, 4, 5), 25_600))  # 2.4 % above the median
    (series,) = detect_emi_series(rows)
    assert series.months == tuple(month_period(2026, m) for m in (1, 2, 3))
    # exactly 2 % is inside (boundary): 25,500 against a median of 25,000
    rows[3] = debit(4, date(2026, 4, 5), 25_500)
    assert len(detect_emi_series(rows)[0].ev_ids) == 4


def test_t_emi_07_month_end_day_is_clamped_in_short_months() -> None:
    days = [date(2026, 1, 31), date(2026, 2, 28), date(2026, 3, 31), date(2026, 4, 30)]
    rows = [debit(k, d, 10_000, "LOAN EMI 4471") for k, d in enumerate(days, start=1)]
    (series,) = detect_emi_series(rows)
    assert len(series.ev_ids) == 4


def test_t_emi_08_nach_channel_alone_is_a_marker() -> None:
    rows = [
        debit(m, date(2026, m, 3), 12_000, "HDFC BANK 7781", channel=ChannelKind.ECS_NACH)
        for m in (1, 2, 3)
    ]
    assert len(detect_emi_series(rows)) == 1
    plain = [debit(m, date(2026, m, 3), 12_000, "HDFC BANK 7781") for m in (1, 2, 3)]
    assert detect_emi_series(plain) == ()


def test_t_emi_09_one_group_two_loans_with_a_gap() -> None:
    months = (1, 2, 3, 6, 7, 8)
    rows = [debit(m, date(2026, m, 5), 25_000) for m in months]
    first, second = detect_emi_series(rows)
    assert first.months[0] == month_period(2026, 1)
    assert second.months == tuple(month_period(2026, m) for m in (6, 7, 8))


def test_t_emi_10_outflow_zero_month_and_half_up_average() -> None:
    rows = [
        debit(1, date(2026, 1, 5), paise=2_500_000),
        debit(2, date(2026, 2, 5), paise=2_500_001),
        debit(3, date(2026, 3, 5), paise=2_500_001),
    ]
    series = detect_emi_series(rows)
    three = [month_period(2026, m) for m in (1, 2, 3)]
    # (2,500,000 + 2,500,001 + 2,500,001) / 3 = 2,500,000.67 -> 2,500,001 (half-up)
    assert emi_outflow(series, rows, three).range_value == 2_500_001
    # a month with no instalment counts as 0, never disappears
    four = [*three, month_period(2026, 4)]
    out = emi_outflow(series, rows, four)
    assert [m.emi_paise for m in out.monthly][-1] == 0
    assert out.range_value == 1_875_001  # 7,500,002 / 4 = 1,875,000.5 -> half-up
    assert out.ev_ids == tuple(r.ev_id for r in rows)


def test_t_emi_11_no_months_is_inconclusive() -> None:
    out = emi_outflow((), (), ())
    assert out.range_value == Inconclusive(InconclusiveReason.INSUFFICIENT_PERIOD, "months")
    assert out.monthly == () and out.ev_ids == ()


def test_t_emi_12_credits_are_never_instalments() -> None:
    rows = [debit(m, date(2026, m, 5), 25_000, direction="CR") for m in (1, 2, 3)]
    assert detect_emi_series(rows) == ()


def test_t_emi_13_parameters_are_checked() -> None:
    rows = _t_emi_01_rows()
    with pytest.raises(FinanceInputError):
        detect_emi_series(rows, min_occurrences=1)
    with pytest.raises(FinanceInputError):
        detect_emi_series(rows, day_tolerance_days=-1)
    with pytest.raises(FinanceInputError):
        detect_emi_series(rows, day_tolerance_days=16)
    with pytest.raises(FinanceInputError):
        detect_emi_series(rows, amount_tolerance_bp=10_001)
    with pytest.raises(FinanceInputError):
        detect_emi_series(rows, min_occurrences=True)  # a bool is not an int here
    with pytest.raises(FinanceInputError):
        emi_outflow((), rows, [month_period(2026, 1).model_copy(update={"kind": "RANGE"})])


def test_t_emi_14_party_key_groups_rows_with_different_narrations() -> None:
    texts = ["NACH DR HDFC LOAN 7781", "ACH DEBIT HDFCBANK", "SI LOAN HDFC"]
    rows = [
        debit(m, date(2026, m, 5), 25_000, texts[m - 1], party="HDFC BANK LTD") for m in (1, 2, 3)
    ]
    (series,) = detect_emi_series(rows)
    assert series.group_key == "P:HDFC BANK LTD"
    assert group_key(rows[0]) == "P:HDFC BANK LTD"


def test_t_emi_15_two_rows_in_one_month_the_nearer_one_counts() -> None:
    rows = [
        debit(1, date(2026, 1, 5), 25_000),
        debit(2, date(2026, 2, 3), 25_000),
        debit(3, date(2026, 2, 5), 25_000),
        debit(4, date(2026, 3, 5), 25_000),
    ]
    (series,) = detect_emi_series(rows)
    assert series.ev_ids == (rows[0].ev_id, rows[2].ev_id, rows[3].ev_id)


def test_t_emi_16_outflow_refuses_rows_it_was_not_given() -> None:
    rows = _t_emi_01_rows()
    series = detect_emi_series(rows)
    with pytest.raises(FinanceInputError):
        emi_outflow(series, rows[:2], [month_period(2026, 1)])
    with pytest.raises(FinanceInputError):  # one row named by two series
        emi_outflow([*series, *series], rows, [month_period(2026, 1)])


def test_t_emi_17_narration_family_drops_reference_tokens() -> None:
    assert narration_family("nach dr hdfc loan 7781 ref99120") == "NACH DR HDFC LOAN"
    assert narration_family("  ACH\tDR  HDFC ") == "ACH DR HDFC"
    assert narration_family("NACH DR HDFC LOAN 7781 REF 99120") == "NACH DR HDFC LOAN"
    assert narration_family("NACH DR HDFC LOAN UTR:HDFC0042") == "NACH DR HDFC LOAN"


# ------------------------------------------------------------------------------ properties

_amounts = st.integers(min_value=1_000 * RS, max_value=500_000 * RS)


@settings(max_examples=60, deadline=None)
@given(st.permutations(list(range(4))), st.integers(min_value=1, max_value=28), _amounts)
def test_p_emi_01_input_order_never_changes_the_result(
    order: list[int], day: int, amount: int
) -> None:
    rows = [debit(m + 1, date(2026, m + 1, day), paise=amount) for m in range(4)]
    shuffled = [rows[i] for i in order]
    assert detect_emi_series(shuffled) == detect_emi_series(rows)


@settings(max_examples=60, deadline=None)
@given(
    st.lists(
        st.tuples(
            st.integers(min_value=1, max_value=12),
            st.integers(min_value=1, max_value=28),
            st.integers(min_value=24_000, max_value=26_000),
            st.sampled_from(["NACH DR HDFC LOAN 1", "NEFT TO SHREE TRADERS", "LOAN EMI 9"]),
        ),
        max_size=30,
    )
)
def test_p_emi_02_every_series_obeys_the_rules(
    raw: list[tuple[int, int, int, str]],
) -> None:
    rows = [
        debit(k, date(2026, month, day), rupees, text)
        for k, (month, day, rupees, text) in enumerate(raw, start=1)
    ]
    found = detect_emi_series(rows)
    seen: set[str] = set()
    by_id = {r.ev_id: r for r in rows}
    for one in found:
        assert isinstance(one, EmiSeries)
        assert len(one.ev_ids) >= 3
        indices = [m.start.year * 12 + m.start.month for m in one.months]
        assert indices == list(range(indices[0], indices[0] + len(indices)))
        assert not seen & set(one.ev_ids)
        seen |= set(one.ev_ids)
        assert one.total_paise == sum(by_id[e].amount_paise for e in one.ev_ids)
    months = [month_period(2026, m) for m in range(1, 13)]
    out = emi_outflow(found, rows, months)
    assert sum(m.emi_paise for m in out.monthly) == sum(s.total_paise for s in found)
