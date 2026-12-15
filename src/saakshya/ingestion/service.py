"""ingestion.service: ingest every document of a case, through ports only.

`IngestionService.ingest_case(case_id, run_no)` is what `AgentContext.ingest` will call for the Intake
agent (the orchestrator wires it, R-HK-01). Everything it touches is a port or a callable it is given:
a `CaseReader` factory for the case's documents, an `OriginalFileStore` for the uploaded bytes, an
`IngestionWriter` factory bound to `(case, run)`, and a `StatementContextProvider` for what the PDF does
not say (see `bank_evidence`). It imports no store, llm, kernel, agent or orchestrator module.

Per document:
1. the original bytes are read by content hash;
2. one child process (`child.tasks.ingest_bank`) runs the file and structure checks and, only if they
   pass, the parse. The child is limited in time and memory, and its answer is re-validated here;
3. the contract rows are built (`bank_evidence`) and written IN THIS ORDER: evidence, then the statement,
   then the document profile, and only then `mark_document_done`, the checkpoint, LAST. A worker killed
   before the checkpoint leaves rows but no checkpoint; the next run re-parses and upserts the same rows
   (same ids, same values), so nothing changes (design note section 5, idempotent replay);
4. a document that fails (unreadable, refused, no parser, no identity) gets a profile with its status and
   a catalogue code, an issue for Intake, and a checkpoint. It never stops the other documents.

A failure of the store or the original file store is not a document failure: it is raised, nothing is
checkpointed, and the next run starts again.

What this does NOT do yet (PLANNED): parsers for the other document types (those documents get
`FAILED` with `E-ING-004` and an issue, never an invented result), the hidden-text and tamper scanner
(`signals` is always empty), OCR, password prompts (an encrypted file is `NEEDS_PASSWORD`), and skipping
documents already checkpointed (there is no port to read a checkpoint; replay is safe without it).

Owner: Hansika
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: DONE for bank statements (W2-HK-06 part 3, Mon 7 Dec 2026).
STATUS: see docs/architecture/ingestion/STATUS.md.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from saakshya.contracts import ERROR_CATALOGUE
from saakshya.contracts.documents import Document, DocumentProfile
from saakshya.contracts.enums import DocType
from saakshya.contracts.ids import CaseId
from saakshya.contracts.parsed import AccountType, HolderRole
from saakshya.contracts.ports import (
    CaseReader,
    IngestionIssue,
    IngestionReport,
    IngestionWriter,
    OriginalFileStore,
)
from saakshya.ingestion.bank_evidence import BankConversion, StatementIdentity, to_bank_statement
from saakshya.ingestion.child.parent import ChildOutcome, run_in_child
from saakshya.ingestion.child.results import BankIngestReport, StatementReport
from saakshya.ingestion.validate.limits import IngestLimits

INGEST_TASK = "saakshya.ingestion.child.tasks:ingest_bank"

UNSUPPORTED_CODE: str = ERROR_CATALOGUE["E-ING-004"].code
CRASH_CODE: str = ERROR_CATALOGUE["E-ING-003"].code
FIELD_INVALID_CODE: str = ERROR_CATALOGUE["E-ING-010"].code
PASSWORD_CODE: str = ERROR_CATALOGUE["E-UPL-003"].code
CONFLICT_CODE: str = ERROR_CATALOGUE["E-ING-009"].code


@dataclass(frozen=True, slots=True)
class StatementContext:
    """What the officer's upload slot knows about a statement and the PDF does not."""

    account_holder_key: str
    account_no_hash: str
    holder_role: HolderRole
    account_type: AccountType


class StatementContextProvider(Protocol):
    def context_for(
        self, document: Document, account_masked: str | None
    ) -> StatementContext | None:
        """`account_masked` is the account number the statement itself prints (always masked), or None
        if it printed none. None back means nobody said who holds the account: the document then
        fails closed."""
        ...


CaseReaderFactory = Callable[[CaseId], CaseReader]
WriterFactory = Callable[[CaseId, int], IngestionWriter]
Runner = Callable[..., ChildOutcome[Any]]


ParseStatus = Literal["PARSED", "PARTIAL", "FAILED", "NEEDS_PASSWORD", "REJECTED"]


@dataclass(frozen=True, slots=True)
class _Result:
    profile: DocumentProfile
    issues: tuple[IngestionIssue, ...]


def _profile(
    document: Document,
    run_no: int,
    status: ParseStatus,
    *,
    error_code: str | None = None,
    encrypted: bool = False,
    pages: int = 0,
) -> DocumentProfile:
    return DocumentProfile(
        doc_id=document.doc_id,
        case_id=document.case_id,
        run_no=run_no,
        parse_status=status,
        error_code=error_code,
        encrypted=encrypted,
        revision_count=1,  # PLANNED: read from the file by the scanner (W3-HK-01)
        pages_text=pages,
        pages_ocr=0,  # PLANNED: the OCR path (W4-HK-01)
        classifier_confidence_pct=100,  # the officer's slot named the type; no classifier yet
        classified_by="OFFICER",
    )


Stage = Literal["TEXT", "TABLE", "OCR"]


def _extraction_failed(
    document: Document, code: str, stage: Stage, ev_ids: tuple[str, ...] = ()
) -> IngestionIssue:
    """`stage` is where the extraction failed: TEXT (the whole document) or TABLE (one row or value)."""
    return IngestionIssue(
        doc_id=document.doc_id,
        code="EXTRACTION_FAILED",
        params={"stage": stage, "error_code": code},
        ev_ids=ev_ids,
    )


