"""Tests for bounces (T-BNC-xx), ABB (T-ABB-xx), de-duplication (T-DEDUP-xx) and the return rules.

Golden values are the worked examples of finance_design.md 2.10, 2.13 and section 4, by hand.
"""

from __future__ import annotations

import hashlib
import random
from datetime import date, timedelta

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from saakshya.contracts.parsed import BankStatement
from saakshya.contracts.transactions import Transaction
from saakshya.kernel.finance import narration as n
from saakshya.kernel.finance.balances import average_daily_balance
from saakshya.kernel.finance.bounces import ReturnKind, bounce_count, bounce_events
from saakshya.kernel.finance.dedupe import dedupe_overlapping
from saakshya.kernel.finance.numeric import (
    MAX_PAISE,
    FinanceInputError,
    Inconclusive,
    InconclusiveReason,
)

pytestmark = pytest.mark.unit
RS = 100
_ids = iter(range(10**6))
_named: dict[str, str] = {}


def _ev_for(k: int) -> str:
    page, line = divmod(k, 1000)
    return f"ev:AAAAAA:T:p{page:03d}:r{line:03d}"


def ev(label: str) -> str:
    """The valid kind-T ev id standing for a readable test label (same label, same id)."""
    if label not in _named:
        _named[label] = _ev_for(next(_ids))
    return _named[label]


def doc(label: str) -> str:
    """A valid document ev id whose sort order equals the label's (labels of 1-3 ASCII chars):
    the hex of each byte keeps byte order, so ``doc("0") < doc("A") < doc("Z")``."""
    return f"ev:{label.encode().hex().upper().ljust(6, '0')}:P:p000:r000"


def stmt_id(label: str) -> str:
    """The valid `BankStatement.statement_id` standing for a readable test label (same label,
    same id), same technique as `ev`/`doc`/`acct`. An empty label passes through unchanged, so a
    test deliberately probing an empty `statement_id` still does."""
    if not label:
        return label
    digest = hashlib.sha256(label.encode()).hexdigest()[:6].upper()
    return f"STMT-{digest}-01"


def acct(name: str) -> str:
    """The account_no_hash standing for a readable account name."""
    return hashlib.sha256(name.encode()).hexdigest()


def tx(
    when: date,
    direction: str,
    paise: int,
    text: str = "",
    *,
    stmt: str = "S1",
    bal: int | None = None,
    ref: str | None = None,
    seq: int | None = None,
    ev: str | None = None,
) -> Transaction:
    k = next(_ids)
    return Transaction.model_validate(
        {
            "ev_id": ev or _ev_for(k),
            "statement_id": stmt_id(stmt),
            "account_holder_key": "HOLDER-1",
            "account_no_hash": acct("ACC1"),
            "seq": k if seq is None else seq,
            "txn_date": when,
            "direction": direction,
            "amount_paise": paise,
            "narration": text,
            "balance_after_paise": bal,
            "instrument_ref": ref,
        }
    )


def meta(
    sid: str,
    start: date,
    end: date,
    *,
    account: str = "ACC1",
    opening: int | None = None,
    doc_label: str | None = None,
    role: str = "APPLICANT",
) -> BankStatement:
    """A statement header; ``acct`` and ``doc_label`` are readable names mapped to valid ids.
    The account type is OD so overdraft (negative) balances are legal in the tests."""
    return BankStatement.model_validate(
        {
            "statement_id": stmt_id(sid),
            "doc_ev_id": doc(doc_label or sid),
            "account_holder_key": "HOLDER-1",
            "account_no_hash": acct(account),
            "holder_role": role,
            "account_type": "OD",
            "period_start": start,
            "period_end": end,
            "opening_balance_paise": opening,
        }
    )


# ------------------------------------------------------------------------------ return rules

