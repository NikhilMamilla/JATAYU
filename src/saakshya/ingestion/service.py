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

The hidden-text and tamper scanner (`scan_document`) runs in its own limited child on every document that passed the
file check, including one whose statement is later refused. Its signals are written after the profile and before the
checkpoint (`write_scan_signals`) and returned in `IngestionReport.signals`. A scan that failed or is incomplete is a
visible `EXTRACTION_FAILED` issue: no signals is never read as "nothing hidden" unless the scan was complete.

A failure of the store or the original file store is not a document failure: it is raised, nothing is
checkpointed, and the next run starts again.

What this does NOT do yet (PLANNED): parsers for the other document types (those documents get
`FAILED` with `E-ING-004` and an issue, never an invented result), OCR, password prompts (an encrypted file is `NEEDS_PASSWORD`), and skipping
documents already checkpointed (there is no port to read a checkpoint; replay is safe without it).

Owner: Hansika
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: DONE for bank statements (W2-HK-06 part 3, Mon 7 Dec 2026).
STATUS: see docs/architecture/ingestion/STATUS.md.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any, Literal, Protocol

from saakshya.contracts import ERROR_CATALOGUE
from saakshya.contracts.documents import Document, DocumentProfile
from saakshya.contracts.enums import DocType
from saakshya.contracts.ids import CaseId
from saakshya.contracts.parsed import AccountType, BankStatement, HolderRole
from saakshya.contracts.ports import (
    CaseReader,
    IngestionIssue,
    IngestionReport,
    IngestionWriter,
    OriginalFileStore,
    ScanSignal,
)
from saakshya.ingestion.ahead import Ahead, Job, workers
from saakshya.ingestion.bank_evidence import BankConversion, StatementIdentity, to_bank_statement
from saakshya.ingestion.child.parent import ChildOutcome, run_in_child
from saakshya.ingestion.child.results import BankIngestReport, ClassifyReport, StatementReport
from saakshya.ingestion.classify.rules import classify_text, decide
from saakshya.ingestion.families import FAMILIES, Family
from saakshya.ingestion.normalize.carry_forward import carry_forward_issues
from saakshya.ingestion.scan.report import ScanReport
from saakshya.ingestion.scan.signals import to_scan_signals
from saakshya.ingestion.validate.limits import IngestLimits

INGEST_TASK = "saakshya.ingestion.child.tasks:ingest_bank"
SCAN_TASK = "saakshya.ingestion.child.tasks:scan_document"
CLASSIFY_TASK = "saakshya.ingestion.child.tasks:classify_pdf"

UNSUPPORTED_CODE: str = ERROR_CATALOGUE["E-ING-004"].code
PICTURE_CODE: str = ERROR_CATALOGUE["E-ING-011"].code
CRASH_CODE: str = ERROR_CATALOGUE["E-ING-003"].code
FIELD_INVALID_CODE: str = ERROR_CATALOGUE["E-ING-010"].code
PASSWORD_CODE: str = ERROR_CATALOGUE["E-UPL-003"].code
CONFLICT_CODE: str = ERROR_CATALOGUE["E-ING-009"].code
SCAN_INCOMPLETE_CODE: str = ERROR_CATALOGUE["E-ING-005"].code
ACCOUNT_CONFLICT_CODE: str = ERROR_CATALOGUE["E-ING-012"].code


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
    signals: tuple[ScanSignal, ...] = ()


Classification = tuple[int, Literal["RULE", "OFFICER"]]
"""The profile's `(classifier_confidence_pct, classified_by)`."""
UNCLASSIFIED: Classification = (0, "OFFICER")
"""Before the classifier has read the document (it was unreadable, rejected or password protected) the officer's slot
is the only claim about its type, and nothing has scored it."""


def _profile(
    document: Document,
    run_no: int,
    status: ParseStatus,
    *,
    error_code: str | None = None,
    encrypted: bool = False,
    pages: int = 0,
    classification: Classification = UNCLASSIFIED,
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
        classifier_confidence_pct=classification[0],
        classified_by=classification[1],
    )


