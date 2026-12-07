"""Window-dressing detector (recon_design.md 8.3 item 3): T-REC-20..23 from the design note,
T-WD-01..04 for coverage, severity, evidence and input checks (W2-SW-08), P-WD-01.

Every fixture is hand-built and synthetic: the generator puts every credit on the 5th of the month,
so no scenario has a month-end spike (W2-SW-10 measured 0 bp in every month).
"""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from saakshya.contracts.enums import AgentName, FactBasis, Severity
from saakshya.contracts.findings import Finding
from saakshya.contracts.transactions import Transaction
from saakshya.kernel.finance.cashflow import classify_credits, monthly_flows
from saakshya.kernel.finance.numeric import FinanceInputError
from saakshya.kernel.finance.periods import month_period
from saakshya.kernel.recon.window_dressing import (
    WindowDressing,
    WindowDressingResult,
    find_window_dressing,
)

pytestmark = pytest.mark.unit
STMT = "STMT-AAAAAA-01"
LAKH = 1_00_000 * 100  # Rs 1 lakh in paise


def txn(
    k: int, when: date, direction: str, paise: int, name: str | None = None, text: str = ""
) -> Transaction:
    return Transaction.model_validate(
        {
            "ev_id": f"ev:AAAAAA:T:p001:r{k:03d}",
            "statement_id": STMT,
            "account_holder_key": "HOLDER-1",
            "account_no_hash": "a" * 64,
            "seq": k,
            "txn_date": when,
            "direction": direction,
            "amount_paise": paise,
            "narration": text or f"NEFT {'CR' if direction == 'CR' else 'DR'} {name or ''}".strip(),
            "counterparty_raw": name,
        }
    )


def detect(
    rows: list[Transaction],
    start: date = date(2026, 6, 1),
    end: date = date(2026, 7, 31),
    **kw: Any,
) -> WindowDressingResult:
    periods = {STMT: (start, end)}
    classes = classify_credits(rows, periods, frozenset(), frozenset())
    return find_window_dressing(rows, monthly_flows(rows, periods, classes), periods, **kw)


def as_finding(found: WindowDressing) -> Finding:
    """The contract finding the Fraud agent writes: proves the evidence rule (kind T) holds."""
    return Finding(
        finding_id="FND-TEST-0001",
        code="WINDOW_DRESSING",
        severity=found.severity,
        basis=FactBasis.RISK_INDICATOR,
        agent=AgentName.FRAUD,
        run_no=1,
        summary="window dressing",
        params={
            "period_label": found.period.label,
            "spike_share_bp": found.spike_share_bp,
            "spike_credit_paise": found.spike_credit_paise,
            "reversed_out_paise": found.payout_paise,
            "last_days": 3,
        },
        ev_ids=found.ev_ids,
    )


def june_spike(
    payout_day: int = 2, payout: int = 3 * LAKH, to: str = "ROUNDCO TRADERS"
) -> list[Transaction]:
    """June credits Rs 10 lakh: Rs 5 lakh on 2 Jun, Rs 5 lakh from ROUNDCO on 29 Jun (5000 bp)."""
    return [
        txn(1, date(2026, 6, 2), "CR", 5 * LAKH, "MEHTA STEEL WORKS"),
        txn(2, date(2026, 6, 29), "CR", 5 * LAKH, "ROUNDCO TRADERS"),
        txn(3, date(2026, 7, payout_day), "DR", payout, to),
    ]


def test_t_rec_20_spike_paid_back_to_the_same_party_is_reported() -> None:
    rows = june_spike()
    (found,) = detect(rows).detections
    assert found.period == month_period(2026, 6)
    assert (found.spike_share_bp, found.spike_credit_paise, found.month_credit_paise) == (
        5000,
        5 * LAKH,
        10 * LAKH,
    )
    assert (found.payout_paise, found.severity) == (3 * LAKH, Severity.MEDIUM)
    assert found.party_keys == ("NAME:ROUNDCO TRADER",)
    assert found.ev_ids == (rows[1].ev_id, rows[2].ev_id)  # spike credit, then the payout
    assert as_finding(found).ev_ids == found.ev_ids