RETURN_CASES = [
    ("CHQ RET 000123 INSUFF FUNDS", True),
    ("NACH RTN INSUFF BAL", True),
    ("ECS RETURN UMRN 7781", True),
    ("ACH DR RETURN", True),
    ("RETURN CHGS 590", True),
    ("I/W CHQ RTN 000451", True),
    ("O/W RTN 4471", True),
    ("CHEQUE BOUNCED", True),
    ("CHQ DISHONOURED", True),
    ("INSUFFICIENT BALANCE", True),
    ("RETURN GIFTS PVT LTD", False),
    ("TAX RETURN FILING FEES", False),
    ("RETURNABLE DEPOSIT", False),
    ("RETAIL SALES", False),
    ("RTGS TO SUPPLIER", False),
    ("BOUNCY CASTLE RENTALS", False),
    ("RET SHOP PURCHASE", False),
]


@pytest.mark.parametrize(("text", "expected"), RETURN_CASES)
def test_t_nar_04_return_rule_and_false_friends(text: str, expected: bool) -> None:
    assert n.is_return(text) is expected


def test_t_nar_05_return_kind_wording() -> None:
    assert n.matches(n.RECEIVED_CHEQUE_RETURN, "O/W CHQ RET 4471")
    assert n.matches(n.RECEIVED_CHEQUE_RETURN, "CHQ DEP RET 991")
    assert n.matches(n.OWN_PAYMENT_RETURN, "I/W CHQ RTN 451")
    assert n.matches(n.OWN_PAYMENT_RETURN, "NACH RTN")
    assert not n.matches(n.RECEIVED_CHEQUE_RETURN, "I/W CHQ RTN 451")


# ------------------------------------------------------------------------------ bounces

H1 = {stmt_id("S1"): (date(2026, 1, 1), date(2026, 6, 30))}


def _design_bounces() -> list[Transaction]:
    # finance_design.md 2.10: Jan NACH return + its charges (1 event, own, explicit);
    # Mar cheque return without I/W wording (1 event, own, ambiguous);
    # Apr O/W return of a cheque the applicant deposited (received, not counted); two decoys.
    return [
        tx(date(2026, 1, 10), "DR", 25_000 * RS, "NACH RTN INSUFF BAL"),
        tx(date(2026, 1, 10), "DR", 590 * RS, "RETURN CHGS 590"),
        tx(date(2026, 3, 3), "DR", 50_000 * RS, "CHQ RET 000123 INSUFFICIENT FUNDS", ref="000123"),
        tx(date(2026, 4, 7), "DR", 20_000 * RS, "O/W CHQ RET 4471 FUNDS INSUFFICIENT"),
        tx(date(2026, 5, 2), "DR", 1_500 * RS, "TAX RETURN FILING FEES"),
        tx(date(2026, 5, 9), "CR", 9_000 * RS, "RETURN GIFTS PVT LTD"),
    ]


def test_t_bnc_01_design_note_example() -> None:
    result = bounce_count(_design_bounces(), H1, 6)
    assert result.count == 2
    assert (result.received_count, result.ambiguous_count) == (1, 1)
    assert len(result.events) == 3
    assert len(result.events[0].ev_ids) == 2  # NACH return + charges = one event
    assert result.events[0].kind is ReturnKind.OWN_PAYMENT and result.events[0].explicit
    assert result.events[2].kind is ReturnKind.RECEIVED_CHEQUE
    assert (result.status, result.months_used) == ("OK", 6)
    assert result.window is not None and result.window.label == "2026-01-01..2026-06-30"


def test_t_bnc_02_only_the_last_six_full_months_count() -> None:
    periods = {stmt_id("S1"): (date(2026, 1, 1), date(2026, 8, 31))}
    txns = [
        tx(date(2026, 1, 5), "DR", 100, "NACH RTN"),  # outside the Mar-Aug window
        tx(date(2026, 3, 1), "DR", 100, "NACH RTN"),  # first day of the window
    ]
    result = bounce_count(txns, periods, 6)
    assert result.count == 1
    assert result.window is not None and result.window.label == "2026-03-01..2026-08-31"


