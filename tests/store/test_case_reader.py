"""`StoreCaseReader` contract checks: bound to one (case_id, run_no), filters by run_no, and
flattens bank-statement transactions."""

from __future__ import annotations

import sqlite3

import pytest
from tests.store.conftest import FakeClock

from saakshya.contracts.cam import CamSentence, CamVersion
from saakshya.contracts.enums import AgentName, FactBasis, ObjectionStatus, RuleKind, Severity
from saakshya.contracts.findings import Finding
from saakshya.contracts.ids import make_ev_id
from saakshya.contracts.parsed import BankStatement
from saakshya.contracts.policy import PolicyResult
from saakshya.contracts.proposal import LoanProposal
from saakshya.contracts.transactions import Transaction
from saakshya.store import db
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.repos import (
    bank_statements,
    cam_versions,
    cases,
    findings,
    policy_results,
    proposals,
)

pytestmark = pytest.mark.unit

_CASE_ID = "CASE-READER01"
_SHA = "c" * 64
_ACCOUNT_HASH = "d" * 64


def _seed(conn: sqlite3.Connection, clock: FakeClock) -> None:
    with db.transaction(conn):
        cases.insert_case(
            conn,
            case_id=_CASE_ID,
            applicant_name="Reader Co",
            created_by="user-1",
            synthetic=True,
            at=clock.now(),
        )
        txn = Transaction(
            ev_id=make_ev_id(_SHA, "T", 1, 1),
            statement_id="STMT-AAAAAA-01",
            account_holder_key="holder-1",
            account_no_hash=_ACCOUNT_HASH,
            seq=1,
            txn_date="2026-04-05",
            direction="CR",
            amount_paise=50_00,
            narration="deposit",
        )
        statement = BankStatement(
            statement_id="STMT-AAAAAA-01",
            doc_ev_id=make_ev_id(_SHA, "P", 1, 0),
            account_holder_key="holder-1",
            account_no_hash=_ACCOUNT_HASH,
            holder_role="APPLICANT",
            account_type="SAVINGS",
            period_start="2026-04-01",
            period_end="2026-04-30",
            transactions=(txn,),
        )
        bank_statements.insert_bank_statement(conn, _CASE_ID, 1, statement, at=clock.now())
        findings.insert_finding(
            conn,
            _CASE_ID,
            Finding(
                finding_id="FINDING-R1",
                code="BALANCE_BREAK",
                severity=Severity.HIGH,
                basis=FactBasis.CONTRADICTION,
                agent=AgentName.CASH_FLOW,
                run_no=1,
                summary="run 1 finding",
                params={
                    "break_kind": "ROW",
                    "stated_paise": 100,
                    "computed_paise": 200,
                    "diff_paise": 100,
                },
                ev_ids=(txn.ev_id,),
            ),
            at=clock.now(),
        )
        findings.insert_finding(
            conn,
            _CASE_ID,
            Finding(
                finding_id="FINDING-R2",
                code="BALANCE_BREAK",
                severity=Severity.HIGH,
                basis=FactBasis.CONTRADICTION,
                agent=AgentName.CASH_FLOW,
                run_no=2,
                summary="run 2 finding",
                params={
                    "break_kind": "ROW",
                    "stated_paise": 100,
                    "computed_paise": 200,
                    "diff_paise": 100,
                },
                ev_ids=(txn.ev_id,),
            ),
            at=clock.now(),
        )


