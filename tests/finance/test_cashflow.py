"""Tests for kernel.finance.cashflow (T-CLS-xx, T-FLOW-xx, T-CASH-xx, P-CF-xx).

Golden values are the worked examples of finance_design.md 2.7-2.9 (amounts in rupees x 100).
"""

from __future__ import annotations

import random
from datetime import date, timedelta

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from saakshya.contracts.enums import ChannelKind
from saakshya.contracts.transactions import Transaction
from saakshya.kernel.finance.cashflow import (
    CreditClass,
    cash_deposit_share,
    classify_credits,
    monthly_flows,
    out_of_period,
    range_flows,
)
from saakshya.kernel.finance.numeric import (
    MAX_PAISE,
    FinanceInputError,
    Inconclusive,
    InconclusiveReason,
)
from saakshya.kernel.finance.periods import month_period, range_period
from saakshya.kernel.finance.rows import is_credit, signed_paise

pytestmark = pytest.mark.unit

C = CreditClass
RS = 100  # paise per rupee
S1 = "STMT1"
JUNE = {S1: (date(2026, 6, 1), date(2026, 6, 30))}
APPLICANT = frozenset({"APPLICANT CO"})
PROMOTERS = frozenset({"RAVI KUMAR"})
_counter = iter(range(10**6))
ACCT = "a" * 64  # account_no_hash; calculators read the statement's, not the row's
OTHER_EV = "ev:FFFFFF:T:p999:r999"


def ev_id(k: int) -> str:
    """A valid kind-T evidence id for row number ``k`` (0 <= k < 1,000,000)."""
    page, line = divmod(k, 1000)
    return f"ev:AAAAAA:T:p{page:03d}:r{line:03d}"


def row(
    k: int,
    statement: str,
    when: date,
    direction: str,
    amount_paise: int,
    text: str = "",
    *,
    party: str | None = None,
    channel: str | None = None,
    reversal_of: str | None = None,
    ref: str | None = None,
) -> Transaction:
    return Transaction.model_validate(
        {
            "ev_id": ev_id(k),
            "statement_id": statement,
            "account_holder_key": "HOLDER-1",
            "account_no_hash": ACCT,
            "seq": k,
            "txn_date": when,
            "direction": direction,
            "amount_paise": amount_paise,
            "narration": text,
            "party_key": party,
            "channel": ChannelKind(channel) if channel else None,
            "reversal_of": reversal_of,
            "instrument_ref": ref,
        }
    )


def tx(
    day: int | date,
    direction: str,
    rupees: int,
    text: str = "",
    *,
    party: str | None = None,
    channel: str | None = None,
    reversal_of: str | None = None,
    ref: str | None = None,
    statement: str = S1,
    paise: int | None = None,
) -> Transaction:
    when = day if isinstance(day, date) else date(2026, 6, day)
    return row(
        next(_counter),
        statement,
        when,
        direction,
        paise if paise is not None else rupees * RS,
        text,
        party=party,
        channel=channel,
        reversal_of=reversal_of,
        ref=ref,
    )


def classify(txns: list[Transaction], periods: dict[str, tuple[date, date]] = JUNE) -> dict[str, C]:
    return dict(classify_credits(txns, periods, APPLICANT, PROMOTERS))


# ------------------------------------------------------------------------------ worked example


def _design_month() -> list[Transaction]:
    # finance_design.md 2.7/2.8: credits sales 3,00,000, loan disbursal 50,000, refund 10,000 of an
    # earlier 10,000 debit; debits total 2,50,000 (the 10,000 purchase + 2,40,000 other).
    return [
        tx(3, "DR", 10_000, "POS PURCHASE OFFICE SUPPLIES"),
        tx(5, "CR", 3_00_000, "NEFT FROM SHAKTI TEXTILES"),
        tx(8, "CR", 50_000, "LOAN DISB TL 778812"),
        tx(10, "CR", 10_000, "REFUND OFFICE SUPPLIES"),
        tx(20, "DR", 2_40_000, "RTGS TO VENDOR"),
    ]


def test_t_cls_01_and_t_flow_01_design_note_example() -> None:
    txns = _design_month()
    classes = classify(txns)
    assert sorted(classes.values()) == sorted([C.BUSINESS, C.EX_LOAN_DISBURSAL, C.EX_REVERSAL])
    (june,) = monthly_flows(txns, JUNE, classes)
    assert june.period == month_period(2026, 6)
    assert june.total_inflow == 3_60_000 * RS
    assert june.total_outflow == 2_50_000 * RS
    assert june.net_inflow == 1_10_000 * RS
    assert june.turnover == 3_00_000 * RS