def test_t_bnc_04_partial_and_inconclusive_windows() -> None:
    short = bounce_count([], {stmt_id("S1"): (date(2026, 1, 1), date(2026, 3, 31))}, 6)
    assert (short.count, short.status, short.months_used) == (0, "PARTIAL", 3)
    gap = {
        stmt_id("S1"): (date(2026, 1, 1), date(2026, 2, 28)),
        stmt_id("S2"): (date(2026, 4, 1), date(2026, 7, 31)),
    }
    assert bounce_count([], gap, 6).status == "PARTIAL"  # March is a gap inside the window
    none = bounce_count([], {stmt_id("S1"): (date(2026, 1, 5), date(2026, 1, 31))}, 6)
    assert none.status == "INCONCLUSIVE"
    assert none.count == Inconclusive(InconclusiveReason.MISSING_INPUT, "full_months")


def test_t_bnc_05_grouping_rules() -> None:
    d = date(2026, 2, 3)
    charge_alone = [tx(d, "DR", 590, "RETURN CHGS")]
    (event,) = bounce_events(charge_alone)
    assert event.kind is ReturnKind.OWN_PAYMENT and not event.explicit
    by_ref = [
        tx(d, "DR", 100, "I/W CHQ RTN", ref="77"),
        tx(date(2026, 2, 4), "DR", 5, "RET CHG", ref="77"),
    ]
    assert len(bounce_events(by_ref)) == 1  # charge with the same reference joins the event
    other_statement = [tx(d, "DR", 100, "NACH RTN"), tx(d, "DR", 590, "RETURN CHGS", stmt="S2")]
    assert len(bounce_events(other_statement)) == 2  # charges never cross statements
    two_returns = [tx(d, "DR", 100, "NACH RTN"), tx(d, "DR", 200, "NACH RTN")]
    assert len(bounce_events(two_returns)) == 2  # different amounts, no reference: two events


def test_t_bnc_06_programmer_errors() -> None:
    with pytest.raises(FinanceInputError):
        bounce_count([], H1, 0)
    with pytest.raises(FinanceInputError):
        bounce_count([tx(date(2026, 2, 1), "DR", 1, stmt="NOPE")], H1, 6)
    out_of_period = tx(date(2026, 7, 2), "DR", 1, "NACH RTN")  # S1 ends 30 Jun
    assert bounce_count([out_of_period], H1, 6).count == 0


@settings(max_examples=100, deadline=None, database=None)
@given(st.integers(min_value=0, max_value=2**32))
def test_p_bnc_01_shuffle_invariance(seed: int) -> None:
    txns = list(_design_bounces_fixed)
    random.Random(seed).shuffle(txns)
    assert bounce_count(txns, H1, 6) == bounce_count(_design_bounces_fixed, H1, 6)


_design_bounces_fixed = _design_bounces()


def test_t_bnc_07_a_charge_row_with_its_own_reference_joins_the_return_it_belongs_to() -> None:
    """T-BNC-07: most banks print a new reference on every row, so the charge has another one than the
    returned cheque. One returned cheque with its charge is one event, not two."""
    day = date(2026, 1, 11)
    one = [
        tx(day, "CR", 4_00_000, "I/W CHQ RTN 004514 FUNDS INSUFFICIENT", ref="700101"),
        tx(day, "DR", 590 * RS, "CHQ RTN CHGS 004514", ref="700102"),
    ]
    assert [e.kind for e in bounce_events(one)] == [ReturnKind.OWN_PAYMENT]
    two = [
        *one,
        tx(day, "CR", 5_00_000, "I/W CHQ RTN 004515 FUNDS INSUFFICIENT", ref="700103"),
        tx(day, "DR", 590 * RS, "CHQ RTN CHGS 004515", ref="700104"),
    ]
    assert len(bounce_events(two)) == 2
    alone = [tx(day, "DR", 590 * RS, "CHQ RTN CHGS 004514", ref="700102")]
    assert len(bounce_events(alone)) == 1  # a bank only charges for a return that happened


