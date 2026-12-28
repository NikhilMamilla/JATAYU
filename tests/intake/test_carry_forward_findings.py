"""Intake turns the carry-forward and gap issues of H1 into findings, and the Challenger weighs them like other
integrity findings: a balance that does not carry over is never a new hard block, and a bank gap is not a GST gap."""

from __future__ import annotations

import sqlite3

from tests.challenger.test_checklist import EV_T, _finding, _inputs, _only
from tests.finance import store_case
from tests.intake.test_intake_agent import (
    T_ID,
    FakeIngest,
    clock,
    conn,
    report,
    run,
    seed_with_applicant,
)
from tests.store.conftest import FakeClock

from saakshya.agents.challenger.checklist import run_checklist
from saakshya.contracts.enums import AgentName, AgentStatus, BlockerClass, FactBasis, Severity
from saakshya.contracts.ports import IngestionIssue

__all__ = ["clock", "conn"]  # the fixtures, used by name

CARRY = {
    "break_kind": "CARRY_FORWARD",
    "stated_paise": 12_000_00,
    "computed_paise": 10_300_00,
    "diff_paise": 1_700_00,
}
GAP = {
    "doc_type": "BANK_STATEMENT",
    "from_label": "2025-07-01",
    "to_label": "2025-07-31",
    "no_txn_reason": "STATEMENT_NOT_UPLOADED",
}


def test_a_balance_that_does_not_carry_over_is_a_high_contradiction_with_its_own_words(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    seed_with_applicant(conn, clock)
    issue = IngestionIssue(doc_id="DOC-STUB01", code="BALANCE_BREAK", params=CARRY, ev_ids=(T_ID,))
    out = run(conn, clock, FakeIngest(report(quality=(issue,))))
    assert out.status is AgentStatus.OK and out.missing == ()
    (finding,) = out.findings
    assert (finding.code, finding.basis, finding.severity) == (
        "BALANCE_BREAK",
        FactBasis.CONTRADICTION,
        Severity.HIGH,
    )
    assert finding.ev_ids == (T_ID,) and finding.params["break_kind"] == "CARRY_FORWARD"
    assert "12,000.00" in finding.summary and "10,300.00" in finding.summary
    assert "statement before it" in finding.summary
    assert out.messages == ()  # no row of this statement is in doubt, so Cash flow is not asked


def test_a_gap_between_two_statements_is_a_medium_missing_finding(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    seed_with_applicant(conn, clock)
    page = (
        store_case.statement().doc_ev_id
    )  # the page of the later statement, as the service cites it
    issue = IngestionIssue(doc_id="DOC-STUB01", code="PERIOD_GAP", params=GAP, ev_ids=(page,))
    out = run(conn, clock, FakeIngest(report(quality=(issue,))))
    assert out.status is AgentStatus.OK and out.missing == ()  # handled, never "unhandled"
    (finding,) = out.findings
    assert (finding.code, finding.basis, finding.severity) == (
        "PERIOD_GAP",
        FactBasis.MISSING,
        Severity.MEDIUM,
    )
    assert {k: finding.params[k] for k in GAP} == GAP and finding.params["doc_id"] == "DOC-STUB01"
    assert "2025-07-01" in finding.summary and "2025-07-31" in finding.summary


def test_the_challenger_can_answer_a_carry_forward_break_it_is_not_a_hard_block() -> None:
    carry = _finding(
        "F-CARRY", "BALANCE_BREAK", Severity.HIGH, FactBasis.CONTRADICTION, AgentName.INTAKE, CARRY
    )
    (objection,) = _only(
        run_checklist(_inputs(findings=(carry,), applicant_rows={EV_T})), "CHK_CONTRADICTION"
    )
    assert objection.blocker_class is BlockerClass.OVERRIDABLE


def test_a_bank_gap_is_not_a_missing_gst_return() -> None:
    gap = _finding(
        "F-GAP", "PERIOD_GAP", Severity.MEDIUM, FactBasis.MISSING, AgentName.INTAKE, GAP, ev=()
    )
    assert _only(run_checklist(_inputs(findings=(gap,))), "CHK_GST_MISSING") == []