Stage = Literal["TEXT", "TABLE", "OCR", "SCAN", "OPENING"]


def _extraction_failed(
    document: Document,
    code: str,
    stage: Stage,
    ev_ids: tuple[str, ...] = (),
    where: tuple[int, int] | None = None,
) -> IngestionIssue:
    """`stage` is where the extraction failed: TEXT (the whole document), TABLE (one row or value), OCR, or SCAN (the
    hidden-text and tamper scan: it failed, did not finish, or dropped signals; CCR-008 keys on this stage). `where`
    is (page, row) for a statement refused because its figures stop adding up in one place (E-ING-009)."""
    params: dict[str, str | int | bool] = {"stage": stage, "error_code": code}
    if where is not None:
        params["page"], params["row"] = where
    return IngestionIssue(
        doc_id=document.doc_id,
        code="EXTRACTION_FAILED",
        params=params,
        ev_ids=ev_ids,
    )


def _failed(
    document: Document,
    run_no: int,
    status: ParseStatus,
    code: str | None,
    classification: Classification = UNCLASSIFIED,
    where: tuple[int, int] | None = None,
) -> _Result:
    profile = _profile(document, run_no, status, error_code=code, classification=classification)
    issue = (_extraction_failed(document, code, "TEXT", where=where),) if code is not None else ()
    return _Result(profile, issue)


def _issues_for(
    document: Document, statement: StatementReport, conversion: BankConversion
) -> tuple[IngestionIssue, ...]:
    pages = conversion.page_ev_ids
    rows = conversion.row_ev_ids
    issues: list[IngestionIssue] = []
    for item in statement.issues:
        stage: Stage = "OPENING" if item.kind == "OPENING" else "TABLE"
        issues.append(_extraction_failed(document, item.code, stage, (pages[item.page - 1],)))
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
    if statement.page_sequence is not None:
        # the printed page numbers do not match the pages: flagged on those pages, never filled in (design D17, D18)
        issues.append(
            IngestionIssue(
                doc_id=document.doc_id,
                code="PAGE_SEQUENCE",
                params={
                    "issue": statement.page_sequence.issue,
                    "printed_numbers": statement.page_sequence.printed_numbers,
                },
                ev_ids=tuple(pages[page - 1] for page in statement.page_sequence.pages),
            )
        )
    return tuple(issues)


@dataclass
class _Account:
    """What the first document of an account hash was: its holder key and account type, and the periods read."""

    fingerprint: tuple[str, str]
    periods: list[tuple[date, date]]
    statements: list[tuple[str, BankStatement]] = field(default_factory=list)
    """(doc id, statement) of every statement read for the hash, for the carry-forward check after all are read."""