# ------------------------------------------------------------------------------ ABB


def test_t_abb_01_design_note_example() -> None:
    # 1-5 Jun, opening Rs 10,000; 2 Jun +5,000 (15,000) then -2,000 (13,000); 4 Jun -8,000 (5,000).
    # Daily closings 10,000 13,000 13,000 5,000 5,000 -> 46,000 / 5 = Rs 9,200.
    s = meta("S1", date(2026, 6, 1), date(2026, 6, 5), opening=10_000 * RS)
    txns = [
        tx(date(2026, 6, 2), "CR", 5_000 * RS, bal=15_000 * RS, seq=1),
        tx(date(2026, 6, 2), "DR", 2_000 * RS, bal=13_000 * RS, seq=2),
        tx(date(2026, 6, 4), "DR", 8_000 * RS, bal=5_000 * RS, seq=3),
    ]
    result = average_daily_balance([s], txns)
    assert result.value == 920_000
    assert (result.covered_days, result.excluded_days, result.status, result.source) == (
        5,
        0,
        "OK",
        "STATED",
    )


def test_t_abb_02_window_dressing_spike_barely_moves_abb() -> None:
    # Rs 10,000 for 29 days, Rs 5,00,000 on day 30: (290,000 + 500,000) / 30 = 26,333.33 rupees
    # = 2,633,333.33 paise -> 2,633,333. (The month-end method would say Rs 5,00,000.)
    s = meta("S1", date(2026, 6, 1), date(2026, 6, 30), opening=10_000 * RS)
    spike = tx(date(2026, 6, 30), "CR", 4_90_000 * RS, bal=5_00_000 * RS)
    assert average_daily_balance([s], [spike]).value == 2_633_333


def test_t_abb_03_half_up_rounding() -> None:
    two_days = meta("S1", date(2026, 6, 1), date(2026, 6, 2), opening=1)
    assert average_daily_balance([two_days], [tx(date(2026, 6, 2), "CR", 1, bal=2)]).value == 2
    three = meta("S1", date(2026, 6, 1), date(2026, 6, 3), opening=1)
    assert average_daily_balance([three], [tx(date(2026, 6, 3), "CR", 1, bal=2)]).value == 1


def test_t_abb_04_overdraft_is_negative_and_rounds_away_from_zero() -> None:
    s = meta("S1", date(2026, 6, 1), date(2026, 6, 2), opening=-2)
    assert average_daily_balance([s], [tx(date(2026, 6, 2), "DR", 1, bal=-3)]).value == -3  # -2.5


def test_t_abb_05_leap_february() -> None:
    s = meta("S1", date(2028, 2, 1), date(2028, 2, 29), opening=100)
    result = average_daily_balance([s], [])
    assert (result.value, result.covered_days) == (100, 29)


def test_t_abb_06_derived_balances() -> None:
    s = meta("S1", date(2026, 6, 1), date(2026, 6, 2), opening=1000)
    result = average_daily_balance([s], [tx(date(2026, 6, 2), "CR", 500)])  # no printed balance
    assert (result.value, result.source) == (1250, "DERIVED")  # (1000 + 1500) / 2


def test_t_abb_07_missing_opening_balance() -> None:
    s = meta("S1", date(2026, 6, 1), date(2026, 6, 2))
    no_balance = average_daily_balance([s], [tx(date(2026, 6, 2), "CR", 500)])
    assert no_balance.value == Inconclusive(
        InconclusiveReason.MISSING_INPUT, "opening_balance_paise"
    )
    assert no_balance.status == "INCONCLUSIVE"
    # Opening derived from the first row: 1300 - 300 = 1000; days 1000, 1300 -> 1150.
    derived = average_daily_balance([s], [tx(date(2026, 6, 2), "CR", 300, bal=1300)])
    assert derived.value == 1150
    assert average_daily_balance([s], []).status == "INCONCLUSIVE"  # no rows, no opening


