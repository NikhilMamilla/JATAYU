"""Round-tripping detector (recon_design.md 8.3 item 1): T-REC-10..16 from the design note,
T-RT-01..08 for the boundaries and false-positive controls added in W2-SW-05, P-RT-01.

Every fixture is hand-built and synthetic. The generator plants no round-trip (scenario B is a
3-party cycle, W2-SW-06), so the planted round-trip here is T-REC-10's.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, timedelta
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from synthetic.generator.cli import _BUILDERS

from saakshya.contracts.enums import AgentName, FactBasis, Severity
from saakshya.contracts.findings import Finding
from saakshya.contracts.ids import parse_ev_id
from saakshya.contracts.transactions import Transaction
from saakshya.kernel.finance.applicant import applicant_bank
from saakshya.kernel.finance.cashflow import CreditClass
from saakshya.kernel.finance.numeric import FinanceInputError
from saakshya.kernel.recon.parties import MatchLevel
from saakshya.kernel.recon.reversals import find_reversal_pattern
from saakshya.kernel.recon.round_trip import RoundTrip, find_round_trips

pytestmark = pytest.mark.unit
ACCT = "a" * 64
D0 = date(2025, 4, 1)
LAKH = 1_00_000 * 100  # Rs 1 lakh in paise
BIG_TURNOVER = 1_000 * LAKH  # Rs 10 crore: one pair stays far below 500 bp


def txn(
    k: int,
    direction: str,
    paise: int,
    day: int,
    name: str | None = "SHAKTI TEXTILES",
    narration: str = "NEFT TRANSFER",
    **extra: Any,
) -> Transaction:
    fields: dict[str, Any] = {
        "ev_id": f"ev:AAAAAA:T:p{k // 1000 + 1:03d}:r{k % 1000:03d}",
        "statement_id": "STMT-AAAAAA-01",
        "account_holder_key": "HOLDER-1",
        "account_no_hash": ACCT,
        "seq": k,
        "txn_date": D0 + timedelta(days=day),
        "direction": direction,
        "amount_paise": paise,
        "narration": narration,
        "counterparty_raw": name,
    }
    return Transaction.model_validate(fields | extra)


def classes(
    rows: Sequence[Transaction], special: dict[str, CreditClass] | None = None
) -> dict[str, CreditClass]:
    out = {t.ev_id: CreditClass.BUSINESS for t in rows if t.direction == "CR"}
    return out | (special or {})


def detect(rows: Sequence[Transaction], turnover: int = BIG_TURNOVER, **kw: Any) -> Any:
    return find_round_trips(rows, classes(rows, kw.pop("special", None)), turnover, **kw)


def as_finding(rt: RoundTrip) -> Finding:
    """The contract finding the Fraud agent will write (W2-SW-07): proves the kernel output
    satisfies the evidence rule (kind T) and the POSSIBLE severity cap."""
    assert rt.severity is not None
    return Finding(
        finding_id="FND-TEST-0001",
        code="ROUND_TRIPPING",
        severity=rt.severity,
        basis=FactBasis.RISK_INDICATOR,
        agent=AgentName.FRAUD,
        run_no=1,
        summary="round-trip",
        params={
            "party_key": rt.party_key,
            "pair_count": len(rt.pairs),
            "total_paise": rt.total_paise,
            "share_of_turnover_bp": rt.share_of_turnover_bp or 0,
            "window_days": 30,
            "match_level": rt.match_level.value,
        },
        ev_ids=rt.ev_ids,
    )


# ------------------------------------------------------------------------------ design tests


def test_t_rec_10_two_pairs_are_found_and_cite_both_legs() -> None:
    rows = [
        txn(1, "DR", 5 * LAKH, 0),
        txn(2, "CR", 5 * LAKH, 10),  # back 10 days later
        txn(3, "CR", 4 * LAKH, 40),  # credit first this time (either order)
        txn(4, "DR", 4 * LAKH - 1_000, 45),
    ]
    result = detect(rows)
    (rt,) = result.round_trips
    assert (rt.party_key, rt.match_level, rt.severity) == (
        "NAME:SHAKTI TEXTILE",
        MatchLevel.EXACT,
        Severity.MEDIUM,
    )
    assert [(p.debit_ev_id, p.credit_ev_id, p.days_apart) for p in rt.pairs] == [
        (rows[0].ev_id, rows[1].ev_id, 10),
        (rows[3].ev_id, rows[2].ev_id, 5),
    ]
    assert rt.total_paise == 9 * LAKH
    assert rt.ev_ids == (rows[0].ev_id, rows[1].ev_id, rows[3].ev_id, rows[2].ev_id)
    assert {parse_ev_id(e).kind for e in rt.ev_ids} == {"T"}
    assert result.recheck_credit_ev_ids == (rows[1].ev_id, rows[2].ev_id)
    assert as_finding(rt).severity is Severity.MEDIUM


def test_t_rec_11_one_pair_below_the_share_is_not_reported() -> None:
    rows = [txn(1, "DR", LAKH, 0), txn(2, "CR", LAKH, 3)]
    result = detect(rows)
    assert result.round_trips == () and result.recheck_credit_ev_ids == ()
    (below,) = result.below_threshold
    assert (below.reported, below.severity, below.share_of_turnover_bp) == (False, None, 10)
    # the same single pair at exactly 500 bp of turnover is reported (exact boundary)
    (rt,) = detect(rows, turnover=20 * LAKH).round_trips
    assert (rt.share_of_turnover_bp, rt.severity) == (500, Severity.MEDIUM)
    assert detect(rows, turnover=20 * LAKH + 1).round_trips == ()


def test_t_rec_12_amount_tolerance_boundary() -> None:
    at = [txn(1, "DR", 100_000, 0), txn(2, "CR", 90_000, 1)]  # exactly 1000 bp of the larger
    over = [txn(1, "DR", 100_000, 0), txn(2, "CR", 89_999, 1)]  # 1000.1 bp
    assert len(detect(at).below_threshold[0].pairs) == 1
    assert detect(over).below_threshold == ()


def test_t_rec_13_window_boundary() -> None:
    assert len(detect([txn(1, "DR", LAKH, 0), txn(2, "CR", LAKH, 30)]).below_threshold) == 1
    assert detect([txn(1, "DR", LAKH, 0), txn(2, "CR", LAKH, 31)]).below_threshold == ()


def test_t_rec_14_refund_and_its_reversal_is_not_a_round_trip() -> None:
    rows = [
        txn(1, "DR", 2 * LAKH, 0, narration="PURCHASE"),
        txn(2, "CR", 2 * LAKH, 4, narration="REFUND REVERSAL"),
        txn(3, "DR", 3 * LAKH, 10, narration="PURCHASE"),
        txn(4, "CR", 3 * LAKH, 12, narration="REVERSAL"),
    ]
    special = {rows[1].ev_id: CreditClass.EX_REVERSAL, rows[3].ev_id: CreditClass.EX_REVERSAL}
    result = detect(rows, special=special)
    assert result.round_trips == () and result.below_threshold == ()


def test_t_rec_15_possible_party_is_capped_at_medium() -> None:
    rows = []
    for i in range(6):  # 6 pairs would be HIGH for an EXACT party
        rows.append(txn(2 * i + 1, "DR", LAKH, 10 * i, name="SHAKTI TEXTILES"))
        rows.append(txn(2 * i + 2, "CR", LAKH, 10 * i + 2, name="SHAKTHI TEXTILES"))
    (rt,) = detect(rows).round_trips
    assert (rt.match_level, rt.severity, len(rt.pairs)) == (
        MatchLevel.POSSIBLE,
        Severity.MEDIUM,
        6,
    )
    assert rt.party_key == "NAME:SHAKTHI TEXTILE|NAME:SHAKTI TEXTILE"
    assert as_finding(rt).params["match_level"] == "POSSIBLE"


def test_t_rec_16_regular_supplier_and_month_end_salary_are_not_flagged() -> None:
    supplier = [txn(i, "DR", 2 * LAKH, 30 * i, name="KRISHNA TRADERS") for i in range(1, 13)]
    salary = [
        txn(100 + i, "DR", LAKH, 30 * i - 1, name=f"EMPLOYEE {chr(65 + i)}", narration="SALARY")
        for i in range(1, 13)
    ]
    sales = [txn(200 + i, "CR", 5 * LAKH, 30 * i + 5, name="BUYER CO") for i in range(1, 13)]
    result = detect([*supplier, *salary, *sales])
    assert result.round_trips == () and result.below_threshold == ()


# ------------------------------------------------------------------------------ W2-SW-05 extras


def test_t_rt_01_high_at_five_pairs_or_1500_bp() -> None:
    five = []
    for i in range(5):
        five.append(txn(2 * i + 1, "DR", LAKH, 10 * i))
        five.append(txn(2 * i + 2, "CR", LAKH, 10 * i + 1))
    assert detect(five).round_trips[0].severity is Severity.HIGH
    assert detect(five[:8]).round_trips[0].severity is Severity.MEDIUM  # 4 pairs
    pair = [txn(1, "DR", 3 * LAKH, 0), txn(2, "CR", 3 * LAKH, 1)]
    assert detect(pair, turnover=20 * LAKH).round_trips[0].severity is Severity.HIGH  # 1500 bp
    assert detect(pair, turnover=20 * LAKH + 1).round_trips[0].severity is Severity.MEDIUM


def test_t_rt_02_loans_emis_own_transfers_and_returns_never_pair() -> None:
    rows = [
        txn(1, "CR", 5 * LAKH, 0, name="HDFC BANK", narration="LOAN DISBURSAL"),
        txn(2, "DR", 5 * LAKH, 5, name="HDFC BANK", narration="NACH DR HDFC LOAN EMI"),
        txn(3, "DR", 2 * LAKH, 10, name="OWN CURRENT AC", party_key="HOLDER-1"),
        txn(4, "CR", 2 * LAKH, 11, name="OWN CURRENT AC", party_key="HOLDER-1"),
        txn(5, "DR", LAKH, 20, name="KIRAN STORES"),
        txn(6, "CR", LAKH, 21, name="KIRAN STORES", narration="CHQ RET"),
        txn(7, "CR", LAKH, 22, name="HDFC BANK", narration="INTEREST"),
    ]
    special = {
        rows[0].ev_id: CreditClass.EX_LOAN_DISBURSAL,
        rows[3].ev_id: CreditClass.EX_OWN_TRANSFER,
        rows[5].ev_id: CreditClass.EX_RETURNED_PAYMENT,
        rows[6].ev_id: CreditClass.EX_INTEREST,
    }
    result = detect(rows, special=special, own_keys=frozenset({"HOLDER-1"}))
    assert result.round_trips == () and result.below_threshold == ()
    # promoter capital that goes back out to the promoter is a pair
    capital = [txn(1, "DR", LAKH, 0, name="RAVI KUMAR"), txn(2, "CR", LAKH, 3, name="RAVI KUMAR")]
    promoter = detect(capital, special={capital[1].ev_id: CreditClass.EX_PROMOTER_CAPITAL})
    assert len(promoter.below_threshold) == 1


def test_t_rt_03_greedy_date_order_uses_each_row_once() -> None:
    rows = [
        txn(1, "DR", LAKH, 0),
        txn(2, "DR", LAKH, 1),
        txn(3, "CR", LAKH, 2),
        txn(4, "CR", LAKH, 3),
        txn(5, "CR", LAKH, 4),
    ]
    (rt,) = detect(rows).round_trips
    assert [(p.debit_ev_id, p.credit_ev_id) for p in rt.pairs] == [
        (rows[0].ev_id, rows[2].ev_id),
        (rows[1].ev_id, rows[3].ev_id),
    ]


def test_t_rt_04_rows_without_a_counterparty_and_zero_turnover() -> None:
    unnamed = [txn(1, "DR", LAKH, 0, name=None), txn(2, "CR", LAKH, 1, name=None)]
    assert detect(unnamed).below_threshold == ()
    pairs = [txn(1, "DR", LAKH, 0), txn(2, "CR", LAKH, 1)]
    (below,) = detect(pairs, turnover=0).below_threshold
    assert below.share_of_turnover_bp is None  # no turnover: reported by pair count only
    two = [*pairs, txn(3, "DR", LAKH, 5), txn(4, "CR", LAKH, 6)]
    assert detect(two, turnover=0).round_trips[0].severity is Severity.MEDIUM


def test_t_rt_05_evidence_is_capped_at_60_largest_first() -> None:
    rows = []
    for i in range(40):
        amount = LAKH + i * 1_000
        rows.append(txn(2 * i + 1, "DR", amount, i))
        rows.append(txn(2 * i + 2, "CR", amount, i))
    (rt,) = detect(rows).round_trips
    assert len(rt.pairs) == 40 and len(rt.ev_ids) == 60
    assert rt.ev_ids[:2] == (rows[78].ev_id, rows[79].ev_id)  # the largest pair first
    assert len(detect(rows).recheck_credit_ev_ids) == 40  # the re-check set is never capped


def test_t_rt_06_scenario_b_cycle_is_not_a_round_trip() -> None:
    # B's applicant pays party B and is paid by party C: a 3-party cycle, never a 2-party pair
    for scenario in ("A_clean", "B_circular", "B_circular_single_account", "C_hidden_instruction"):
        bundle, _label = _BUILDERS[scenario](1)
        bank = applicant_bank(bundle.bank_statements, frozenset())
        assert bank is not None
        turnover = sum(m.turnover for m in bank.months)
        result = find_round_trips(bank.txns, bank.classes, turnover)
        assert result.round_trips == () and result.below_threshold == (), scenario


def test_t_rt_07_inputs_are_checked() -> None:
    rows = [txn(1, "DR", LAKH, 0), txn(2, "CR", LAKH, 1)]
    with pytest.raises(FinanceInputError):
        find_round_trips(rows, {}, BIG_TURNOVER)  # a credit without a class
    for bad in (
        {"window_days": -1},
        {"amount_tolerance_bp": 10_001},
        {"min_pairs": 0},
        {"min_share_bp": True},
    ):
        with pytest.raises(FinanceInputError):
            detect(rows, **bad)
    with pytest.raises(FinanceInputError):
        detect(rows, turnover=-1)


def test_t_rt_08_an_exact_pair_is_taken_before_a_possible_one() -> None:
    rows = [
        txn(1, "DR", LAKH, 0, name="SHAKTI TEXTILES"),
        txn(2, "CR", LAKH, 1, name="SHAKTI TEXTILES"),
        txn(3, "CR", LAKH, 2, name="SHAKTHI TEXTILES"),
    ]
    result = detect(rows)
    (exact,) = result.below_threshold
    assert exact.match_level is MatchLevel.EXACT
    assert exact.pairs[0].credit_ev_id == rows[1].ev_id  # row 3 stays unpaired


def test_t_rt_09_a_possible_pair_must_join_the_two_sides() -> None:
    rows = [
        txn(1, "DR", LAKH, 0, name="SHAKTI TEXTILES"),
        txn(2, "CR", 5 * LAKH, 1, name="SHAKTI TEXTILES"),  # same side, amount far off
        txn(3, "CR", LAKH, 2, name="SHAKTHI TEXTILES"),
    ]
    (rt,) = detect(rows).below_threshold
    assert rt.match_level is MatchLevel.POSSIBLE
    assert [(p.debit_ev_id, p.credit_ev_id) for p in rt.pairs] == [(rows[0].ev_id, rows[2].ev_id)]


@settings(max_examples=40, deadline=None)
@given(st.permutations(list(range(8))))
def test_p_rt_01_input_order_never_changes_the_result(order: list[int]) -> None:
    rows = [
        txn(1, "DR", LAKH, 0),
        txn(2, "CR", LAKH, 2),
        txn(3, "DR", 2 * LAKH, 5, name="SHAKTHI TEXTILES"),
        txn(4, "CR", 2 * LAKH, 6),
        txn(5, "DR", LAKH, 9),
        txn(6, "CR", LAKH, 9),
        txn(7, "DR", 3 * LAKH, 20, name="RAVI KUMAR"),
        txn(8, "CR", 3 * LAKH, 21, name="RAVI KUMAR"),
    ]
    assert detect([rows[i] for i in order]) == detect(rows)


def test_t_rt_10_defaults_equal_app_yaml() -> None:
    from pathlib import Path

    import yaml

    from saakshya.kernel.recon import parties, round_trip

    config = yaml.safe_load(
        (Path(__file__).resolve().parents[2] / "config" / "app.yaml").read_text(encoding="utf-8")
    )["recon"]
    assert config["round_trip_window_days"] == round_trip.DEFAULT_WINDOW_DAYS
    assert config["round_trip_amount_tolerance_bp"] == round_trip.DEFAULT_AMOUNT_TOLERANCE_BP
    assert config["round_trip_min_pairs"] == round_trip.DEFAULT_MIN_PAIRS
    assert config["round_trip_min_share_bp"] == round_trip.DEFAULT_MIN_SHARE_BP
    assert config["party_possible_score_bp"] == parties.DEFAULT_POSSIBLE_SCORE_BP


# ------------------------------------------------------------------ R-SW-11(b), Tue 8 Dec 2026
# Agreed by Nikhil (BOARD 7.1): one fact, one finding (D-R1). A credit that a later debit
# reverses is a reversal (kernel.recon.reversals, the same links REVERSAL_PATTERN uses), never a
# round-trip pair; neither leg pairs. A genuine round trip is unchanged, severity included.


def test_t_rt_11_a_credit_reversed_by_a_debit_is_not_a_round_trip() -> None:
    rows = [
        txn(1, "CR", 5 * LAKH, 0),
        txn(2, "DR", 5 * LAKH, 2, narration="REV NEFT CR"),  # REVERSAL narration, same amount
        txn(3, "CR", 4 * LAKH, 40),
    ]
    rows.append(txn(4, "DR", 4 * LAKH, 41, reversal_of=rows[2].ev_id))  # explicit link
    # both debits reverse the credit before them: two reversals, so no pair is left
    assert {(r.credit_ev_id, r.debit_ev_id) for r in find_reversal_pattern(rows).reversals} == {
        (rows[0].ev_id, rows[1].ev_id),
        (rows[2].ev_id, rows[3].ev_id),
    }
    result = detect(rows)
    assert result.round_trips == () and result.below_threshold == ()
    assert result.recheck_credit_ev_ids == ()


def test_t_rt_12_a_genuine_round_trip_beside_a_reversal_keeps_its_pairs_and_severity() -> None:
    genuine = [
        txn(1, "DR", 5 * LAKH, 0),
        txn(2, "CR", 5 * LAKH, 10),
        txn(5, "DR", 3 * LAKH, 60),
        txn(6, "CR", 3 * LAKH, 70),
    ]
    reversal = [
        txn(3, "CR", 4 * LAKH, 40),
        txn(4, "DR", 4 * LAKH, 42, narration="REVERSAL"),
    ]
    for turnover in (BIG_TURNOVER, 40 * LAKH):  # MEDIUM (2 pairs), then HIGH (2000 bp)
        alone = detect(genuine, turnover=turnover)
        beside = detect(genuine + reversal, turnover=turnover)
        (rt,) = beside.round_trips
        assert beside.round_trips == alone.round_trips  # pairs, severity, evidence: unchanged
        assert [(p.debit_ev_id, p.credit_ev_id) for p in rt.pairs] == [
            (genuine[0].ev_id, genuine[1].ev_id),
            (genuine[2].ev_id, genuine[3].ev_id),
        ]
        assert not {r.ev_id for r in reversal} & set(rt.ev_ids)
        assert {parse_ev_id(e).kind for e in rt.ev_ids} == {"T"}
    assert detect(genuine, turnover=BIG_TURNOVER).round_trips[0].severity is Severity.MEDIUM
    assert detect(genuine, turnover=40 * LAKH).round_trips[0].severity is Severity.HIGH


def test_t_rt_13_a_reversal_look_alike_that_is_not_linked_still_pairs() -> None:
    # a REVERSAL narration of a different amount (4.9 against 5 lakh) and a debit whose
    # reversal_of names a LATER credit are no reversal links: the round-trip rule applies as before
    later_credit = txn(3, "CR", 2 * LAKH, 25)
    rows = [
        txn(1, "CR", 5 * LAKH, 0),
        txn(2, "DR", 5 * LAKH - LAKH // 10, 3, narration="REVERSAL"),
        txn(4, "DR", 2 * LAKH, 20, reversal_of=later_credit.ev_id),
        later_credit,
    ]
    assert find_reversal_pattern(rows).reversals == ()
    (rt,) = detect(rows).round_trips
    assert [(p.debit_ev_id, p.credit_ev_id) for p in rt.pairs] == [
        (rows[1].ev_id, rows[0].ev_id),
        (rows[2].ev_id, rows[3].ev_id),
    ]
