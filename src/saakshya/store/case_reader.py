"""`StoreCaseReader`: the store's implementation of `contracts.ports.CaseReader`.

Owner: Nikhil. Allowed imports: contracts, stdlib only.

Bound to one `(case_id, run_no)` and ALWAYS filters by that `run_no` (master.md 8.3: "stale
results from an old run are invisible"). `proposals()` is not part of the current `CaseReader`
protocol (`contracts/ports.py`'s own docstring: deferred, `LoanProposal` came later in the build
order) — this reader does not add it.
"""

from __future__ import annotations

import sqlite3

from saakshya.contracts.documents import Document
from saakshya.contracts.findings import Finding
from saakshya.contracts.ids import CaseId
from saakshya.contracts.metrics import Metric
from saakshya.contracts.objections import Objection
from saakshya.contracts.parsed import (
    BankStatement,
    BureauReport,
    FinancialStatements,
    GstReturn,
    ItrReturn,
    KycPack,
    LoanApplication,
    UdyamRecord,
)
from saakshya.contracts.ports import ScanSignal
from saakshya.contracts.risk import RiskAssessment
from saakshya.contracts.transactions import Transaction
from saakshya.store.repos import (
    bank_statements,
    documents,
    findings,
    metrics,
    objections,
    parsed_docs,
)
from saakshya.store.repos.risk_assessments import get_risk_assessment as _get_risk_assessment


class StoreCaseReader:
    """Bound to one `(case_id, run_no)`. See module docstring."""

    def __init__(self, conn: sqlite3.Connection, *, case_id: CaseId, run_no: int) -> None:
        self._conn = conn
        self._case_id = case_id
        self._run_no = run_no

    def documents(self) -> tuple[Document, ...]:
        return documents.list_documents(self._conn, self._case_id)

    def transactions(self) -> tuple[Transaction, ...]:
        return tuple(txn for statement in self.bank_statements() for txn in statement.transactions)

    def bank_statements(self) -> tuple[BankStatement, ...]:
        return bank_statements.list_bank_statements(self._conn, self._case_id, self._run_no)

    def gst_returns(self) -> tuple[GstReturn, ...]:
        return parsed_docs.list_gst_returns(self._conn, self._case_id, self._run_no)

    def itr_returns(self) -> tuple[ItrReturn, ...]:
        return parsed_docs.list_itr_returns(self._conn, self._case_id, self._run_no)

    def financial_statements(self) -> tuple[FinancialStatements, ...]:
        return parsed_docs.list_financial_statements(self._conn, self._case_id, self._run_no)

    def kyc_packs(self) -> tuple[KycPack, ...]:
        return parsed_docs.list_kyc_packs(self._conn, self._case_id, self._run_no)

    def udyam_records(self) -> tuple[UdyamRecord, ...]:
        return parsed_docs.list_udyam_records(self._conn, self._case_id, self._run_no)

    def bureau_reports(self) -> tuple[BureauReport, ...]:
        return parsed_docs.list_bureau_reports(self._conn, self._case_id, self._run_no)

    def loan_applications(self) -> tuple[LoanApplication, ...]:
        return parsed_docs.list_loan_applications(self._conn, self._case_id, self._run_no)

    def metrics(self) -> tuple[Metric, ...]:
        return metrics.list_metrics(self._conn, self._case_id, self._run_no)

    def findings(self) -> tuple[Finding, ...]:
        return findings.list_findings(self._conn, self._case_id, self._run_no)

    def objections(self) -> tuple[Objection, ...]:
        return objections.list_objections(self._conn, self._case_id, self._run_no)

    def get_risk_assessment(self, case_id: CaseId, run_no: int) -> RiskAssessment | None:
        return _get_risk_assessment(self._conn, case_id, run_no)

    def scan_signals(self) -> tuple[ScanSignal, ...]:
        """CCR-001 item 8.2. No store table exists yet (the ingestion writer, item 11, is
        Week-2 work) — always empty until that lands, same precedent as `proposals()` above."""
        return ()