def _overlap(left: tuple[date, date], right: tuple[date, date]) -> bool:
    """Whether two inclusive periods share at least one day."""
    return left[0] <= right[1] and right[0] <= left[1]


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
        workers_at_once: int | None = None,
    ) -> None:
        self._readers = readers
        self._originals = originals
        self._writers = writers
        self._contexts = contexts
        self._limits = limits or IngestLimits()
        self._base = runner
        self._runner = runner
        self._workers = workers_at_once or workers()
        self._holders: frozenset[str] = frozenset()

    def ingest_case(self, case_id: CaseId, run_no: int) -> IngestionReport:
        uploaded = self._readers(case_id).documents()  # the oldest upload first
        documents = sorted(uploaded, key=lambda d: d.doc_id)
        writer = self._writers(case_id, run_no)
        profiles: list[DocumentProfile] = []
        quality: list[IngestionIssue] = []
        signals: list[ScanSignal] = []
        # who has a statement in this case, so that a name a bank cut short can be completed
        stated = (
            self._contexts.context_for(d, "XXXX0000")
            for d in documents
            if d.doc_type is DocType.BANK_STATEMENT
        )
        self._holders = frozenset(c.account_holder_key for c in stated if c is not None)
        accounts: dict[str, _Account] = {}  # account hash -> what the first document of it was
        data = {d.doc_id: self._original(d) for d in documents}
        # Side by side only when each read has its own process: the PDF library is not safe in two threads of one.
        jobs = self._jobs(documents, data) if self._base is run_in_child else []
        results: dict[str, _Result] = {}
        ahead = Ahead(self._base, jobs, self._limits, self._workers)
        self._runner = ahead
        try:
            # always in the same order, so "the second" is the same one on every run
            for document in self._best_statement_first(documents, uploaded, data):
                results[document.doc_id] = self._ingest_document(
                    document, run_no, writer, accounts, data[document.doc_id]
                )
        finally:
            self._runner = self._base
            ahead.close()
        # Only now are all statements of an account known: each must start where the one before it ended (H1).
        read = [s for account in accounts.values() for s in account.statements]
        for doc_id, extra in carry_forward_issues(read).items():
            found = results[doc_id]
            results[doc_id] = replace(found, issues=(*found.issues, *extra))
        for document in documents:  # the report stays in document id order
            result = results[document.doc_id]
            profiles.append(result.profile)
            quality.extend(result.issues)
            signals.extend(result.signals)
        return IngestionReport(
            case_id=case_id,
            run_no=run_no,
            documents=tuple(profiles),
            signals=tuple(signals),
            quality=tuple(quality),
        )

    def _best_statement_first(
        self,
        documents: list[Document],
        uploaded: Sequence[Document],
        data: dict[str, bytes | None],
    ) -> list[Document]:
        """Of two statements for the same account and period the first one read stays. A statement with a row that does
        not add up goes last, so a fresh one takes its place, whichever was uploaded first. Of two that are both
        fine the first upload stays; of two that are both changed the last one is read. The document id never decides:
        it holds the random case number."""
        banks = [d for d in documents if d.doc_type is DocType.BANK_STATEMENT]
        if len(banks) < 2:
            return documents
        changed = {d.doc_id for d in banks if self._breaks_on_a_row(data[d.doc_id])}
        place = {d.doc_id: n for n, d in enumerate(uploaded)}
        return sorted(
            documents,
            key=lambda d: (1, -place[d.doc_id]) if d.doc_id in changed else (0, place[d.doc_id]),
        )

    def _breaks_on_a_row(self, content: bytes | None) -> bool:
        if content is None:
            return False
        outcome = self._runner(
            INGEST_TASK, content, limits=self._limits, result_model=BankIngestReport
        )
        parse = outcome.result.parse if outcome.result is not None else None
        if parse is None or parse.statement is None:
            return False
        return any(b.kind == "ROW" for b in parse.statement.breaks)

    def _original(self, document: Document) -> bytes | None:
        try:
            return self._originals.get_original(document.case_id, document.sha256)
        except KeyError:
            return None

    @staticmethod
    def _jobs(documents: list[Document], data: dict[str, bytes | None]) -> list[Job]:
        """Everything that will probably be asked for, the longest reads first."""
        first: list[Job] = []
        rest: list[Job] = []
        for document in documents:
            content = data[document.doc_id]
            if content is None:
                continue
            family = FAMILIES.get(document.doc_type)
            if document.doc_type is DocType.BANK_STATEMENT:
                first.append((INGEST_TASK, content, BankIngestReport))
            elif family is not None:
                rest.append((family.task, content, family.result_model))
            rest += [(CLASSIFY_TASK, content, ClassifyReport), (SCAN_TASK, content, ScanReport)]
        return first + rest

    # -- one document -------------------------------------------------------------------------
    def _ingest_document(
        self,
        document: Document,
        run_no: int,
        writer: IngestionWriter,
        accounts: dict[str, _Account],
        data: bytes | None,
    ) -> _Result:
        if data is None:
            return self._finish(writer, _failed(document, run_no, "FAILED", CRASH_CODE))
        outcome = self._runner(
            CLASSIFY_TASK, data, limits=self._limits, result_model=ClassifyReport
        )
        if outcome.result is None:
            return self._finish(writer, _failed(document, run_no, "FAILED", outcome.error_code))
        read: ClassifyReport = outcome.result
        if not read.check.ok:
            if read.check.encrypted:
                return self._finish(
                    writer, _failed(document, run_no, "NEEDS_PASSWORD", PASSWORD_CODE)
                )
            return self._finish(
                writer, _failed(document, run_no, "REJECTED", read.check.error_code)
            )
        assert read.pages is not None
        signals, scan_issues = self._scan(document, data)
        # Classify from the visible text of the first pages (hidden text left out). A document that is not
        # confidently the type the officer chose, or a type this service cannot read yet, fails closed: it is
        # never parsed as anything, and Intake names it as not read.
        found = classify_text(read.pages)
        decision = decide(found, document.doc_type)
        classification: Classification = (found.confidence_pct, "RULE")
        family = FAMILIES.get(decision.doc_type)
        if not decision.uncertain and family is not None:
            return self._ingest_family(
                document, run_no, writer, data, family, classification, signals, scan_issues
            )
        # A bank statement is the one type the officer's slot may carry past a low score: when the slot is
        # BANK_STATEMENT and the classifier's best guess is BANK_STATEMENT too, the bank parser runs at any score
        # (a real layout can score under 80, for example spike layout L2 at 70), and its own balance checks still
        # decide. UNKNOWN, a different best guess, or any other slot fails closed.
        if read.pictures and document.doc_type is DocType.BANK_STATEMENT:
            # a statement of pictures (a scan or a photo) is never read, and is named as pictures, not as a layout
            refused = _failed(document, run_no, "FAILED", PICTURE_CODE, classification)
            return self._finish(
                writer, _Result(refused.profile, (*refused.issues, *scan_issues), signals)
            )
        bank_by_slot = (
            document.doc_type is DocType.BANK_STATEMENT and found.best is DocType.BANK_STATEMENT
        )
        bank_accepted = not decision.uncertain and decision.doc_type is DocType.BANK_STATEMENT
        if not (bank_by_slot or bank_accepted):
            refused = _failed(document, run_no, "FAILED", UNSUPPORTED_CODE, classification)
            return self._finish(
                writer, _Result(refused.profile, (*refused.issues, *scan_issues), signals)
            )
        outcome = self._runner(
            INGEST_TASK, data, limits=self._limits, result_model=BankIngestReport
        )
        if outcome.result is None:
            return self._finish(writer, _failed(document, run_no, "FAILED", outcome.error_code))
        report: BankIngestReport = outcome.result
        if not report.check.ok:
            return self._finish(
                writer, _failed(document, run_no, "REJECTED", report.check.error_code)
            )

        def finish(result: _Result) -> _Result:
            issues = (*result.issues, *scan_issues)
            return self._finish(writer, _Result(result.profile, issues, signals))

        assert report.parse is not None
        if report.parse.statement is None:
            page, row = report.parse.failure_page, report.parse.failure_row
            where = (page, row) if page is not None and row is not None else None
            return finish(
                _failed(
                    document, run_no, "FAILED", report.parse.failure_code, classification, where
                )
            )
        context = self._contexts.context_for(document, report.parse.statement.account_masked)
        if context is None:
            return finish(_failed(document, run_no, "FAILED", FIELD_INVALID_CODE, classification))
        # Accounts that share case, bank, holder, type and last four digits are one account to the hash (decision 61).
        # The same hash with another holder key or account type is a conflict, and so is a second statement whose
        # period overlaps one already read for that hash: the first document (by id) stays, the second is refused and
        # nothing is written for it. Two periods that only follow each other (the next starts the day after) are fine.
        fingerprint = (context.account_holder_key, context.account_type)
        known = accounts.get(context.account_no_hash)
        if known is not None and known.fingerprint != fingerprint:
            return finish(
                _failed(document, run_no, "FAILED", ACCOUNT_CONFLICT_CODE, classification)
            )
        statement = report.parse.statement
        period = (
            (statement.period_start, statement.period_end)
            if statement.period_start is not None and statement.period_end is not None
            else None
        )
        if (
            known is not None
            and period is not None
            and any(_overlap(period, p) for p in known.periods)
        ):
            return finish(
                _failed(document, run_no, "FAILED", ACCOUNT_CONFLICT_CODE, classification)
            )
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
            self._holders,
        )
        if conversion.statement is None:
            return finish(
                _failed(
                    document,
                    run_no,
                    "FAILED",
                    conversion.error_code or FIELD_INVALID_CODE,
                    classification,
                )
            )
        issues = _issues_for(document, statement, conversion)
        status: ParseStatus = (
            "PARTIAL" if any(i.kind != "OPENING" for i in statement.issues) else "PARSED"
        )
        profile = _profile(
            document, run_no, status, pages=statement.page_count, classification=classification
        )
        claimed = accounts.setdefault(context.account_no_hash, _Account(fingerprint, []))
        if period is not None:  # only a document that was read claims a hash and a period
            claimed.periods.append(period)
        claimed.statements.append((document.doc_id, conversion.statement))
        writer.write_evidence(conversion.evidence)  # rows first ...
        writer.write_bank_statement(conversion.statement)
        return finish(
            _Result(profile, issues)
        )  # ... the profile, the scan signals, the checkpoint last

    def _ingest_family(
        self,
        document: Document,
        run_no: int,
        writer: IngestionWriter,
        data: bytes,
        family: Family,
        classification: Classification,
        signals: tuple[ScanSignal, ...],
        scan_issues: tuple[IngestionIssue, ...],
    ) -> _Result:
        """Parse one classified KYC, Udyam or bureau document in its own child and write what it gave."""

        def finish(result: _Result) -> _Result:
            return self._finish(
                writer, _Result(result.profile, (*result.issues, *scan_issues), signals)
            )

        outcome = self._runner(
            family.task, data, limits=self._limits, result_model=family.result_model
        )
        if outcome.result is None:
            return finish(_failed(document, run_no, "FAILED", outcome.error_code, classification))
        converted = family.convert(outcome.result, document, run_no)
        if converted.parsed is None:
            return finish(_failed(document, run_no, "FAILED", converted.error_code, classification))
        status: ParseStatus = "PARTIAL" if converted.partial else "PARSED"
        profile = _profile(
            document, run_no, status, pages=converted.pages, classification=classification
        )
        writer.write_evidence(converted.evidence)  # rows first ...
        writer.write_parsed(converted.parsed)  # type: ignore[arg-type]
        return finish(
            _Result(profile, ())
        )  # ... the profile, the scan signals, the checkpoint last

    def _scan(
        self, document: Document, data: bytes
    ) -> tuple[tuple[ScanSignal, ...], tuple[IngestionIssue, ...]]:
        """Run the hidden-text and tamper scanner on a file that passed the file check, in its own limited child.

        A scan that failed, or that says it could not look at something (`incomplete`, or signals dropped past
        the evidence row limit), is NEVER read as "nothing hidden": it comes back as a visible
        `EXTRACTION_FAILED` issue for Intake, with a catalogue code and no document text."""
        outcome = self._runner(SCAN_TASK, data, limits=self._limits, result_model=ScanReport)
        if outcome.result is None:
            return (), (_extraction_failed(document, outcome.error_code or CRASH_CODE, "SCAN"),)
        report: ScanReport = outcome.result
        converted = to_scan_signals(report, document.doc_id, document.sha256)
        if report.incomplete or converted.dropped:
            return converted.signals, (_extraction_failed(document, SCAN_INCOMPLETE_CODE, "SCAN"),)
        return converted.signals, ()

    @staticmethod
    def _finish(writer: IngestionWriter, result: _Result) -> _Result:
        writer.write_profile(result.profile)
        if result.signals:
            writer.write_scan_signals(result.signals)  # after the profile, before the checkpoint
        writer.mark_document_done(result.profile.doc_id, result.profile.parse_status)
        return result