def test_t_cls_02_refund_needs_a_prior_matching_debit_within_30_days() -> None:
    no_debit = [tx(10, "CR", 500, "REFUND")]
    assert classify(no_debit) == {no_debit[0].ev_id: C.BUSINESS}
    # Debit exactly 30 days before (1 May -> 31 May) is inside the window; 31 days is outside.
    periods = {S1: (date(2026, 5, 1), date(2026, 6, 30))}
    inside = [tx(date(2026, 5, 1), "DR", 500), tx(date(2026, 5, 31), "CR", 500, "REFUND")]
    outside = [tx(date(2026, 5, 1), "DR", 500), tx(date(2026, 6, 1), "CR", 500, "REFUND")]
    assert classify(inside, periods)[inside[1].ev_id] is C.EX_REVERSAL
    assert classify(outside, periods)[outside[1].ev_id] is C.BUSINESS
    # Different instrument reference: not the same payment even with equal amounts.
    refs = [tx(2, "DR", 500, ref="UTR1"), tx(4, "CR", 500, "REV", ref="UTR2")]
    assert classify(refs)[refs[1].ev_id] is C.BUSINESS
    same_ref = [tx(2, "DR", 400, ref="UTR1"), tx(4, "CR", 500, "REV", ref="UTR1")]
    assert classify(same_ref)[same_ref[1].ev_id] is C.EX_REVERSAL  # ref match, partial amount
    later_debit = [tx(4, "CR", 500, "REFUND"), tx(9, "DR", 500)]
    assert classify(later_debit)[later_debit[0].ev_id] is C.BUSINESS  # debit must come first
    other_statement = [tx(2, "DR", 500, statement="STMT2"), tx(4, "CR", 500, "REFUND")]
    periods2 = {S1: JUNE[S1], "STMT2": JUNE[S1]}
    assert classify(other_statement, periods2)[other_statement[1].ev_id] is C.BUSINESS


@pytest.mark.parametrize(
    ("credit", "expected"),
    [
        (lambda: tx(5, "CR", 100, "IMPS FROM OWN A/C", party="APPLICANT CO"), C.EX_OWN_TRANSFER),
        (lambda: tx(5, "CR", 100, "CHQ DEP", reversal_of=OTHER_EV), C.EX_REVERSAL),
        (lambda: tx(5, "CR", 100, "SB INT CREDITED"), C.EX_INTEREST),
        (lambda: tx(5, "CR", 100, "NEFT CAPITAL INTRO", party="RAVI KUMAR"), C.EX_PROMOTER_CAPITAL),
        (lambda: tx(date(2026, 7, 1), "CR", 100, "NEFT SALES"), C.EX_OUT_OF_PERIOD),
        # first match wins: an own-account transfer that also says LOAN DISB is OWN_TRANSFER
        (lambda: tx(5, "CR", 100, "LOAN DISB", party="APPLICANT CO"), C.EX_OWN_TRANSFER),
        # a POSSIBLE (not exact) promoter name stays business; Fraud reports it separately
        (lambda: tx(5, "CR", 100, "NEFT", party="RAVI KUMAAR"), C.BUSINESS),
    ],
)
def test_t_cls_03_to_08_rules(credit: object, expected: C) -> None:
    assert callable(credit)
    txn = credit()
    assert classify([txn]) == {txn.ev_id: expected}


def test_t_cls_09_hostile_narration_is_business_not_a_crash() -> None:
    # NULs, a Cyrillic look-alike "C" and newlines, within the contract's 512-character cap.
    txn = tx(5, "CR", 100, "\x00" * 400 + "\u0421ASH DEP" + "\n" * 50)
    assert classify([txn]) == {txn.ev_id: C.BUSINESS}
    with pytest.raises(ValidationError):  # longer narrations never reach the kernel
        tx(5, "CR", 100, "\x00" * 3000)


