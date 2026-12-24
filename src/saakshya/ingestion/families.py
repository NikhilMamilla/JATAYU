"""The document families the service can parse after it has classified them (W3-HK-03 wiring): KYC record, Udyam
certificate, bureau report, financial statements and loan application. Each family is one child task (the parser), one strict result model the parent
re-validates, and one converter that turns the report into the contract document plus its evidence rows.

What the PDF does not say is supplied here from the case and the upload, never read from the document: the KYC
`subject` is `UNKNOWN` (no officer slot exists for KYC yet, and an unknown subject is never treated as the
applicant's). GST-3B is NOT here: its converter needs a keyed GSTIN hash that does not exist yet (the J2 gate), so a
GST-3B document still fails closed. Financial statements and the loan application need nothing from the case but its
identity: every value is read from the document.

Owner: Hansika
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from typing import Any, Final

from pydantic import BaseModel

from saakshya.contracts.documents import Document
from saakshya.contracts.enums import DocType
from saakshya.contracts.evidence import Evidence
from saakshya.ingestion.application_evidence import ApplicationIdentity, to_loan_application
from saakshya.ingestion.bureau_evidence import BureauIdentity, to_bureau_report
from saakshya.ingestion.child.results import FinancialsParseReport, GstParseReport
from saakshya.ingestion.financials_evidence import FinancialsIdentity, to_financial_statements
from saakshya.ingestion.gst_evidence import GstIdentity, to_gst_return
from saakshya.ingestion.kyc_evidence import KycIdentity, to_kyc_pack
from saakshya.ingestion.parsers.application.report import ApplicationParseReport
from saakshya.ingestion.parsers.bureau.report import BureauParseReport
from saakshya.ingestion.parsers.kyc.report import KycParseReport
from saakshya.ingestion.parsers.udyam.report import UdyamParseReport
from saakshya.ingestion.udyam_evidence import UdyamIdentity, to_udyam_record


@dataclass(frozen=True, slots=True)
class FamilyResult:
    """The parser's report turned into a document. `error_code` is set exactly when `parsed` is None."""

    parsed: BaseModel | None
    evidence: tuple[Evidence, ...]
    error_code: str | None
    pages: int
    partial: bool
    """True when the parser left lines or values out (it reported issues)."""


def _failure(code: str | None) -> FamilyResult:
    return FamilyResult(None, (), code, 0, False)


def _kyc(report: KycParseReport, document: Document, run_no: int) -> FamilyResult:
    if report.kyc is None:
        return _failure(report.failure_code)
    done = to_kyc_pack(
        report.kyc,
        KycIdentity(
            case_id=document.case_id,
            doc_id=document.doc_id,
            doc_sha256=document.sha256,
            run_no=run_no,
            # the officer put it in the slot "KYC of the business", so it is claimed to be the applicant's;
            # Credit Risk still compares its name and PAN with the application and the Udyam certificate
            subject="APPLICANT" if document.doc_type is DocType.KYC else "UNKNOWN",
        ),
    )
    if done.pack is None:
        return _failure(done.error_code)
    return FamilyResult(
        done.pack, done.evidence, None, report.kyc.page_count, bool(report.kyc.issues)
    )


def _udyam(report: UdyamParseReport, document: Document, run_no: int) -> FamilyResult:
    if report.udyam is None:
        return _failure(report.failure_code)
    done = to_udyam_record(
        report.udyam,
        UdyamIdentity(
            case_id=document.case_id,
            doc_id=document.doc_id,
            doc_sha256=document.sha256,
            run_no=run_no,
        ),
    )
    if done.record is None:
        return _failure(done.error_code)
    return FamilyResult(
        done.record, done.evidence, None, report.udyam.page_count, bool(report.udyam.issues)
    )


def _bureau(report: BureauParseReport, document: Document, run_no: int) -> FamilyResult:
    if report.bureau is None:
        return _failure(report.failure_code)
    done = to_bureau_report(
        report.bureau,
        BureauIdentity(
            case_id=document.case_id,
            doc_id=document.doc_id,
            doc_sha256=document.sha256,
            run_no=run_no,
        ),
    )
    if done.report is None:
        return _failure(done.error_code)
    return FamilyResult(
        done.report, done.evidence, None, report.bureau.page_count, bool(report.bureau.issues)
    )


def _application(report: ApplicationParseReport, document: Document, run_no: int) -> FamilyResult:
    if report.application is None:
        return _failure(report.failure_code)
    done = to_loan_application(
        report.application,
        ApplicationIdentity(
            case_id=document.case_id,
            doc_id=document.doc_id,
            doc_sha256=document.sha256,
            run_no=run_no,
        ),
    )
    if done.application is None:
        return _failure(done.error_code)
    return FamilyResult(
        done.application,
        done.evidence,
        None,
        report.application.page_count,
        bool(report.application.issues),
    )


def _financials(report: FinancialsParseReport, document: Document, run_no: int) -> FamilyResult:
    if report.statements is None:
        return _failure(report.failure_code)
    done = to_financial_statements(
        report.statements,
        FinancialsIdentity(
            case_id=document.case_id,
            doc_id=document.doc_id,
            doc_sha256=document.sha256,
            run_no=run_no,
        ),
    )
    if done.statements is None:
        return _failure(done.error_code)
    # a profit that does not add up is kept as printed, and the document is PARTIAL, never repaired
    partial = bool(report.statements.issues or report.statements.breaks)
    return FamilyResult(done.statements, done.evidence, None, report.statements.page_count, partial)


def _gst3b(report: GstParseReport, document: Document, run_no: int) -> FamilyResult:
    if report.gst_return is None:
        return _failure(report.failure_code)
    masked = report.gst_return.gstin_masked or "NOT PRINTED"
    done = to_gst_return(
        report.gst_return,
        GstIdentity(
            case_id=document.case_id,
            doc_id=document.doc_id,
            doc_sha256=document.sha256,
            run_no=run_no,
            # an identity inside this case only, from the masked number (as for bank accounts, decision 61):
            # the full GSTIN never leaves the reader, so it is neither hashed nor stored
            gstin_hash=sha256(f"gstin-v1|{document.case_id}|{masked}".encode()).hexdigest(),
        ),
    )
    if done.gst_return is None:
        return _failure(done.error_code)
    partial = bool(report.gst_return.issues or report.gst_return.breaks)
    return FamilyResult(done.gst_return, done.evidence, None, report.gst_return.page_count, partial)


@dataclass(frozen=True, slots=True)
class Family:
    task: str
    result_model: type[BaseModel]
    convert: Callable[[Any, Document, int], FamilyResult]


_TASKS = "saakshya.ingestion.child.tasks:"
FAMILIES: Final[dict[DocType, Family]] = {
    DocType.KYC: Family(_TASKS + "parse_kyc_pdf", KycParseReport, _kyc),
    DocType.UDYAM: Family(_TASKS + "parse_udyam_pdf", UdyamParseReport, _udyam),
    DocType.BUREAU_REPORT: Family(_TASKS + "parse_bureau_pdf", BureauParseReport, _bureau),
    DocType.LOAN_APPLICATION: Family(
        _TASKS + "parse_application_pdf", ApplicationParseReport, _application
    ),
    DocType.GST_RETURN_3B: Family(_TASKS + "parse_gst3b_pdf", GstParseReport, _gst3b),
    DocType.FINANCIAL_STATEMENTS: Family(
        _TASKS + "parse_financials_pdf", FinancialsParseReport, _financials
    ),
}