def test_t_abb_08_inconsistent_stated_balance_is_used_as_printed() -> None:
    s = meta("S1", date(2026, 6, 1), date(2026, 6, 2), opening=1000)
    result = average_daily_balance([s], [tx(date(2026, 6, 2), "CR", 500, bal=9_999)])
    assert result.value == 5500  # (1000 + 9999) / 2 = 5499.5 -> 5500; Intake flags BALANCE_BREAK


def test_t_abb_09_last_seq_of_the_day_closes_it() -> None:
    s = meta("S1", date(2026, 6, 1), date(2026, 6, 1), opening=0)
    rows = [
        tx(date(2026, 6, 1), "CR", 10, bal=10, seq=1),
        tx(date(2026, 6, 1), "CR", 20, bal=30, seq=2),
        tx(date(2026, 6, 1), "DR", 5, bal=25, seq=3),
    ]
    assert average_daily_balance([s], list(reversed(rows))).value == 25


def test_t_abb_10_several_accounts_and_gaps() -> None:
    a = meta("SA", date(2026, 6, 1), date(2026, 6, 4), account="A", opening=100)
    b = meta("SB", date(2026, 6, 3), date(2026, 6, 6), account="B", opening=50)
    combined = average_daily_balance([a, b], [])
    assert (combined.value, combined.covered_days, combined.excluded_days, combined.status) == (
        150,
        2,
        4,
        "PARTIAL",
    )
    only_a = average_daily_balance([a, b], [], account_no_hash=acct("A"))
    assert (only_a.value, only_a.status) == (100, "OK")
    gap = [
        meta("S1", date(2026, 6, 1), date(2026, 6, 2), opening=100),
        meta("S2", date(2026, 6, 5), date(2026, 6, 6), opening=100),
    ]
    assert average_daily_balance(gap, []).excluded_days == 2


def test_t_abb_11_overlapping_statements_prefer_first_document() -> None:
    first = meta("A", date(2026, 6, 1), date(2026, 6, 3), opening=100, doc_label="1")
    second = meta("B", date(2026, 6, 2), date(2026, 6, 4), opening=999, doc_label="2")
    # Days 1-3 from A (100 each), day 4 from B (999): 1299 / 4 = 324.75 -> 325.
    assert average_daily_balance([second, first], []).value == 325


def test_t_abb_12_failures() -> None:
    promoter = meta("P", date(2026, 6, 1), date(2026, 6, 2), opening=5, role="PROMOTER")
    assert average_daily_balance([promoter], []).status == "INCONCLUSIVE"
    a = meta("SA", date(2026, 6, 1), date(2026, 6, 2), account="A", opening=1)
    b = meta("SB", date(2026, 7, 1), date(2026, 7, 2), account="B", opening=1)
    disjoint = average_daily_balance([a, b], [])
    assert disjoint.value == Inconclusive(InconclusiveReason.MISSING_INPUT, "common_days")
    with pytest.raises(FinanceInputError):
        average_daily_balance([a], [tx(date(2026, 6, 1), "CR", 1, stmt="NOPE")])
    huge = meta("S1", date(2026, 6, 1), date(2026, 6, 2), opening=MAX_PAISE)
    over = average_daily_balance([huge], [tx(date(2026, 6, 2), "CR", 1)])
    assert over.value == Inconclusive(InconclusiveReason.OVERFLOW, "balance")
    # Impossible headers are rejected by the contract validators since v0.2. The bool gap
    # (opening_balance_paise=True coerced to 1) is closed since contracts 0.2.3 (N1); the
    # True / False cases below are its regression tests (reproduction of 2 Dec 2026).
    with pytest.raises(ValidationError):
        meta("S1", date(2026, 6, 2), date(2026, 6, 1))
    with pytest.raises(ValidationError):
        meta("", date(2026, 6, 1), date(2026, 6, 2))
    for flag in (True, False):
        with pytest.raises(ValidationError, match="opening_balance_paise"):
            meta("S1", date(2026, 6, 1), date(2026, 6, 2), opening=flag)


