"""W2-SW-08: the Fraud agent writes WINDOW_DRESSING, RELATED_PARTY and REVERSAL_PATTERN
(recon_design.md 8.3 items 3-5): T-FRA-40..44.

All data is synthetic and hand-built: no generated scenario has a month-end spike, a KYC related
person or a reversed credit, so T-FRA-44 proves the four scenarios raise none of the three.
Expected values are derived in the comments from the inputs.
"""

from __future__ import annotations

from datetime import date
from typing import Any, cast

import pytest
from synthetic.generator.cli import _BUILDERS
from tests.finance import store_case as sc

from saakshya.agents.fraud import agent
from saakshya.contracts.enums import FactBasis, MessageKind, Severity
from saakshya.contracts.findings import Finding
from saakshya.contracts.ids import make_ev_id, parse_ev_id
from saakshya.contracts.parsed import BankStatement, GstReturn, KycPack, RelatedPerson
from saakshya.contracts.transactions import Transaction

pytestmark = pytest.mark.unit
LAKH = 1_00_000 * 100
DOC = "c3" * 32
HOLDER = "SYN-PARTY-HAND-W"
NEW_CODES = frozenset({"WINDOW_DRESSING", "RELATED_PARTY", "REVERSAL_PATTERN"})


def _row(
    k: int,
    when: date,
    direction: str,
    paise: int,
    name: str | None = None,
    key: str | None = None,
    text: str = "",
) -> Transaction:
    return Transaction(
        ev_id=make_ev_id(DOC, "T", 1, k),
        statement_id="STMT-C3C3C3-01",
        account_holder_key=HOLDER,
        account_no_hash="d" * 64,
        seq=k,
        txn_date=when,
        direction=cast(Any, direction),
        amount_paise=paise,
        narration=text or f"NEFT {name or 'TRANSFER'}",
        counterparty_raw=name,
        party_key=key,
    )


def _inputs(
    rows: list[Transaction],
    start: date,
    end: date,
    *,
    gst: GstReturn | None = None,
    kyc: tuple[KycPack, ...] = (),
) -> agent.CaseInputs:
    statement = BankStatement(
        statement_id="STMT-C3C3C3-01",
        doc_ev_id=make_ev_id(DOC, "P", 1, 0),
        account_holder_key=HOLDER,
        account_no_hash="d" * 64,
        holder_role="APPLICANT",
        account_type="CURRENT",
        period_start=start,
        period_end=end,
        transactions=tuple(rows),
    )
    return agent.CaseInputs((statement,), (gst,) if gst else (), frozenset(), kyc_packs=kyc)


def _by_code(inputs: agent.CaseInputs) -> dict[str, list[Finding]]:
    out: dict[str, list[Finding]] = {}
    for f in agent.plan(inputs, "CASE-SW08", 1).findings:
        out.setdefault(f.code, []).append(f)
    return out


def _director(key: str) -> KycPack:
    person = RelatedPerson(party_key=key, role="DIRECTOR", ev_id=make_ev_id(DOC, "F", 2, 1))
    return KycPack(subject="APPLICANT", related_persons=(person,))


def test_t_fra_40_window_dressing_is_written_with_both_legs() -> None:
    # April credits Rs 10 lakh, Rs 6 lakh of them from ROUNDCO on 29 Apr (6000 bp >= 4000);
    # Rs 4 lakh paid back to ROUNDCO on 3 May (4 >= 6 / 2)
    rows = [
        _row(1, date(2026, 4, 2), "CR", 4 * LAKH, "MEHTA STEEL WORKS"),
        _row(2, date(2026, 4, 29), "CR", 6 * LAKH, "ROUNDCO TRADERS"),
        _row(3, date(2026, 5, 3), "DR", 4 * LAKH, "ROUNDCO TRADERS"),
    ]
    found = _by_code(_inputs(rows, date(2026, 4, 1), date(2026, 5, 31)))
    (wd,) = found["WINDOW_DRESSING"]
    assert (wd.severity, wd.basis) == (Severity.MEDIUM, FactBasis.RISK_INDICATOR)
    assert wd.params == {
        "period_label": "2026-04",
        "spike_share_bp": 6000,
        "spike_credit_paise": 6 * LAKH,
        "reversed_out_paise": 4 * LAKH,
        "last_days": 3,
        "payout_days": 5,
        "month_credit_paise": 10 * LAKH,
        "party_count": 1,
        "match_level": "EXACT",
    }
    assert wd.ev_ids == (rows[1].ev_id, rows[2].ev_id)
    assert "ROUNDCO" not in wd.summary  # no counterparty name in the summary
    assert agent.finding_id("CASE-SW08", 1, "WINDOW_DRESSING", "2026-04") == wd.finding_id


