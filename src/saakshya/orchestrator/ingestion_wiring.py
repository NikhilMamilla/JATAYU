"""Compose the ingestion side of the system: the upload service on the real store, and (next commit) the
`IngestionPort` the worker hands to Intake.

Why this module lives here: `ingestion` may not import `store` (import-linter `ingestion-ports-only`) and
`store` sits below `ingestion`, so neither can adapt the other's types. `orchestrator` sits above both, so the
adapters that connect them are here. Nothing in this file decides policy: it only connects ports.

Connections: the API calls the upload service from worker threads and an SQLite connection must not cross
threads (`store/db.py`), so every adapter takes a `ThreadConnections`, which opens one connection per thread
on the same file (the same pattern as `api/lifecycle_services.py`).

Nothing here logs; no file name, password, chunk byte or hash appears in any message.

Owner: Hansika (approved by Nikhil, Tue 15 Dec 2026); `orchestrator/` is Nikhil's and reviews this as Tier 1.
"""

from __future__ import annotations

import hashlib
import sqlite3
import threading
from collections.abc import Callable, Mapping

from saakshya.contracts.audit import ActorKind, AuditAction
from saakshya.contracts.documents import Document
from saakshya.contracts.ids import CaseId
from saakshya.contracts.ports import Clock, IngestionPort, IngestionReport, OriginalFileStore
from saakshya.ingestion.child.parent import run_in_child
from saakshya.ingestion.service import IngestionService, StatementContext, StatementContextProvider
from saakshya.ingestion.slots import BankSlot, SlotStatementContexts
from saakshya.ingestion.upload.ports import ShortIdTaken, StoredSession
from saakshya.ingestion.upload.service import (
    DEFAULT_CHUNK_BYTES,
    DEFAULT_SESSION_TTL_H,
    Runner,
    UploadService,
)
from saakshya.ingestion.validate.limits import IngestLimits
from saakshya.store import audit_chain, db, lifecycle
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.ingestion_writer import StoreIngestionWriters
from saakshya.store.original_files import from_environment as originals_from_environment
from saakshya.store.repos import cases, document_slots, documents, upload_sessions


class ThreadConnections:
    """One SQLite connection per thread, on one file. Call it to get this thread's connection."""

    def __init__(self, path: str) -> None:
        self._path = path
        self._local = threading.local()
        db.connect_and_migrate(path).close()  # the schema is current before any thread connects

    def __call__(self) -> sqlite3.Connection:
        conn: sqlite3.Connection | None = getattr(self._local, "conn", None)
        if conn is None:
            conn = db.connect(self._path)
            self._local.conn = conn
        return conn


class StoreSessionStore:
    """`ingestion.upload.ports.SessionStore` over `upload_sessions` and `upload_chunks`."""

    def __init__(self, connections: ThreadConnections, clock: Clock) -> None:
        self._connections = connections
        self._clock = clock

    def get(self, session_id: str) -> StoredSession | None:
        row = upload_sessions.load(self._connections(), session_id)
        if row is None:
            return None
        return StoredSession(
            session=row.session,
            actor_user_id=row.actor_user_id,
            chunk_sha256=dict(row.chunk_sha256),
            doc_id=row.doc_id,
            wrong_passwords=row.wrong_passwords,
            bank_slot=_slot_from_mapping(row.bank_slot),
        )

    def save(self, stored: StoredSession) -> None:
        conn = self._connections()
        with db.transaction(conn):
            upload_sessions.save(
                conn,
                stored.session,
                actor_user_id=stored.actor_user_id,
                chunk_sha256=stored.chunk_sha256,
                doc_id=stored.doc_id,
                wrong_passwords=stored.wrong_passwords,
                at=self._clock.now(),
                bank_slot=_slot_to_mapping(stored.bank_slot),
            )

    def put_chunk(self, session_id: str, index: int, data: bytes) -> None:
        conn = self._connections()
        with db.transaction(conn):
            upload_sessions.put_chunk(
                conn, session_id, index, hashlib.sha256(data).hexdigest(), data
            )

    def get_chunk(self, session_id: str, index: int) -> bytes | None:
        return upload_sessions.get_chunk(self._connections(), session_id, index)

    def drop_chunks(self, session_id: str) -> None:
        conn = self._connections()
        with db.transaction(conn):
            upload_sessions.drop_chunks(conn, session_id)


