"""R-SW-11(b) through the real Fraud agent (agreed by Nikhil Tue 8 Dec 2026, BOARD 7.1):
T-FRA-52..54.

One fact, one finding (D-R1): a credit that a later debit reverses (its ``reversal_of``, or a
REVERSAL narration of the same amount) raises ``REVERSAL_PATTERN`` only, never also
``ROUND_TRIPPING``; a genuine round trip still raises ``ROUND_TRIPPING``; no severity changes.
Every risk finding cites transaction (kind T) evidence. All data is synthetic and hand-built;
expected values are derived in the comments from the inputs.
"""

from __future__ import annotations

from datetime import date

import pytest
from tests.fraud.test_fraud_sw08 import LAKH, _inputs, _reversal_rows, _row

from saakshya.agents.fraud import agent
from saakshya.contracts.enums import FactBasis, MessageKind, Severity
from saakshya.contracts.findings import Finding
from saakshya.contracts.ids import parse_ev_id

pytestmark = pytest.mark.unit


def _findings(inputs: agent.CaseInputs) -> list[Finding]:
    return list(agent.plan(inputs, "CASE-RSW11", 1).findings)


def _assert_transaction_evidence(found: list[Finding]) -> None:
    for f in found:
        if f.basis is FactBasis.RISK_INDICATOR:
            assert f.ev_ids and all(parse_ev_id(e).kind == "T" for e in f.ev_ids), f.code


def test_t_fra_52_a_reversal_linked_credit_raises_reversal_pattern_only() -> None:
    # T-FRA-42's four month-end reversals, but each reversing debit now names the same party as
    # the credit (ACME BUYERS), so before R-SW-11(b) the four also paired as a round trip:
    # 4 pairs, Rs 4 lakh of Rs 24 lakh turnover = 1667 bp >= 1500 -> ROUND_TRIPPING HIGH.
    rows = [
        _row(t.seq, t.txn_date, t.direction, t.amount_paise, "ACME BUYERS", text=t.narration)
        if t.direction == "DR"
        else t
        for t in _reversal_rows()
    ]
    found = _findings(_inputs(rows, date(2026, 4, 1), date(2026, 7, 31)))
    codes = [f.code for f in found]
    assert "ROUND_TRIPPING" not in codes
    (rev,) = [f for f in found if f.code == "REVERSAL_PATTERN"]
    # the same finding as T-FRA-42 (unnamed debits): count, share and severity unchanged
    assert rev.params == {
        "reversal_count": 4,
        "reversed_paise": 4 * LAKH,
        "share_of_credits_bp": 1667,
        "near_period_end_count": 4,
    }
    assert rev.severity is Severity.HIGH
    assert set(rev.ev_ids) == {t.ev_id for t in rows[1:]}  # both legs of all four reversals
    _assert_transaction_evidence(found)


def test_t_fra_53_a_genuine_round_trip_still_raises_round_tripping() -> None:
    # Sales Rs 20 lakh; ROUNDCO TRADERS: out Rs 3 lakh, back 10 days later; out Rs 2 lakh, back
    # 11 days later: 2 pairs. ACME BUYERS: one credit of Rs 1 lakh reversed two days later
    # (a link, so neither leg pairs, and one reversal is below REVERSAL_PATTERN's count of 3).
    # Turnover = 20 + 3 + 2 + 1 = Rs 26 lakh; paired credits Rs 5 lakh = 1923 bp >= 1500 -> HIGH.
    rows = [
        _row(1, date(2026, 4, 2), "CR", 20 * LAKH, "MEHTA STEEL WORKS"),
        _row(2, date(2026, 4, 5), "DR", 3 * LAKH, "ROUNDCO TRADERS"),
        _row(3, date(2026, 4, 15), "CR", 3 * LAKH, "ROUNDCO TRADERS"),
        _row(4, date(2026, 5, 1), "DR", 2 * LAKH, "ROUNDCO TRADERS"),
        _row(5, date(2026, 5, 12), "CR", 2 * LAKH, "ROUNDCO TRADERS"),
        _row(6, date(2026, 5, 20), "CR", LAKH, "ACME BUYERS"),
        _row(7, date(2026, 5, 22), "DR", LAKH, "ACME BUYERS", text="REV NEFT CR"),
    ]
    found = _findings(_inputs(rows, date(2026, 4, 1), date(2026, 5, 31)))
    (rt,) = [f for f in found if f.code == "ROUND_TRIPPING"]
    assert rt.severity is Severity.HIGH  # the W2-SW-05 rule, unchanged
    assert (rt.params["pair_count"], rt.params["total_paise"]) == (2, 5 * LAKH)
    assert rt.params["share_of_turnover_bp"] == 1923
    assert set(rt.ev_ids) == {rows[k].ev_id for k in (1, 2, 3, 4)}  # never the ACME legs
    assert "REVERSAL_PATTERN" not in [f.code for f in found]
    _assert_transaction_evidence(found)


def test_t_fra_54_a_one_off_reversal_to_a_named_party_raises_nothing() -> None:
    # The benign look-alike: one payment received and reversed two days later. Before
    # R-SW-11(b) it was one round-trip pair at Rs 2 lakh of Rs 12 lakh = 1667 bp >= 500, so
    # ROUND_TRIPPING (HIGH); now it is one reversal, below REVERSAL_PATTERN's count of 3.
    rows = [
        _row(1, date(2026, 4, 2), "CR", 10 * LAKH, "MEHTA STEEL WORKS"),
        _row(2, date(2026, 4, 10), "CR", 2 * LAKH, "ACME BUYERS"),
        _row(3, date(2026, 4, 12), "DR", 2 * LAKH, "ACME BUYERS", text="REVERSAL NEFT CR"),
    ]
    built = agent.plan(_inputs(rows, date(2026, 4, 1), date(2026, 4, 30)), "CASE-RSW11", 1)
    # only the limitations (one account, no GST return) remain: no risk finding at all
    assert {f.code for f in built.findings if f.basis is not FactBasis.MISSING} == set()
    assert not [m for m in built.messages if m.kind is MessageKind.REQUEST_RECHECK]