# ------------------------------------------------------------------------------ de-duplication


def _overlap_case() -> tuple[list[BankStatement], list[Transaction]]:
    s_a = meta("SA", date(2026, 4, 1), date(2026, 6, 30), doc_label="A")
    s_b = meta("SB", date(2026, 6, 1), date(2026, 8, 31), doc_label="B")
    june = {
        "when": date(2026, 6, 10),
        "direction": "CR",
        "paise": 5000,
        "text": "NEFT X",
        "bal": 9000,
    }
    rows = [
        tx(date(2026, 4, 2), "CR", 100, "NEFT A", stmt="SA", ev=ev("A:apr")),
        tx(**june, stmt="SA", ev=ev("A:jun")),  # type: ignore[arg-type]
        tx(**june, stmt="SB", ev=ev("B:jun")),  # type: ignore[arg-type]
        tx(date(2026, 7, 3), "DR", 70, "RTGS", stmt="SB", ev=ev("B:jul")),
    ]
    return [s_a, s_b], rows


def test_t_dedup_01_row_in_two_overlapping_statements_is_counted_once() -> None:
    statements, rows = _overlap_case()
    result = dedupe_overlapping(statements, rows)
    assert [t.ev_id for t in result.kept] == [ev("A:apr"), ev("A:jun"), ev("B:jul")]
    assert dict(result.dropped) == {ev("B:jun"): ev("A:jun")}


def test_t_dedup_02_identical_rows_use_max_not_sum() -> None:
    s_a = meta("SA", date(2026, 6, 1), date(2026, 6, 30), doc_label="A")
    s_b = meta("SB", date(2026, 6, 1), date(2026, 6, 30), doc_label="B")
    d = date(2026, 6, 5)
    a_rows = [tx(d, "DR", 300, "UPI TEA", stmt="SA"), tx(d, "DR", 300, "UPI TEA", stmt="SA")]
    b_rows = [tx(d, "DR", 300, "UPI TEA", stmt="SB") for _ in range(3)]
    result = dedupe_overlapping([s_a, s_b], a_rows + b_rows)
    assert len(result.kept) == 3  # max(2, 3) = 3
    assert len(result.dropped) == 2


def test_t_dedup_03_other_accounts_and_uncovered_dates_are_kept() -> None:
    s_a = meta("SA", date(2026, 6, 1), date(2026, 6, 15), account="A", doc_label="A")
    s_b = meta("SB", date(2026, 6, 1), date(2026, 6, 30), account="B", doc_label="B")
    s_c = meta("SC", date(2026, 6, 1), date(2026, 6, 30), account="A", doc_label="C")
    d = date(2026, 6, 5)
    rows = [
        tx(d, "CR", 1, "X", stmt="SA"),
        tx(d, "CR", 1, "X", stmt="SB"),  # same content, other account: kept
        tx(date(2026, 6, 20), "CR", 1, "X", stmt="SC"),  # date not covered by SA: kept
    ]
    assert len(dedupe_overlapping([s_a, s_b, s_c], rows).kept) == 3


def test_t_dedup_04_document_order_decides_which_copy_is_kept() -> None:
    statements, rows = _overlap_case()
    swapped = [
        meta("SA", date(2026, 4, 1), date(2026, 6, 30), doc_label="Z"),
        meta("SB", date(2026, 6, 1), date(2026, 8, 31), doc_label="0"),
    ]
    assert dict(dedupe_overlapping(swapped, rows).dropped) == {ev("A:jun"): ev("B:jun")}
    with pytest.raises(FinanceInputError, match="duplicate statement_id"):
        dedupe_overlapping([statements[0], statements[0]], rows)
    with pytest.raises(FinanceInputError, match="unknown statement_id"):
        dedupe_overlapping([statements[0]], rows)


