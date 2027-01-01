"""The store-backed `IngestionWriter` (contracts.ports, CCR-001 item 11), bound to one `(case_id, run_no)`.

Every method is one transaction (`db.transaction`), all-or-nothing, and an idempotent upsert: the first write
wins, so replaying a document, or a worker killed between a document's rows and its
checkpoint and then re-run, leaves every table exactly as an uninterrupted run would. Ingestion writes no
audit event (only registering a document does, and that is idempotent).

A writer refuses a row for another case or run (`ValueError`) before it writes anything; a database error,
including a foreign key (evidence for a document that is not registered), is raised, never swallowed.
Nothing is logged: no document text, name, amount or hash appears in any message.

Order a caller must follow, as `IngestionService` does: evidence, then the statement or parsed rows, then the
profile, then scan signals, and the checkpoint (`mark_document_done`) LAST.

Evidence with an id that is already saved must say the same (only the run number may differ): anything else raises
`ConflictingWriteError` and the call writes nothing.

Known limit (decision 2, Tue 15 Dec): a parser fix does not update an existing case's evidence. If the fix changes a
line that is already saved, a new run of that case fails, and a corrected parse of it needs a new case. A statement is stored once for each run (migration 0011).
For `parsed_docs` a changed re-parse adds a second row and the reader returns both (it never hides a row, because
a case can hold several returns of one type).

Owner: Hansika (adapter for a contract port, W3 Row 3b); `store/` is Nikhil's and reviews this as Tier 1.
Allowed imports: contracts and stdlib only.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable

from saakshya.contracts.documents import DocumentProfile
from saakshya.contracts.enums import ExtractionSource
from saakshya.contracts.evidence import Evidence
from saakshya.contracts.ids import CaseId, DocId, parse_ev_id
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
from saakshya.contracts.ports import Clock, IngestionWriter, ScanSignal
from saakshya.store import db
from saakshya.store.repos import bank_statements, ingestion_rows, parsed_docs
from saakshya.store.repos import evidence as evidence_repo

STATUSES = frozenset({"PARSED", "PARTIAL", "FAILED", "NEEDS_PASSWORD", "REJECTED"})

ParsedDoc = (
    GstReturn
    | ItrReturn
    | FinancialStatements
    | KycPack
    | UdyamRecord
    | BureauReport
    | LoanApplication
)


class StoreIngestionWriter:
    """Satisfies `contracts.ports.IngestionWriter`."""

    def __init__(
        self, conn: sqlite3.Connection, clock: Clock, *, case_id: CaseId, run_no: int
    ) -> None:
        if run_no < 1:
            raise ValueError("run_no must be at least 1")
        self._conn = conn
        self._clock = clock
        self._case_id = case_id
        self._run_no = run_no

    def _own_documents(self, doc_ids: Iterable[str]) -> None:
        """A document that exists must belong to this writer's case: evidence, a profile or a signal attached
        to another case's document would break traceability. Must run inside the write transaction, so a
        refusal rolls back everything the call wrote. A document that does not exist at all is left to the
        foreign key, which raises."""
        for doc_id in sorted(set(doc_ids)):
            owner = ingestion_rows.document_case(self._conn, doc_id)
            if owner is not None and owner != self._case_id:
                raise ValueError("document belongs to another case")

    # -- the port ----------------------------------------------------------------------------
    def write_profile(self, profile: DocumentProfile) -> None:
        if profile.case_id != self._case_id or profile.run_no != self._run_no:
            raise ValueError("profile is for another case or run")
        with db.transaction(self._conn):
            self._own_documents((profile.doc_id,))
            ingestion_rows.insert_profile(self._conn, profile, at=self._clock.now())

    def write_evidence(self, items: tuple[Evidence, ...]) -> None:
        if any(item.case_id != self._case_id for item in items):
            raise ValueError("evidence is for another case")  # checked first: all or nothing
        with db.transaction(self._conn):
            self._own_documents(item.doc_id for item in items)
            for item in items:
                evidence_repo.insert_evidence(self._conn, item)

    def write_bank_statement(self, stmt: BankStatement) -> None:
        with db.transaction(self._conn):
            bank_statements.insert_bank_statement(
                self._conn, self._case_id, self._run_no, stmt, at=self._clock.now()
            )

    def write_parsed(self, doc: ParsedDoc) -> None:
        case_of: str | None = getattr(doc, "case_id", None)
        if case_of is not None and case_of != self._case_id:
            raise ValueError("parsed document is for another case")
        with db.transaction(self._conn):
            parsed_docs.insert_hashed(
                self._conn, self._case_id, self._run_no, doc, at=self._clock.now()
            )

    def write_scan_signals(self, signals: tuple[ScanSignal, ...]) -> None:
        at = self._clock.now()
        with db.transaction(self._conn):
            self._own_documents(signal.doc_id for signal in signals)
            for signal in signals:
                parsed = parse_ev_id(signal.ev_id)
                evidence_repo.insert_evidence(
                    self._conn,
                    Evidence(
                        ev_id=signal.ev_id,
                        case_id=self._case_id,
                        doc_id=signal.doc_id,
                        page=parsed.page,
                        row=parsed.row,
                        kind="S",
                        extraction_source=ExtractionSource.RULE,
                        # fixed words only: the signal's `detail` is untrusted text and never an excerpt
                        text_excerpt=f"scan signal {signal.signal_kind.value} {signal.severity.value}",
                        created_run_no=self._run_no,
                    ),
                )
                ingestion_rows.insert_scan_signal(
                    self._conn, self._case_id, self._run_no, signal, at=at
                )

    def mark_document_done(self, doc_id: DocId, status: str) -> None:
        if status not in STATUSES:
            raise ValueError("not a document status")
        with db.transaction(self._conn):
            owner = ingestion_rows.document_case(self._conn, doc_id)
            if owner is None:
                raise ValueError("no such document")
            if owner != self._case_id:
                raise ValueError("document belongs to another case")
            ingestion_rows.insert_checkpoint(
                self._conn, self._case_id, doc_id, self._run_no, status, at=self._clock.now()
            )


class StoreIngestionWriters:
    """The `WriterFactory` `IngestionService` takes: `(case_id, run_no) -> IngestionWriter`."""

    def __init__(self, conn: sqlite3.Connection, clock: Clock) -> None:
        self._conn = conn
        self._clock = clock

    def __call__(self, case_id: CaseId, run_no: int) -> IngestionWriter:
        return StoreIngestionWriter(self._conn, self._clock, case_id=case_id, run_no=run_no)