def test_t_fra_41_related_party_is_info_and_one_level_higher_in_a_round_trip() -> None:
    # Director SYN-DIR-1: credit Rs 1 lakh of Rs 10 lakh (1000 bp), no debit: INFO
    rows = [
        _row(1, date(2026, 4, 2), "CR", 1 * LAKH, "R K SHARMA", "SYN-DIR-1"),
        _row(2, date(2026, 4, 10), "CR", 9 * LAKH, "MEHTA STEEL WORKS"),
    ]
    found = _by_code(
        _inputs(rows, date(2026, 4, 1), date(2026, 4, 30), kyc=(_director("SYN-DIR-1"),))
    )
    (link,) = found["RELATED_PARTY"]
    assert (link.severity, link.params["role"], link.params["match_level"]) == (
        Severity.INFO,
        "DIRECTOR",
        "EXACT",
    )
    assert (link.params["inflow_share_bp"], link.params["outflow_share_bp"]) == (1000, 0)
    assert link.params["in_round_trip_or_cycle"] is False
    # the same director also round-trips Rs 1 lakh and Rs 2 lakh (two pairs within 30 days)
    trip_rows = [
        *rows,
        _row(3, date(2026, 4, 5), "DR", 1 * LAKH, "R K SHARMA", "SYN-DIR-1"),
        _row(4, date(2026, 4, 12), "CR", 2 * LAKH, "R K SHARMA", "SYN-DIR-1"),
        _row(5, date(2026, 4, 14), "DR", 2 * LAKH, "R K SHARMA", "SYN-DIR-1"),
    ]
    found = _by_code(
        _inputs(trip_rows, date(2026, 4, 1), date(2026, 4, 30), kyc=(_director("SYN-DIR-1"),))
    )
    assert "ROUND_TRIPPING" in found
    (link,) = found["RELATED_PARTY"]
    # credits 3 of 12 lakh = 2500 bp (LOW), debits 3 of 3 lakh (MEDIUM), +1 for the round-trip
    assert (link.params["inflow_share_bp"], link.params["outflow_share_bp"]) == (2500, 10_000)
    assert (link.severity, link.params["in_round_trip_or_cycle"]) == (Severity.HIGH, True)


def _reversal_rows() -> list[Transaction]:
    """Sales Rs 20 lakh; four month-end credits of Rs 1 lakh reversed two days later."""
    rows = [_row(1, date(2026, 4, 2), "CR", 20 * LAKH, "MEHTA STEEL WORKS")]
    for k, (credit, debit) in enumerate(
        (
            (date(2026, 4, 28), date(2026, 4, 30)),
            (date(2026, 5, 29), date(2026, 5, 31)),
            (date(2026, 6, 28), date(2026, 6, 30)),
            (date(2026, 7, 30), date(2026, 7, 31)),
        )
    ):
        rows.append(_row(10 + 2 * k, credit, "CR", LAKH, "ACME BUYERS"))
        # the debit names no party. Since R-SW-11(b) (Tue 8 Dec 2026) a reversal to the same
        # named party no longer pairs as a round-trip either: T-FRA-52 covers that case
        rows.append(_row(11 + 2 * k, debit, "DR", LAKH, None, text="REV NEFT CR"))
    return rows


def test_t_fra_42_reversal_pattern_is_written_and_its_credits_join_the_recheck() -> None:
    rows = _reversal_rows()
    # 4 of Rs 24 lakh = 1666.67 -> 1667 bp >= 1500: HIGH; all four credits at a month end
    gst = sc.gst_return().model_copy(update={"taxable_outward_paise": 5 * LAKH})
    inputs = _inputs(rows, date(2026, 4, 1), date(2026, 7, 31), gst=gst)
    built = agent.plan(inputs, "CASE-SW08", 1)
    (rev,) = [f for f in built.findings if f.code == "REVERSAL_PATTERN"]
    assert rev.params == {
        "reversal_count": 4,
        "reversed_paise": 4 * LAKH,
        "share_of_credits_bp": 1667,
        "near_period_end_count": 4,
    }
    assert rev.severity is Severity.HIGH
    assert all(parse_ev_id(e).kind == "T" for e in rev.ev_ids) and len(rev.ev_ids) == 8
    # bank above GST in April: Fraud asks Cash-Flow to re-check without the reversed credits
    (ask,) = [m for m in built.messages if m.kind is MessageKind.REQUEST_RECHECK]
    reversed_credits = {rows[k].ev_id for k in (1, 3, 5, 7)}
    assert reversed_credits <= set(ask.ev_ids)


def test_t_fra_43_window_dressing_months_and_config_follow_app_yaml() -> None:
    # T-FRA-10 pins the two window-dressing values to config/app.yaml; here a lower share
    # setting turns a 3000 bp spike into a finding, the default (4000) does not
    rows = [
        _row(1, date(2026, 4, 2), "CR", 7 * LAKH, "MEHTA STEEL WORKS"),
        _row(2, date(2026, 4, 30), "CR", 3 * LAKH, "ROUNDCO TRADERS"),
        _row(3, date(2026, 5, 1), "DR", 3 * LAKH, "ROUNDCO TRADERS"),
    ]
    inputs = _inputs(rows, date(2026, 4, 1), date(2026, 5, 31))
    assert "WINDOW_DRESSING" not in _by_code(inputs)
    low = agent.FraudConfig(window_dress_inflow_share_bp=3000)
    found = [f.code for f in agent.plan(inputs, "CASE-SW08", 1, low).findings]
    assert "WINDOW_DRESSING" in found


@pytest.mark.parametrize(
    "scenario", ["A_clean", "B_circular", "B_circular_single_account", "C_hidden_instruction"]
)
def test_t_fra_44_generated_scenarios_raise_none_of_the_three(scenario: str) -> None:
    bundle, label = _BUILDERS[scenario](1)
    inputs = agent.CaseInputs(
        tuple(bundle.bank_statements),
        tuple(bundle.gst_returns),
        frozenset(),
        kyc_packs=tuple(bundle.kyc_packs),
    )
    codes = {f.code for f in agent.plan(inputs, bundle.case_id, 1).findings}
    assert not codes & NEW_CODES
    assert not codes & set(label.expected_absent_codes)