def test_t_cls_10_programmer_errors() -> None:
    with pytest.raises(FinanceInputError, match="unknown statement_id"):
        classify([tx(5, "CR", 100, statement="NOPE")])
    with pytest.raises(FinanceInputError, match="unknown statement_id"):
        classify([tx(5, "DR", 100, statement="NOPE")])
    a = tx(5, "CR", 100)
    with pytest.raises(FinanceInputError, match="duplicate ev_id"):
        classify([a, a])
    with pytest.raises(FinanceInputError, match="without a class"):
        monthly_flows([a], JUNE, {})
    with pytest.raises(FinanceInputError, match="without a class"):
        cash_deposit_share([a], {})


# ------------------------------------------------------------------------------ flows


def test_t_flow_06_and_08_months_without_transactions_get_zeros() -> None:
    periods = {S1: (date(2026, 6, 15), date(2026, 8, 31))}
    txns = [tx(date(2026, 6, 20), "CR", 1000), tx(date(2026, 8, 3), "DR", 400)]
    months = monthly_flows(txns, periods, classify(txns, periods))
    assert [m.period.label for m in months] == ["2026-06", "2026-07", "2026-08"]
    july = months[1]
    assert (july.total_inflow, july.total_outflow, july.turnover) == (0, 0, 0)
    total = range_flows(months, range_period(date(2026, 6, 15), date(2026, 8, 31)))
    assert total.net_inflow == (1000 - 400) * RS


def test_t_flow_05_no_statements_gives_no_months() -> None:
    assert monthly_flows([], {}, {}) == ()


def test_t_flow_07_and_09_single_one_paise_transaction() -> None:
    txn = tx(5, "CR", 0, paise=1)
    (june,) = monthly_flows([txn], JUNE, classify([txn]))
    assert (june.total_inflow, june.turnover, june.business_ev_ids) == (1, 1, (txn.ev_id,))


def test_t_flow_12_out_of_period_transactions_are_listed_not_counted() -> None:
    periods = {S1: (date(2026, 6, 15), date(2026, 6, 30))}
    early = tx(date(2026, 6, 14), "DR", 999)  # before the statement's stated start
    stray = tx(date(2026, 9, 1), "DR", 5)  # in a month that is not reported at all
    inside = tx(date(2026, 6, 16), "CR", 100)
    txns = [early, stray, inside]
    (june,) = monthly_flows(txns, periods, classify(txns, periods))
    assert june.total_outflow == 0
    assert june.out_of_period_ev_ids == (early.ev_id,)
    assert out_of_period(txns, periods) == (early.ev_id, stray.ev_id)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"amount_paise": 0},
        {"amount_paise": -1},
        {"amount_paise": MAX_PAISE + 1},
        {"direction": "XX"},
        {"seq": -1},
        {"ev_id": ""},
        {"ev_id": "ev:1"},
        # contracts 0.2.3 (N1, strict ints): True is not 1 paise; a str or float is not paise.
        {"amount_paise": True},
        {"amount_paise": False},
        {"amount_paise": "1"},
        {"amount_paise": 1.0},
        {"balance_after_paise": True},
    ],
)
def test_t_flow_10_invalid_transactions_are_rejected_by_the_contract(
    kwargs: dict[str, object],
) -> None:
    # Since contracts v0.2 the Transaction validators reject these before the kernel sees them.
    # The bool gap (amount_paise=True coerced to 1) is closed since contracts 0.2.3 (N1); the
    # bool, str and float cases above are its regression tests (reproduction of 2 Dec 2026).
    base: dict[str, object] = {
        "ev_id": ev_id(0),
        "statement_id": S1,
        "account_holder_key": "HOLDER-1",
        "account_no_hash": ACCT,
        "seq": 0,
        "txn_date": date(2026, 6, 1),
        "direction": "CR",
        "amount_paise": 1,
        "narration": "",
    }
    base.update(kwargs)
    with pytest.raises(ValidationError):
        Transaction.model_validate(base)


def test_t_flow_13_signed_paise() -> None:
    assert signed_paise(tx(1, "CR", 5)) == 500
    assert signed_paise(tx(1, "DR", 5)) == -500


# ------------------------------------------------------------------------------ cash share


def test_t_cash_01_design_note_example() -> None:
    # Business credits 50,00,000 of which cash 12,50,000 -> 2500 bp. A promoter's cash deposit
    # (capital, not turnover) must not count in either total.
    txns = [
        tx(3, "CR", 12_50_000, "CASH DEP BRANCH 0042"),
        tx(9, "CR", 20_00_000, "NEFT FROM SHAKTI TEXTILES"),
        tx(15, "CR", 17_50_000, "UPI COLLECTIONS"),
        tx(20, "CR", 5_00_000, "CASH DEP", party="RAVI KUMAR"),
    ]
    result = cash_deposit_share(txns, classify(txns))
    assert result.share == 2500
    assert (result.cash_paise, result.business_paise) == (12_50_000 * RS, 50_00_000 * RS)
    assert result.cash_ev_ids == (txns[0].ev_id,)


