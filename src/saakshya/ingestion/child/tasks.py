"""Tasks that run inside the child. Never imported by the parent.

A task is `(data: bytes, params: Mapping[str, Any]) -> bytes`: it gets the document bytes and the
parameters the parent chose, and returns the JSON of a model the parent will re-validate. It may
import parsing libraries at the top of this module, because the worker imports this module only after
it has set the memory cap.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Literal

from saakshya.ingestion.child.results import (
    BankIngestReport,
    BankParseReport,
    BreakReport,
    ClassifyReport,
    FileCheckReport,
    IssueReport,
    PageSequenceReport,
    RowReport,
    StatementReport,
)
from saakshya.ingestion.page_image import draw_page
from saakshya.ingestion.parsers.application.parse import parse_application
from saakshya.ingestion.parsers.bank.extract import ExtractionError, has_picture_page
from saakshya.ingestion.parsers.bank.parse import ParsedBankStatement, parse_bank_statement
from saakshya.ingestion.parsers.bureau.parse import parse_bureau_report
from saakshya.ingestion.parsers.financials.report import financials_parse_report
from saakshya.ingestion.parsers.gst.report import gst3b_parse_report
from saakshya.ingestion.parsers.kyc.parse import parse_kyc
from saakshya.ingestion.parsers.udyam.parse import parse_udyam
from saakshya.ingestion.scan.document import scan_pdf
from saakshya.ingestion.scan.objects import ScanError
from saakshya.ingestion.scan.visible_text import visible_pages
from saakshya.ingestion.upload.report import UnlockReport
from saakshya.ingestion.validate.file_checks import check_pdf_bytes
from saakshya.ingestion.validate.limits import IngestLimits
from saakshya.ingestion.validate.password import decrypt_in_memory
from saakshya.ingestion.validate.structure import check_structure


def validate_pdf(data: bytes, params: Mapping[str, Any]) -> bytes:
    """`check_pdf_bytes`, then `check_structure` if the file is a readable, unencrypted PDF."""
    limits = IngestLimits(**params["limits"])
    result = check_pdf_bytes(data, limits)
    if result.ok:
        structure = check_structure(data, limits)
        if not structure.ok:
            report = FileCheckReport(
                ok=False,
                outcome="PATHOLOGICAL_STRUCTURE",
                error_code=structure.error_code,
                sha256=result.sha256,
                size_bytes=result.size_bytes,
                page_count=result.page_count,
                encrypted=False,
                detail=structure.detail,
            )
            return report.model_dump_json().encode()
    report = FileCheckReport(
        ok=result.ok,
        outcome=result.outcome.value,  # a test keeps the literals in step with `FileCheckOutcome`
        error_code=result.error_code,
        sha256=result.sha256,
        size_bytes=result.size_bytes,
        page_count=result.page_count,
        encrypted=result.encrypted,
        detail=result.detail,
    )
    return report.model_dump_json().encode()


def unlock_pdf(data: bytes, params: Mapping[str, Any]) -> bytes:
    """Try `params["password"]` on an encrypted PDF, in this child only. The answer is a yes or a no and the page
    count of the decrypted file; the password and the decrypted bytes never leave this process."""
    limits = IngestLimits(**params["limits"])
    password = params.get("password")
    result = decrypt_in_memory(data, password if isinstance(password, str) else "")
    if not result.ok or result.decrypted_bytes is None:
        code: Literal["E-UPL-003", "E-UPL-004", "E-UPL-005"] = (
            "E-UPL-004" if result.error_code == "E-UPL-004" else "E-UPL-003"
        )
        return UnlockReport(ok=False, error_code=code, page_count=None).model_dump_json().encode()
    check = check_pdf_bytes(result.decrypted_bytes, limits)
    if not check.ok or check.page_count is None:
        code = "E-UPL-005" if check.error_code == "E-UPL-005" else "E-UPL-004"
        return UnlockReport(ok=False, error_code=code, page_count=None).model_dump_json().encode()
    return (
        UnlockReport(ok=True, error_code=None, page_count=check.page_count)
        .model_dump_json()
        .encode()
    )


def page_image(data: bytes, params: Mapping[str, Any]) -> bytes:
    """Draw one page of a stored document as a PNG (`page_image.draw_page`)."""
    report = draw_page(data, int(params["page"]), int(params["row"]), str(params["words"]))
    return report.model_dump_json().encode()


MAX_TXNS_PER_STATEMENT = 20_000
TOO_MANY_ROWS_CODE = "E-ING-006"  # design note section 6b: more rows than `max_txns_per_statement`


def _statement_report(parsed: ParsedBankStatement) -> StatementReport:
    stated = parsed.stated
    return StatementReport(
        profile_id=parsed.profile_id,
        page_count=parsed.page_count,
        account_masked=parsed.account_masked,
        holder_name=parsed.holder_name,
        period_start=parsed.period_start,
        period_end=parsed.period_end,
        opening_paise=parsed.opening_paise,
        stated_opening_paise=stated.opening_paise if stated else None,
        stated_debits_paise=stated.debits_paise if stated else None,
        stated_credits_paise=stated.credits_paise if stated else None,
        stated_closing_paise=stated.closing_paise if stated else None,
        rows=tuple(
            RowReport(
                page=r.page,
                ordinal=r.ordinal,
                txn_date=r.txn_date,
                value_date=r.value_date,
                direction=r.direction,
                amount_paise=r.amount_paise,
                balance_paise=r.balance_paise,
                narration=r.narration,
                ref=r.ref,
            )
            for r in parsed.rows
        ),
        issues=tuple(
            IssueReport(code=i.code, kind=i.kind, page=i.page, line=i.line) for i in parsed.issues
        ),
        breaks=tuple(
            BreakReport(
                kind=b.kind.value,
                index=b.index,
                stated_paise=b.stated_paise,
                computed_paise=b.computed_paise,
            )
            for b in parsed.balance.breaks
        ),
        info_rows=parsed.info_rows,
        ignored_lines=parsed.ignored_lines,
        page_sequence=PageSequenceReport(
            issue=parsed.page_sequence.issue,
            printed_numbers=parsed.page_sequence.printed_numbers,
            pages=parsed.page_sequence.pages,
        )
        if parsed.page_sequence
        else None,
    )


def parse_bank(data: bytes, params: Mapping[str, Any]) -> bytes:
    """`parse_bank_statement` on `data`, as a `BankParseReport`. A bad file is a failure, not a raise.
    Not for unchecked bytes: the service calls `ingest_bank`, which validates first."""
    limits = IngestLimits(**params["limits"])
    result = parse_bank_statement(data, max_pages=limits.max_pages)
    if result.statement is None:
        failure = result.failure
        assert failure is not None
        report = BankParseReport(
            statement=None,
            failure_code=failure.code,
            failure_detail=failure.detail,
            failure_page=failure.page,
            failure_row=failure.row,
        )
    elif len(result.statement.rows) > MAX_TXNS_PER_STATEMENT:
        report = BankParseReport(
            statement=None,
            failure_code=TOO_MANY_ROWS_CODE,
            failure_detail="the statement has more rows than the row limit",
        )
    else:
        report = BankParseReport(
            statement=_statement_report(result.statement), failure_code=None, failure_detail=None
        )
    return report.model_dump_json().encode()


def ingest_bank(data: bytes, params: Mapping[str, Any]) -> bytes:
    """The whole child run for one bank statement document: the file and structure check, then
    `parse_bank` only if the file passed. This is the task the ingestion service uses: bytes are parsed
    only after the decompression-bomb and object-count guards, and one child pays the library import
    once (design note section 2: stages 2 to 9 of one document share one child)."""
    check = FileCheckReport.model_validate_json(validate_pdf(data, params))
    parse = BankParseReport.model_validate_json(parse_bank(data, params)) if check.ok else None
    return BankIngestReport(check=check, parse=parse).model_dump_json().encode()


def classify_pdf(data: bytes, params: Mapping[str, Any]) -> bytes:
    """The file and structure check, then the visible text of the first pages (hidden text left out) if the file
    passed: the input of the classifier. A page the reader cannot open gives no pages, not a crash. When the first
    pages show no text, whether one of them is a picture (a scan or a photo), so the refusal can say so."""
    limits = IngestLimits(**params["limits"])
    check = FileCheckReport.model_validate_json(validate_pdf(data, params))
    pages: tuple[str, ...] | None = None
    pictures = False
    if check.ok:
        try:
            pages = visible_pages(data, max_pages=limits.max_pages)
        except ScanError:
            pages = ()
        if not any(text.strip() for text in pages):  # nothing to read: is it a scan or a photo?
            try:
                pictures = has_picture_page(data, first=3)
            except ExtractionError:
                pictures = False
    return ClassifyReport(check=check, pages=pages, pictures=pictures).model_dump_json().encode()


def parse_kyc_pdf(data: bytes, params: Mapping[str, Any]) -> bytes:
    """`parse_kyc` as a `KycParseReport`. Not for unchecked bytes: the service classifies (and so checks) first."""
    limits = IngestLimits(**params["limits"])
    return parse_kyc(data, max_pages=limits.max_pages).model_dump_json().encode()


def parse_udyam_pdf(data: bytes, params: Mapping[str, Any]) -> bytes:
    """`parse_udyam` as a `UdyamParseReport`. Not for unchecked bytes."""
    limits = IngestLimits(**params["limits"])
    return parse_udyam(data, max_pages=limits.max_pages).model_dump_json().encode()


def parse_gst3b_pdf(data: bytes, params: Mapping[str, Any]) -> bytes:
    """`gst3b_parse_report` as a `GstParseReport`. Not for unchecked bytes."""
    limits = IngestLimits(**params["limits"])
    return gst3b_parse_report(data, max_pages=limits.max_pages).model_dump_json().encode()


def parse_financials_pdf(data: bytes, params: Mapping[str, Any]) -> bytes:
    """`financials_parse_report` as a `FinancialsParseReport`. Not for unchecked bytes."""
    limits = IngestLimits(**params["limits"])
    return financials_parse_report(data, max_pages=limits.max_pages).model_dump_json().encode()


def parse_application_pdf(data: bytes, params: Mapping[str, Any]) -> bytes:
    """`parse_application` as an `ApplicationParseReport`. Not for unchecked bytes."""
    limits = IngestLimits(**params["limits"])
    return parse_application(data, max_pages=limits.max_pages).model_dump_json().encode()


def parse_bureau_pdf(data: bytes, params: Mapping[str, Any]) -> bytes:
    """`parse_bureau_report` as a `BureauParseReport`. Not for unchecked bytes."""
    limits = IngestLimits(**params["limits"])
    return parse_bureau_report(data, max_pages=limits.max_pages).model_dump_json().encode()


def scan_document(data: bytes, params: Mapping[str, Any]) -> bytes:
    """`scan_pdf` on `data`, as a `ScanReport`. Not for unchecked bytes: run `validate_pdf` first.
    The scan thresholds are the accepted defaults of `ScanConfig`, constants in the scan module."""
    limits = IngestLimits(**params["limits"])
    return scan_pdf(data, max_pages=limits.max_pages).model_dump_json().encode()