def _slot_to_mapping(slot: BankSlot | None) -> dict[str, str] | None:
    if slot is None:
        return None
    return {
        "role": slot.role,
        "account_type": slot.account_type,
        "holder_key": slot.holder_key,
        "bank_ifsc": slot.bank_ifsc,
    }


def _slot_from_mapping(data: Mapping[str, str] | None) -> BankSlot | None:
    if data is None:
        return None
    return BankSlot.parse(
        role=data["role"],
        account_type=data["account_type"],
        holder=data["holder_key"],
        bank_ifsc=data["bank_ifsc"],
    )


class StoreSlotRecorder:
    """`SlotRecorder` over `document_slots`. First write wins (the repo's `ON CONFLICT DO NOTHING`)."""

    def __init__(self, connections: ThreadConnections, clock: Clock) -> None:
        self._connections = connections
        self._clock = clock

    def record(self, document: Document, slot: BankSlot) -> None:
        conn = self._connections()
        with db.transaction(conn):
            document_slots.insert_slot(
                conn,
                document_slots.SlotRow(
                    doc_id=document.doc_id,
                    case_id=document.case_id,
                    role=slot.role,
                    account_type=slot.account_type,
                    holder_key=slot.holder_key,
                    bank_ifsc=slot.bank_ifsc,
                ),
                at=self._clock.now(),
            )


def slot_lookup(conn: sqlite3.Connection) -> Callable[[str], BankSlot | None]:
    """The officer's slot for a document id, read from `document_slots`, or None if none was stated."""

    def lookup(doc_id: str) -> BankSlot | None:
        row = document_slots.get_slot(conn, doc_id)
        if row is None:
            return None
        return BankSlot.parse(
            role=row.role,
            account_type=row.account_type,
            holder=row.holder_key,
            bank_ifsc=row.bank_ifsc,
        )

    return lookup


class StoreDocumentDirectory:
    """`DocumentDirectory` over `documents` and `lifecycle.register_document` (which audits once)."""

    def __init__(self, connections: ThreadConnections, clock: Clock) -> None:
        self._connections = connections
        self._clock = clock

    def documents_of(self, case_id: CaseId) -> tuple[Document, ...]:
        return documents.list_documents(self._connections(), case_id)

    def register(self, document: Document, actor_user_id: str, request_id: str) -> Document:
        conn = self._connections()
        try:
            lifecycle.register_document(
                conn, self._clock, document, actor_user_id=actor_user_id, request_id=request_id
            )
        except lifecycle.ShortIdTakenError:
            raise ShortIdTaken from None  # the upload service answers E-UPL-010
        for known in documents.list_documents(conn, document.case_id):
            if known.sha256 == document.sha256:
                return (
                    known  # idempotent on (case_id, sha256): the stored one, whoever registered it
                )
        raise RuntimeError(
            "a registered document was not found"
        )  # pragma: no cover  (cannot happen)


class StoreAuditSink:
    """`AuditSink` over the hash-chained audit log. The signature has no place for a password."""

    def __init__(self, connections: ThreadConnections, clock: Clock) -> None:
        self._connections = connections
        self._clock = clock

    def record(
        self,
        action: AuditAction,
        *,
        case_id: CaseId,
        subject_ref: str,
        actor_user_id: str,
        request_id: str,
        error_code: str | None = None,
    ) -> None:
        conn = self._connections()
        with db.transaction(conn):
            audit_chain.append_event(
                conn,
                action=action,
                actor_kind=ActorKind.USER,
                actor_user_id=actor_user_id,
                case_id=case_id,
                subject_ref=subject_ref,
                error_code=error_code,
                request_id=request_id,
                at=self._clock.now(),
            )


def build_upload_service(
    connections: ThreadConnections,
    clock: Clock,
    originals: OriginalFileStore,
    *,
    limits: IngestLimits | None = None,
    chunk_bytes: int = DEFAULT_CHUNK_BYTES,
    session_ttl_h: int = DEFAULT_SESSION_TTL_H,
    runner: Runner = run_in_child,
) -> UploadService:
    return UploadService(
        sessions=StoreSessionStore(connections, clock),
        directory=StoreDocumentDirectory(connections, clock),
        originals=originals,
        audit=StoreAuditSink(connections, clock),
        clock=clock,
        limits=limits,
        runner=runner,
        chunk_bytes=chunk_bytes,
        session_ttl_h=session_ttl_h,
        slots=StoreSlotRecorder(connections, clock),
    )