def test_t_rec_21_spike_without_a_matching_payout_is_not_reported() -> None:
    assert detect(june_spike(to="MEHTA STEEL WORKS")).detections == ()  # another party
    assert detect(june_spike(payout=5 * LAKH // 2 - 1)).detections == ()  # under half
    assert len(detect(june_spike(payout=5 * LAKH // 2)).detections) == 1  # exactly half
    assert detect(june_spike(payout_day=6)).detections == ()  # day 6 is past the 5 days
    assert len(detect(june_spike(payout_day=5)).detections) == 1
    no_payout = june_spike()[:2]
    assert detect(no_payout).detections == ()  # a genuine month-end sales spike


def test_t_rec_22_share_boundary_is_exact() -> None:
    def with_tail(tail: int) -> list[Transaction]:
        return [
            txn(1, date(2026, 6, 2), "CR", 10_000 - tail, "MEHTA STEEL WORKS"),
            txn(2, date(2026, 6, 28), "CR", tail, "ROUNDCO TRADERS"),
            txn(3, date(2026, 7, 1), "DR", tail, "ROUNDCO TRADERS"),
        ]

    assert len(detect(with_tail(4000)).detections) == 1  # exactly 4000 bp
    assert detect(with_tail(3999)).detections == ()  # 3999 bp
    # 3999.5 bp shows as 4000 after half-even rounding, but the rule compares exactly
    halves = [
        txn(1, date(2026, 6, 2), "CR", 12_001, "MEHTA STEEL WORKS"),
        txn(2, date(2026, 6, 28), "CR", 7_999, "ROUNDCO TRADERS"),
        txn(3, date(2026, 7, 1), "DR", 7_999, "ROUNDCO TRADERS"),
    ]
    assert detect(halves).detections == ()


def test_t_rec_23_month_end_salary_debits_are_irrelevant() -> None:
    rows = [
        txn(1, date(2026, 6, 5), "CR", 10 * LAKH, "MEHTA STEEL WORKS"),
        txn(2, date(2026, 6, 29), "DR", 6 * LAKH, None, "SALARY JUN 2026"),
        txn(3, date(2026, 6, 30), "DR", 2 * LAKH, "OFFICE RENT LLP"),
        txn(4, date(2026, 7, 2), "DR", 6 * LAKH, "MEHTA STEEL WORKS"),
    ]
    assert detect(rows).detections == ()


def test_t_wd_01_uncovered_tail_or_payout_days_are_not_assessable() -> None:
    june = month_period(2026, 6)
    ends_early = detect(june_spike()[:2], end=date(2026, 6, 28))
    assert ends_early == WindowDressingResult((), (june,))
    payout_unseen = detect(june_spike()[:2], end=date(2026, 7, 4))  # 5 Jul not covered
    # July's own last days are not covered either: its credits cannot be judged
    assert payout_unseen == WindowDressingResult((), (june, month_period(2026, 7)))
    covered = detect(june_spike(), end=date(2026, 7, 5))  # June's payout days all seen
    assert len(covered.detections) == 1 and covered.not_assessable == (month_period(2026, 7),)
    debits_only = [txn(1, date(2026, 6, 29), "DR", LAKH, "ROUNDCO TRADERS")]
    assert detect(debits_only) == WindowDressingResult((), ())  # nothing to dress


def test_t_wd_02_three_months_make_every_detection_high() -> None:
    rows: list[Transaction] = []
    k = 0
    for month in (4, 5, 6):
        for day, direction, paise in ((2, "CR", 5 * LAKH), (29, "CR", 5 * LAKH)):
            k += 1
            name = "ROUNDCO TRADERS" if day == 29 else "MEHTA STEEL WORKS"
            rows.append(txn(k, date(2026, month, day), direction, paise, name))
        k += 1
        rows.append(txn(k, date(2026, month + 1, 3), "DR", 3 * LAKH, "ROUNDCO TRADERS"))
    three = detect(rows, start=date(2026, 4, 1))
    assert [d.period.label for d in three.detections] == ["2026-04", "2026-05", "2026-06"]
    assert {d.severity for d in three.detections} == {Severity.HIGH}
    two = detect(rows[:6], start=date(2026, 4, 1), end=date(2026, 6, 5))
    assert [d.severity for d in two.detections] == [Severity.MEDIUM, Severity.MEDIUM]


def test_t_wd_03_evidence_lists_paid_back_credits_payouts_then_the_rest() -> None:
    rows = [
        txn(1, date(2026, 6, 2), "CR", 2 * LAKH, "MEHTA STEEL WORKS"),
        txn(2, date(2026, 6, 28), "CR", 4 * LAKH, "M/S ROUNDCO TRADERS PVT LTD"),
        txn(3, date(2026, 6, 29), "CR", 2 * LAKH, None, "CASH DEP"),
        txn(4, date(2026, 6, 30), "CR", 2 * LAKH, "ROUNDCO TRADERS"),
        txn(5, date(2026, 7, 1), "DR", 4 * LAKH, "ROUNDCO TRADERS"),
    ]
    (found,) = detect(rows).detections
    # spike Rs 8 lakh of Rs 10 lakh; Rs 4 lakh paid back to the one EXACT party (two spellings)
    assert (found.spike_share_bp, found.payout_paise) == (8000, 4 * LAKH)
    assert found.ev_ids == (rows[1].ev_id, rows[3].ev_id, rows[4].ev_id, rows[2].ev_id)


def test_t_wd_04_inputs_are_checked() -> None:
    bad: list[dict[str, Any]] = [
        {"inflow_share_bp": 0},
        {"inflow_share_bp": 10_001},
        {"payout_days": 0},
        {"payout_days": 29},
        {"payout_days": True},
        {"last_days": 29},
    ]
    for kw in bad:
        with pytest.raises(FinanceInputError):
            detect(june_spike(), **kw)


@settings(max_examples=60, deadline=None)
@given(
    st.lists(
        st.tuples(
            st.integers(min_value=1, max_value=30),
            st.integers(min_value=1, max_value=10**8),
            st.sampled_from(["ROUNDCO TRADERS", "MEHTA STEEL WORKS", None]),
        ),
        min_size=1,
        max_size=8,
    ),
    st.integers(min_value=0, max_value=10**8),
    st.integers(min_value=1, max_value=8),
)
def test_p_wd_01_matches_the_rule_by_hand_and_is_order_free(
    credits: list[tuple[int, int, str | None]], payout: int, payout_day: int
) -> None:
    rows = [txn(k + 1, date(2026, 6, d), "CR", p, n) for k, (d, p, n) in enumerate(credits)]
    if payout:
        rows.append(txn(99, date(2026, 7, payout_day), "DR", payout, "ROUNDCO TRADERS"))
    result = detect(rows)
    month = sum(p for _, p, _ in credits)
    tail = sum(p for d, p, _ in credits if d >= 28)
    roundco_in_tail = any(d >= 28 and n == "ROUNDCO TRADERS" for d, _, n in credits)
    expected = (
        tail * 10_000 >= 4000 * month
        and roundco_in_tail
        and payout_day <= 5
        and 2 * payout >= tail
        and payout > 0
    )
    assert bool(result.detections) == expected
    assert detect(list(reversed(rows))) == result
