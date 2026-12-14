"""Reversal-pattern detector (recon_design.md 8.3 item 5): T-REC-40..43 from the design note,
T-RV-01..03 for matching, the near-period-end rule and evidence (W2-SW-08), P-RV-01.

Every fixture is hand-built and synthetic: no generated scenario has a reversed credit.
"""

from __future__ import annotations

from datetime import date
from fractions import Fraction

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from saakshya.contracts.enums import AgentName, FactBasis, Severity
from saakshya.contracts.findings import Finding
from saakshya.contracts.transactions import Transaction
from saakshya.kernel.recon.reversals import ReversalPattern, find_reversal_pattern

pytestmark = pytest.mark.unit
LAKH = 1_00_000 * 100


def txn(
    k: int,
    when: date,
    direction: str,
    paise: int,
    text: str = "NEFT CR SALES",
    reversal_of: str | None = None,
) -> Transaction:
    return Transaction.model_validate(
        {
            "ev_id": f"ev:AAAAAA:T:p001:r{k:03d}",
            "statement_id": "STMT-AAAAAA-01",
            "account_holder_key": "HOLDER-1",
            "account_no_hash": "a" * 64,
            "seq": k,
            "txn_date": when,
            "direction": direction,
            "amount_paise": paise,
            "narration": text,
            "reversal_of": reversal_of,
        }
    )


def ev(k: int) -> str:
    return f"ev:AAAAAA:T:p001:r{k:03d}"


def as_finding(pattern: ReversalPattern) -> Finding:
    """The contract finding the Fraud agent writes: evidence kind T on both legs."""
    return Finding(
        finding_id="FND-TEST-0001",
        code="REVERSAL_PATTERN",
        severity=pattern.severity,
        basis=FactBasis.RISK_INDICATOR,
        agent=AgentName.FRAUD,
        run_no=1,
        summary="reversal pattern",
        params={
            "reversal_count": pattern.reversal_count,
            "reversed_paise": pattern.reversed_paise,
            "share_of_credits_bp": pattern.share_of_credits_bp,
            "near_period_end_count": pattern.near_period_end_count,
        },
        ev_ids=pattern.ev_ids,
    )


def quarter_ends(amount: int = LAKH, base: int = 40 * LAKH) -> list[Transaction]:
    """Rs 40 lakh of ordinary sales, and four quarter-end credits reversed a few days later."""
    rows = [txn(1, date(2025, 4, 10), "CR", base)]
    for k, (credit_day, debit_day) in enumerate(
        (
            (date(2025, 6, 29), date(2025, 7, 2)),
            (date(2025, 9, 30), date(2025, 10, 3)),
            (date(2025, 12, 29), date(2026, 1, 4)),
            (date(2026, 3, 30), date(2026, 4, 2)),
        )
    ):
        rows.append(txn(10 + 2 * k, credit_day, "CR", amount))
        rows.append(txn(11 + 2 * k, debit_day, "DR", amount, "REV NEFT CR SALES"))
    return rows


def test_t_rec_40_quarter_end_credits_reversed_after_are_reported() -> None:
    rows = quarter_ends()
    result = find_reversal_pattern(rows)
    pattern = result.pattern
    assert pattern is not None
    # 4 of Rs 44 lakh = 909.09 bp -> 909; all four credits in the last 3 days of their month
    assert (pattern.reversal_count, pattern.reversed_paise) == (4, 4 * LAKH)
    assert (pattern.share_of_credits_bp, pattern.near_period_end_count) == (909, 4)
    assert pattern.severity is Severity.MEDIUM
    assert pattern.ev_ids == tuple(ev(k) for k in range(10, 18))  # equal amounts: id order
    assert result.reversed_credit_ev_ids == (ev(10), ev(12), ev(14), ev(16))
    assert {r.via for r in result.reversals} == {"NARRATION"}
    assert as_finding(pattern).ev_ids == pattern.ev_ids


def test_t_rec_41_below_the_count_is_not_reported() -> None:
    rows = quarter_ends()[:5]  # two reversals
    result = find_reversal_pattern(rows)
    assert (len(result.reversals), result.pattern, result.reversed_credit_ev_ids) == (2, None, ())


def test_t_rec_42_share_boundaries_are_exact() -> None:
    def pattern(base: int) -> ReversalPattern | None:
        return find_reversal_pattern(quarter_ends(amount=100, base=base)).pattern

    # reversed 400 paise; credits 400 + base
    assert pattern(7_600) is not None  # 400 / 8000 = exactly 500 bp
    assert pattern(7_601) is None  # 499.9 bp
    at_1500 = pattern(2_267)  # 400 / 2667 = 1499.8 bp: MEDIUM (exact comparison)
    assert at_1500 is not None and at_1500.severity is Severity.MEDIUM
    high = pattern(2_266)  # 400 / 2666 = 1500.4 bp
    assert high is not None and high.severity is Severity.HIGH


def test_t_rec_43_a_single_refund_and_its_reversal_is_noise() -> None:
    rows = [
        txn(1, date(2025, 4, 10), "CR", 10 * LAKH),
        txn(2, date(2025, 4, 29), "CR", 2 * LAKH),
        txn(3, date(2025, 5, 2), "DR", 2 * LAKH, "REFUND TO BUYER"),
    ]
    result = find_reversal_pattern(rows)
    assert len(result.reversals) == 1 and result.pattern is None


