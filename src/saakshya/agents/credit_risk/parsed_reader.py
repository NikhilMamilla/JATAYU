"""A `CaseReader` that gives the Credit-Risk agent the parsed identity documents (W3-RS-01).

Owner: Rishith. Allowed imports: contracts (and this package). Pure: no I/O, no clock, no LLM.
Status: IN_REVIEW. NOT USED ON THE LIVE PATH: the worker does not run the parsers yet (R-HK-01, and document
classification is not built), so nothing builds this reader outside the tests and every run, the demo included, still
reads the seeded records.

It takes the contract records that `saakshya.ingestion.*_evidence` make from the parsed KYC, Udyam, bureau and
loan-application documents. An agent may not import ingestion (`.importlinter`), so the caller parses and converts.
No scoring rule, fact rule or thin-file rule is changed here: `facts.py`, `checks.py` and the scorecard read the parsed
records exactly as they read the seeded ones.

For each kind of document, on its own:
- `None`: no such document was parsed; the base reader answers (the seeded fallback);
- a tuple: only these records are used, never mixed with the base reader's. An EMPTY tuple means a document was there
  but was refused, and then the facts are missing: a refused document never falls back to seeded values. An empty
  bureau tuple gives the thin-file card, as a case with no bureau report does today.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final, Literal

from saakshya.contracts.cam import CamVersion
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
from saakshya.contracts.policy import PolicyResult
from saakshya.contracts.ports import CaseReader, ScanSignal
from saakshya.contracts.proposal import LoanProposal
from saakshya.contracts.risk import RiskAssessment
from saakshya.contracts.transactions import Transaction

ERROR_OTHER_CASE: Final = "a parsed record belongs to another case"
Source = Literal["PARSED", "BASE"]


@dataclass(frozen=True, slots=True)
class ParsedDocuments:
    """The parsed identity documents of one case. `None` and `()` differ: see the module docstring."""

    kyc_packs: tuple[KycPack, ...] | None = None
    udyam_records: tuple[UdyamRecord, ...] | None = None
    bureau_reports: tuple[BureauReport, ...] | None = None
    loan_applications: tuple[LoanApplication, ...] | None = None


class ParsedDocumentsReader:
    """`base`, with the four identity-document reads answered from `parsed` where it has them."""

    def __init__(self, base: CaseReader, parsed: ParsedDocuments, *, case_id: CaseId) -> None:
        """Raises `ValueError` for a record of another case. `KycPack` carries no case id, so the caller must take the
        pack from this case's own document."""
        case_ids = {
            *(r.case_id for r in parsed.udyam_records or ()),
            *(r.case_id for r in parsed.bureau_reports or ()),
            *(r.case_id for r in parsed.loan_applications or ()),
        }
        if case_ids - {case_id}:
            raise ValueError(ERROR_OTHER_CASE)
        self._base = base
        self._parsed = parsed

    @property
    def sources(self) -> Mapping[str, Source]:
        """Which side answers each identity-document read, for a log line or a test. No document values."""
        parsed = self._parsed
        return {
            "KYC": "BASE" if parsed.kyc_packs is None else "PARSED",
            "UDYAM": "BASE" if parsed.udyam_records is None else "PARSED",
            "BUREAU": "BASE" if parsed.bureau_reports is None else "PARSED",
            "LOAN_APPLICATION": "BASE" if parsed.loan_applications is None else "PARSED",
        }

    # ------------------------------------------------------------ the four parsed reads
    def kyc_packs(self) -> tuple[KycPack, ...]:
        parsed = self._parsed.kyc_packs
        return self._base.kyc_packs() if parsed is None else parsed

    def udyam_records(self) -> tuple[UdyamRecord, ...]:
        parsed = self._parsed.udyam_records
        return self._base.udyam_records() if parsed is None else parsed

    def bureau_reports(self) -> tuple[BureauReport, ...]:
        parsed = self._parsed.bureau_reports
        return self._base.bureau_reports() if parsed is None else parsed

    def loan_applications(self) -> tuple[LoanApplication, ...]:
        parsed = self._parsed.loan_applications
        return self._base.loan_applications() if parsed is None else parsed

    # ------------------------------------------------------------ everything else is the base reader's
    def documents(self) -> tuple[Document, ...]:
        return self._base.documents()

    def transactions(self) -> tuple[Transaction, ...]:
        return self._base.transactions()

    def bank_statements(self) -> tuple[BankStatement, ...]:
        return self._base.bank_statements()

    def gst_returns(self) -> tuple[GstReturn, ...]:
        return self._base.gst_returns()

    def itr_returns(self) -> tuple[ItrReturn, ...]:
        return self._base.itr_returns()

    def financial_statements(self) -> tuple[FinancialStatements, ...]:
        return self._base.financial_statements()

    def metrics(self) -> tuple[Metric, ...]:
        return self._base.metrics()

    def findings(self) -> tuple[Finding, ...]:
        return self._base.findings()

    def objections(self) -> tuple[Objection, ...]:
        return self._base.objections()

    def get_risk_assessment(self, case_id: CaseId, run_no: int) -> RiskAssessment | None:
        return self._base.get_risk_assessment(case_id, run_no)

    def policy_results(self) -> tuple[PolicyResult, ...]:
        return self._base.policy_results()

    def proposals(self) -> tuple[LoanProposal, ...]:
        return self._base.proposals()

    def cam_versions(self) -> tuple[CamVersion, ...]:
        return self._base.cam_versions()

    def scan_signals(self) -> tuple[ScanSignal, ...]:
        return self._base.scan_signals()