def _failed(document: Document, run_no: int, status: ParseStatus, code: str | None) -> _Result:
    profile = _profile(document, run_no, status, error_code=code)
    issue = (_extraction_failed(document, code, "TEXT"),) if code is not None else ()
    return _Result(profile, issue)


def _issues_for(
    document: Document, statement: StatementReport, conversion: BankConversion
) -> tuple[IngestionIssue, ...]:
    pages = conversion.page_ev_ids
    rows = conversion.row_ev_ids
    issues: list[IngestionIssue] = []
    for item in statement.issues:
        issues.append(_extraction_failed(document, item.code, "TABLE", (pages[item.page - 1],)))
    for brk in statement.breaks:
        # `BALANCE_BREAK` must cite a transaction (kind T) or a field (kind F): the broken row itself,
        # the first row for the opening, the last row for the closing and the totals.
        if brk.kind == "ROW" and brk.index is not None:
            cited = (rows[brk.index],)
        elif not rows:
            # a statement with no rows whose printed balances disagree: there is no row to cite, so
            # it is a conflicting-values extraction issue (E-ING-009) on the page, never a silent drop
            issues.append(_extraction_failed(document, CONFLICT_CODE, "TABLE", (pages[-1],)))
            continue
        elif brk.kind == "OPENING":
            cited = (rows[0],)
        else:
            cited = (rows[-1],)
        issues.append(
            IngestionIssue(
                doc_id=document.doc_id,
                code="BALANCE_BREAK",
                params={
                    "break_kind": brk.kind,
                    "stated_paise": brk.stated_paise,
                    "computed_paise": brk.computed_paise,
                    "diff_paise": brk.stated_paise - brk.computed_paise,
                },
                ev_ids=cited,
            )
        )
    return tuple(issues)


class IngestionService:
    """Implements `IngestionPort`. Construct it with ports and callables; it holds no state."""

    def __init__(
        self,
        *,
        readers: CaseReaderFactory,
        originals: OriginalFileStore,
        writers: WriterFactory,
        contexts: StatementContextProvider,
        limits: IngestLimits | None = None,
        runner: Runner = run_in_child,
    ) -> None:
        self._readers = readers
        self._originals = originals
        self._writers = writers
        self._contexts = contexts
        self._limits = limits or IngestLimits()
        self._runner = runner

    def ingest_case(self, case_id: CaseId, run_no: int) -> IngestionReport:
        documents = sorted(self._readers(case_id).documents(), key=lambda d: d.doc_id)
        writer = self._writers(case_id, run_no)
        profiles: list[DocumentProfile] = []
        quality: list[IngestionIssue] = []
        for document in documents:
            result = self._ingest_document(document, run_no, writer)
            profiles.append(result.profile)
            quality.extend(result.issues)
        return IngestionReport(
            case_id=case_id,
            run_no=run_no,
            documents=tuple(profiles),
            signals=(),
            quality=tuple(quality),
        )

    # -- one document -------------------------------------------------------------------------
    def _ingest_document(self, document: Document, run_no: int, writer: IngestionWriter) -> _Result:
        if document.doc_type is not DocType.BANK_STATEMENT:
            result = _failed(
                document, run_no, "FAILED", UNSUPPORTED_CODE
            )  # no parser yet (PLANNED)
            return self._finish(writer, result)
        try:
            data = self._originals.get_original(document.case_id, document.sha256)
        except KeyError:
            return self._finish(writer, _failed(document, run_no, "FAILED", CRASH_CODE))
        outcome = self._runner(
            INGEST_TASK, data, limits=self._limits, result_model=BankIngestReport
        )
        if outcome.result is None:
            return self._finish(writer, _failed(document, run_no, "FAILED", outcome.error_code))
        report: BankIngestReport = outcome.result
        if not report.check.ok:
            if report.check.encrypted:
                return self._finish(
                    writer, _failed(document, run_no, "NEEDS_PASSWORD", PASSWORD_CODE)
                )
            return self._finish(
                writer, _failed(document, run_no, "REJECTED", report.check.error_code)
            )
        assert report.parse is not None
        if report.parse.statement is None:
            return self._finish(
                writer, _failed(document, run_no, "FAILED", report.parse.failure_code)
            )
        context = self._contexts.context_for(document, report.parse.statement.account_masked)
        if context is None:
            return self._finish(writer, _failed(document, run_no, "FAILED", FIELD_INVALID_CODE))
        statement = report.parse.statement
        conversion = to_bank_statement(
            statement,
            StatementIdentity(
                case_id=document.case_id,
                doc_id=document.doc_id,
                doc_sha256=document.sha256,
                run_no=run_no,
                account_holder_key=context.account_holder_key,
                account_no_hash=context.account_no_hash,
                holder_role=context.holder_role,
                account_type=context.account_type,
            ),
        )
        if conversion.statement is None:
            return self._finish(
                writer,
                _failed(document, run_no, "FAILED", conversion.error_code or FIELD_INVALID_CODE),
            )
        issues = _issues_for(document, statement, conversion)
        status: ParseStatus = "PARTIAL" if statement.issues else "PARSED"
        profile = _profile(document, run_no, status, pages=statement.page_count)
        writer.write_evidence(conversion.evidence)  # rows first ...
        writer.write_bank_statement(conversion.statement)
        return self._finish(writer, _Result(profile, issues))  # ... the checkpoint last

    @staticmethod
    def _finish(writer: IngestionWriter, result: _Result) -> _Result:
        writer.write_profile(result.profile)
        writer.mark_document_done(result.profile.doc_id, result.profile.parse_status)
        return result