def sweep_expired_uploads(
    connections: Callable[[], sqlite3.Connection], clock: Clock
) -> tuple[str, ...]:
    """Mark expired upload sessions EXPIRED and delete their chunks. Returns the swept session ids."""
    conn = connections()
    with db.transaction(conn):
        return upload_sessions.sweep_expired(conn, clock.now())


ENV_DB = "SAAKSHYA_DB_PATH"


def upload_service_from_env(env: Mapping[str, str], clock: Clock) -> UploadService | None:
    """The upload service on the database and originals directory named in the environment, or None if
    either is not set (the upload router then answers 503 `E-SYS-002`: fail closed, never guess a path)."""
    database = env.get(ENV_DB, "").strip()
    if not database:
        return None
    try:
        originals = originals_from_environment(env)
    except ValueError:
        return None
    return build_upload_service(ThreadConnections(database), clock, originals)


# -- the ingestion port the worker hands to Intake ----------------------------------------------------------------
SEEDED_CREATOR = "synthetic"
"""`cases.created_by` of a seeded fixture case (the marker `seed_case_from_bundle` writes). Seeded scenarios
A, B and C are test fixtures and DEV ONLY demo data: they have parsed rows but no original PDFs, so they skip
real ingestion (Nikhil, Tue 15 Dec, decision 5). A seeded and an uploaded statement for the same account must
never share a case."""


class NoStatementContexts:
    """Says nobody knows who holds an account, so every bank statement fails closed with `E-ING-010`.

    Not the live default any more: `ingest_port_from_env` reads the officer's slot from `document_slots`
    (`SlotStatementContexts`). Kept for tests and for a caller that wants everything to fail closed.
    `ingestion.statement_context.StatementContextTable` is for fixtures and tests only and must never be wired
    here (the account it keys on is read from the uploaded document)."""

    def context_for(
        self, document: Document, account_masked: str | None = None
    ) -> StatementContext | None:
        return None


class SeededCaseSkippingPort:
    """An `IngestionPort` that skips real ingestion for seeded fixture cases and delegates for every other."""

    def __init__(self, inner: IngestionPort, conn: sqlite3.Connection) -> None:
        self._inner = inner
        self._conn = conn

    def ingest_case(self, case_id: CaseId, run_no: int) -> IngestionReport:
        if cases.created_by(self._conn, case_id) == SEEDED_CREATOR:
            return IngestionReport(
                case_id=case_id, run_no=run_no, documents=(), signals=(), quality=()
            )
        return self._inner.ingest_case(case_id, run_no)


def build_ingestion_service(
    conn: sqlite3.Connection,
    clock: Clock,
    originals: OriginalFileStore,
    contexts: StatementContextProvider,
    *,
    limits: IngestLimits | None = None,
    runner: Runner = run_in_child,
) -> IngestionService:
    """The real `IngestionService` on the worker's own connection (the worker is single-threaded)."""
    return IngestionService(
        readers=lambda case: StoreCaseReader(
            conn, case_id=case, run_no=1
        ),  # `documents()` ignores the run
        originals=originals,
        writers=StoreIngestionWriters(conn, clock),
        contexts=contexts,
        limits=limits,
        runner=runner,
    )


def ingest_port_from_env(
    conn: sqlite3.Connection,
    clock: Clock,
    env: Mapping[str, str],
    contexts: StatementContextProvider | None = None,
) -> IngestionPort | None:
    """The port for `ctx.ingest`, or None if `SAAKSHYA_ORIGINALS_DIR` is not set or not absolute (Intake then
    says `INGESTION_NOT_WIRED`, as before: opt in, never guess a directory)."""
    try:
        originals = originals_from_environment(env)
    except ValueError:
        return None
    service = build_ingestion_service(
        conn,
        clock,
        originals,
        contexts if contexts is not None else SlotStatementContexts(slot_lookup(conn)),
    )
    return SeededCaseSkippingPort(service, conn)