@pytest.mark.parametrize(
    "copies",
    [(1, 1, 1), (1,) * 4, (1,) * 5, (1,) * 6, (2, 3, 1)],
    ids=lambda copies: "-".join(map(str, copies)),
)
def test_t_dedup_05_many_overlapping_statements_keep_the_largest_count(
    copies: tuple[int, ...],
) -> None:
    """T-DEDUP-05: the max rule holds for any number of statements, not only for two."""
    names = [f"S{i}" for i in range(len(copies))]
    statements = [
        meta(name, date(2026, 6, 1), date(2026, 6, 30), doc_label=str(i))
        for i, name in enumerate(names)
    ]
    rows = [
        tx(date(2026, 6, 5), "DR", 300, "UPI TEA", stmt=name)
        for name, count in zip(names, copies, strict=True)
        for _ in range(count)
    ]
    result = dedupe_overlapping(statements, rows)
    assert len(result.kept) == max(copies)
    assert len(result.dropped) == sum(copies) - max(copies)
    assert set(result.dropped.values()) <= {t.ev_id for t in result.kept}


@settings(max_examples=150, deadline=None, database=None)
@given(
    st.lists(
        st.tuples(
            st.integers(min_value=0, max_value=40),
            st.sampled_from(["SA", "SB", "SC"]),
            st.integers(min_value=1, max_value=3),
        ),
        max_size=30,
    ),
    st.integers(min_value=0, max_value=2**32),
)
def test_p_cf_04_dedupe_is_idempotent_and_order_independent(
    specs: list[tuple[int, str, int]], seed: int
) -> None:
    statements = [
        meta("SA", date(2026, 6, 1), date(2026, 6, 30), doc_label="A"),
        meta("SB", date(2026, 6, 15), date(2026, 7, 15), doc_label="B"),
        meta("SC", date(2026, 6, 1), date(2026, 7, 31), account="OTHER", doc_label="C"),
    ]
    rows = [
        tx(date(2026, 6, 1) + timedelta(days=off), "CR", amt, "X", stmt=sid, seq=i)
        for i, (off, sid, amt) in enumerate(specs)
    ]
    first = dedupe_overlapping(statements, rows)
    shuffled = list(rows)
    random.Random(seed).shuffle(shuffled)
    assert dedupe_overlapping(statements, shuffled) == first  # order-independent
    assert dedupe_overlapping(statements, rows) == first  # deterministic on replay
    assert len(first.kept) + len(first.dropped) == len(rows)  # nothing lost silently
    # Per account and content key: kept count is at least the largest single-statement count
    # (identical rows inside one statement are never merged) and at most the total.
    # NOTE: the max rule is deliberately NOT idempotent on its own output (A has a row once, B
    # twice: 2 are kept; re-running on those 2 would treat them as copies). It is always applied
    # to raw statements, never to its own result. Found by this property test on 1 Dec 2026.
    account = {stmt_id("SA"): "ACC1", stmt_id("SB"): "ACC1", stmt_id("SC"): "OTHER"}
    for acct in ("ACC1", "OTHER"):
        keys = {(t.txn_date, t.amount_paise) for t in rows if account[t.statement_id] == acct}
        for key in keys:
            per_statement = [
                sum(
                    1 for t in rows if t.statement_id == sid and (t.txn_date, t.amount_paise) == key
                )
                for sid, a in account.items()
                if a == acct
            ]
            kept = sum(
                1
                for t in first.kept
                if account[t.statement_id] == acct and (t.txn_date, t.amount_paise) == key
            )
            assert max(per_statement) <= kept <= sum(per_statement)
