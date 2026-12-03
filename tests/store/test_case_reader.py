"""`StoreCaseReader` contract checks: bound to one (case_id, run_no), filters by run_no, and
flattens bank-statement transactions."""

from __future__ import annotations

import sqlite3

import pytest
from tests.store.conftest import FakeClock

from saakshya.contracts.enums import AgentName, FactBasis, Severity
from saakshya.contracts.findings import Finding
from saakshya.contracts.ids import make_ev_id
from saakshya.contracts.parsed import BankStatement
from saakshya.contracts.transactions import Transaction
from saakshya.store import db
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.repos import bank_statements, cases, findings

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