def test_bank_statements_and_transactions_are_flattened(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _seed(conn, clock)
    reader = StoreCaseReader(conn, case_id=_CASE_ID, run_no=1)
    statements = reader.bank_statements()
    assert len(statements) == 1
    txns = reader.transactions()
    assert len(txns) == 1
    assert txns[0].statement_id == "STMT-AAAAAA-01"


def test_findings_are_filtered_by_run_no(conn: sqlite3.Connection, clock: FakeClock) -> None:
    _seed(conn, clock)
    run1 = StoreCaseReader(conn, case_id=_CASE_ID, run_no=1)
    run2 = StoreCaseReader(conn, case_id=_CASE_ID, run_no=2)
    assert [f.finding_id for f in run1.findings()] == ["FINDING-R1"]
    assert [f.finding_id for f in run2.findings()] == ["FINDING-R2"]


def test_empty_run_returns_empty_tuples(conn: sqlite3.Connection, clock: FakeClock) -> None:
    _seed(conn, clock)
    reader = StoreCaseReader(conn, case_id=_CASE_ID, run_no=99)
    assert reader.findings() == ()
    assert reader.bank_statements() == ()
    assert reader.transactions() == ()
    assert reader.get_risk_assessment(_CASE_ID, 99) is None


_OTHER_CASE_ID = "CASE-READER02"


def _policy_result() -> PolicyResult:
    return PolicyResult(
        rule_id="POL-DSCR-001",
        outcome="PASS",
        kind=RuleKind.HARD,
        value_shown="1.41",
        threshold_shown="1.25",
        reason_code="PASS",
        clause_ref="POL-5.1",
        stage="PROPOSAL",
    )


def _proposal(proposal_id: str) -> LoanProposal:
    return LoanProposal(
        proposal_id=proposal_id,
        case_id=_CASE_ID,
        run_no=1,
        amount_paise=5_00_000,
        tenure_months=12,
        emi_paise=45_000,
        rate_bps=1200,
        binding_constraint="REQUESTED",
        risk_grade="B",
        sanctionable=True,
        rounding_unit_paise=1_00_000,
        proposal_hash="a" * 64,
    )


def _cam_version(cam_id: str) -> CamVersion:
    sentence = CamSentence(
        sentence_id=f"SENT-{cam_id}",
        section="SUMMARY",
        claim_ids=("CLAIM-1",),
        template="t",
        rendered_text="x",
    )
    return CamVersion(
        cam_id=cam_id,
        case_id=_CASE_ID,
        run_no=1,
        version_no=1,
        sentences=(sentence,),
        deleted_count=0,
        total_candidate_sentences=1,
        cam_hash="b" * 64,
    )


def test_policy_results_proposals_cam_versions_scoped_by_run_and_case(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _seed(conn, clock)
    with db.transaction(conn):
        cases.insert_case(
            conn,
            case_id=_OTHER_CASE_ID,
            applicant_name="Other Co",
            created_by="user-1",
            synthetic=True,
            at=clock.now(),
        )
        policy_results.insert_policy_result(conn, _CASE_ID, 1, _policy_result(), at=clock.now())
        proposals.insert_proposal(conn, _proposal("PROP-READER1"), at=clock.now())
        cam_versions.insert_cam_version(conn, _cam_version("CAM-READER1"), at=clock.now())

    run1 = StoreCaseReader(conn, case_id=_CASE_ID, run_no=1)
    run2 = StoreCaseReader(conn, case_id=_CASE_ID, run_no=2)
    other_case = StoreCaseReader(conn, case_id=_OTHER_CASE_ID, run_no=1)

    assert len(run1.policy_results()) == 1
    assert len(run1.proposals()) == 1
    assert len(run1.cam_versions()) == 1

    # wrong run excluded
    assert run2.policy_results() == ()
    assert run2.proposals() == ()
    assert run2.cam_versions() == ()

    # wrong case excluded
    assert other_case.policy_results() == ()
    assert other_case.proposals() == ()
    assert other_case.cam_versions() == ()


def test_policy_results_proposals_cam_versions_empty_when_none_written(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _seed(conn, clock)
    reader = StoreCaseReader(conn, case_id=_CASE_ID, run_no=1)
    assert reader.policy_results() == ()
    assert reader.proposals() == ()
    assert reader.cam_versions() == ()


def test_findings_hides_superseded_but_the_raw_listing_keeps_them(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """DECISIONS_LOG entry 42: the agents' view excludes withdrawn findings; the store listing
    (audit view, officer UI) still returns them."""
    _seed(conn, clock)
    (raw,) = findings.list_findings(conn, _CASE_ID, 1)
    with db.transaction(conn):
        findings.replace_finding(
            conn, raw.model_copy(update={"status": ObjectionStatus.SUPERSEDED}), at=clock.now()
        )
    assert StoreCaseReader(conn, case_id=_CASE_ID, run_no=1).findings() == ()
    (still,) = findings.list_findings(conn, _CASE_ID, 1)
    assert still.status == ObjectionStatus.SUPERSEDED
    # other runs and other statuses are unaffected
    assert [f.finding_id for f in StoreCaseReader(conn, case_id=_CASE_ID, run_no=2).findings()] == [
        "FINDING-R2"
    ]


def test_a_second_run_keeps_the_same_statement_too(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """The case was sent back for another paper: the bank statement is the same file in both runs."""
    _seed(conn, clock)
    first = StoreCaseReader(conn, case_id=_CASE_ID, run_no=1).bank_statements()
    with db.transaction(conn):
        assert bank_statements.insert_bank_statement(conn, _CASE_ID, 2, first[0], at=clock.now())
        assert not bank_statements.insert_bank_statement(
            conn, _CASE_ID, 2, first[0], at=clock.now()
        )
    assert StoreCaseReader(conn, case_id=_CASE_ID, run_no=2).bank_statements() == first
    assert StoreCaseReader(conn, case_id=_CASE_ID, run_no=1).bank_statements() == first