def test_t_rv_01_matching_rules() -> None:
    rows = [
        txn(1, date(2025, 6, 1), "CR", LAKH),
        txn(2, date(2025, 6, 2), "CR", LAKH),
        txn(3, date(2025, 6, 3), "DR", LAKH, "NEFT DR", reversal_of=ev(1)),  # explicit link
        txn(4, date(2025, 6, 4), "DR", LAKH, "REVERSAL"),  # nearest earlier unused: r002
        txn(5, date(2025, 6, 5), "DR", LAKH, "REVERSAL"),  # nothing left of that amount
        txn(6, date(2025, 6, 6), "CR", 3 * LAKH),
        txn(7, date(2025, 7, 7), "DR", 3 * LAKH, "REV"),  # 31 days after r006: too late
        txn(8, date(2025, 6, 8), "CR", 5 * LAKH),
        txn(9, date(2025, 6, 9), "DR", 5 * LAKH + 1, "REV"),  # amount differs by 1 paisa
        txn(10, date(2025, 6, 10), "DR", LAKH, "NEFT DR", reversal_of=ev(4)),  # links a debit
        txn(11, date(2025, 6, 11), "DR", 2 * LAKH, "REVENUE SHARE"),  # not a REVERSAL word
        txn(12, date(2025, 6, 12), "CR", 2 * LAKH),
    ]
    result = find_reversal_pattern(rows)
    assert [(r.credit_ev_id, r.debit_ev_id, r.via) for r in result.reversals] == [
        (ev(1), ev(3), "REVERSAL_OF"),
        (ev(2), ev(4), "NARRATION"),
    ]
    within = [txn(1, date(2025, 6, 6), "CR", LAKH), txn(2, date(2025, 7, 6), "DR", LAKH, "REV")]
    assert len(find_reversal_pattern(within).reversals) == 1  # exactly 30 days


def test_t_rv_02_at_least_half_near_a_month_end() -> None:
    def rows_with(days: list[date]) -> list[Transaction]:
        rows = [txn(1, date(2025, 4, 2), "CR", 10 * LAKH)]
        for k, day in enumerate(days):
            rows.append(txn(10 + 2 * k, day, "CR", LAKH))
            rows.append(txn(11 + 2 * k, day, "DR", LAKH, "REV"))
        return rows

    mid = [date(2025, 5, 15), date(2025, 6, 15)]
    two_of_four = find_reversal_pattern(rows_with([date(2025, 4, 28), date(2025, 7, 29), *mid]))
    assert two_of_four.pattern is not None and two_of_four.pattern.near_period_end_count == 2
    one_of_four = find_reversal_pattern(
        rows_with([date(2025, 4, 27), date(2025, 7, 29), *mid])  # 27 Apr is 4 days from the end
    )
    assert one_of_four.pattern is None
    leap = find_reversal_pattern(
        rows_with([date(2028, 2, 27), date(2028, 2, 26), date(2028, 3, 29)])
    )
    assert leap.pattern is not None and leap.pattern.near_period_end_count == 2  # 27-29 Feb


def test_t_rv_03_evidence_is_both_legs_largest_first_capped() -> None:
    rows = [txn(1, date(2025, 4, 1), "CR", 10**9)]
    for k in range(40):
        rows.append(txn(10 + 2 * k, date(2025, 6, 30), "CR", 10**7 + k))
        rows.append(txn(11 + 2 * k, date(2025, 7, 1), "DR", 10**7 + k, "REV"))
    pattern = find_reversal_pattern(rows).pattern
    assert pattern is not None and len(pattern.ev_ids) == 60
    assert pattern.ev_ids[:2] == (ev(88), ev(89))  # the largest reversal, credit first
    assert as_finding(pattern).ev_ids == pattern.ev_ids


@settings(max_examples=60, deadline=None)
@given(
    st.lists(
        st.tuples(
            st.integers(min_value=1, max_value=28), st.integers(min_value=1, max_value=10**7)
        ),
        min_size=0,
        max_size=6,
    ),
    st.integers(min_value=0, max_value=10**8),
)
def test_p_rv_01_rule_by_hand_and_order_free(pairs: list[tuple[int, int]], base: int) -> None:
    rows = [txn(1, date(2025, 3, 1), "CR", base)] if base else []
    for k, (day, paise) in enumerate(pairs):  # credit on day `day` of June, reversed on 1 Jul
        rows.append(txn(10 + 2 * k, date(2025, 6, day), "CR", paise, reversal_of=None))
        rows.append(
            txn(11 + 2 * k, date(2025, 7, 1), "DR", paise, "NEFT DR", reversal_of=ev(10 + 2 * k))
        )
    result = find_reversal_pattern(rows)
    assert find_reversal_pattern(list(reversed(rows))) == result
    reversed_paise = sum(p for _, p in pairs)
    total = base + reversed_paise
    near = sum(1 for d, _ in pairs if d >= 28)
    expected = len(pairs) >= 3 and reversed_paise * 10_000 >= 500 * total and 2 * near >= len(pairs)
    assert (result.pattern is not None) == expected
    if result.pattern is not None:
        assert result.pattern.share_of_credits_bp == round(Fraction(reversed_paise * 10_000, total))
