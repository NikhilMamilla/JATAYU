"""`StoreCaseReader`: the store's implementation of `contracts.ports.CaseReader`.

Owner: Nikhil. Allowed imports: contracts, stdlib only.

Bound to one `(case_id, run_no)` and ALWAYS filters by that `run_no` (master.md 8.3: "stale
results from an old run are invisible"). `policy_results()`/`proposals()`/`cam_versions()`
(CCR-002 item 12, contracts 0.2.4) are now implemented — the earlier "deferred" note no longer
applies.
"""

from __future__ import annotations

import sqlite3

from saakshya.contracts.cam import CamVersion
from saakshya.contracts.documents import Document
from saakshya.contracts.enums import ObjectionStatus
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
from saakshya.contracts.policy import PolicyResult
from saakshya.contracts.ports import ScanSignal
from saakshya.contracts.proposal import LoanProposal
from saakshya.contracts.risk import RiskAssessment
from saakshya.contracts.transactions import Transaction
from saakshya.store.repos import (
    bank_statements,
    cam_versions,
    documents,
    findings,
    metrics,
    objections,
    parsed_docs,
    policy_results,
    proposals,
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
        """The agents' view: withdrawn (`SUPERSEDED`) findings are hidden (decisions entry 42).
        `findings.list_findings` is the raw listing and still returns them."""
        return tuple(
            f
            for f in findings.list_findings(self._conn, self._case_id, self._run_no)
            if f.status != ObjectionStatus.SUPERSEDED
        )

    def objections(self) -> tuple[Objection, ...]:
        return objections.list_objections(self._conn, self._case_id, self._run_no)

    def get_risk_assessment(self, case_id: CaseId, run_no: int) -> RiskAssessment | None:
        return _get_risk_assessment(self._conn, case_id, run_no)

    def policy_results(self) -> tuple[PolicyResult, ...]:
        return policy_results.list_policy_results(self._conn, self._case_id, self._run_no)

    def proposals(self) -> tuple[LoanProposal, ...]:
        return proposals.list_proposals(self._conn, self._case_id, self._run_no)

    def cam_versions(self) -> tuple[CamVersion, ...]:
        return cam_versions.list_cam_versions(self._conn, self._case_id, self._run_no)

    def scan_signals(self) -> tuple[ScanSignal, ...]:
        """CCR-001 item 8.2. No store table exists yet (the ingestion writer, item 11, is
        Week-2 work) — always empty until that lands, same precedent as `proposals()` above."""
        return ()