def test_t_cash_02_no_business_credits_is_inconclusive() -> None:
    txns = [tx(3, "DR", 100), tx(4, "CR", 100, "SB INT")]
    result = cash_deposit_share(txns, classify(txns))
    assert result.share == Inconclusive(InconclusiveReason.ZERO_DENOMINATOR, "whole_paise")


def test_t_cash_03_false_friends_are_not_cash() -> None:
    txns = [tx(3, "CR", 1_00_000, "NEFT CASHEW TRADERS"), tx(4, "CR", 1_00_000, "CASH DEP")]
    assert cash_deposit_share(txns, classify(txns)).share == 5000


def test_t_cash_04_all_cash_including_channel_only() -> None:
    txns = [tx(3, "CR", 700, "CDM 0091"), tx(4, "CR", 300, "SELF", channel="CASH")]
    assert cash_deposit_share(txns, classify(txns)).share == 10000


# ------------------------------------------------------------------------------ properties

VOCAB = [
    "NEFT FROM BUYER",
    "UPI COLLECTION",
    "CASH DEP 0042",
    "REFUND",
    "REV NEFT",
    "LOAN DISB TL",
    "SB INT",
    "RTGS TO SUPPLIER",
    "CASHEW TRADERS",
    "",
]
PARTIES = [None, "APPLICANT CO", "RAVI KUMAR", "BUYER A", "SUPPLIER B"]
PERIODS = {
    S1: (date(2026, 4, 1), date(2026, 9, 30)),
    "STMT2": (date(2026, 7, 10), date(2026, 12, 5)),
}

txn_specs = st.lists(
    st.tuples(
        st.integers(min_value=0, max_value=280),  # day offset from 15 Mar 2026
        st.sampled_from(["CR", "DR"]),
        st.integers(min_value=1, max_value=10**9),
        st.sampled_from(VOCAB),
        st.sampled_from(PARTIES),
        st.sampled_from([S1, "STMT2"]),
    ),
    max_size=40,
)


def _build(specs: list[tuple[int, str, int, str, str | None, str]]) -> list[Transaction]:
    return [
        row(
            i,
            stmt,
            date(2026, 3, 15) + timedelta(days=offset),
            direction,
            amount,
            text,
            party=party,
        )
        for i, (offset, direction, amount, text, party, stmt) in enumerate(specs)
    ]


def _everything(txns: list[Transaction]) -> tuple[object, ...]:
    classes = classify_credits(txns, PERIODS, APPLICANT, PROMOTERS)
    return (
        dict(classes),
        monthly_flows(txns, PERIODS, classes),
        cash_deposit_share(txns, classes),
        out_of_period(txns, PERIODS),
    )


@settings(max_examples=200, deadline=None, database=None)
@given(txn_specs, st.integers(min_value=0, max_value=2**32))
def test_p_cf_01_and_03_shuffled_input_gives_identical_output(specs: list, seed: int) -> None:
    txns = _build(specs)
    shuffled = list(txns)
    random.Random(seed).shuffle(shuffled)
    assert _everything(txns) == _everything(shuffled) == _everything(txns)


@settings(max_examples=200, deadline=None, database=None)
@given(txn_specs)
def test_p_cf_02_months_partition_the_in_period_totals(specs: list) -> None:
    txns = _build(specs)
    classes = classify_credits(txns, PERIODS, APPLICANT, PROMOTERS)
    months = monthly_flows(txns, PERIODS, classes)
    total = range_flows(months, range_period(date(2026, 4, 1), date(2026, 12, 5)))
    excluded = set(out_of_period(txns, PERIODS))
    counted = [t for t in txns if t.ev_id not in excluded]
    assert total.total_inflow == sum(t.amount_paise for t in counted if is_credit(t))
    assert total.total_outflow == sum(t.amount_paise for t in counted if not is_credit(t))
    assert total.turnover == sum(
        t.amount_paise for t in counted if is_credit(t) and classes[t.ev_id] is C.BUSINESS
    )
    assert total.turnover <= total.total_inflow
