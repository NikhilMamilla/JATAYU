"""The upload service: sessions, chunks, finalise, passwords. Pure logic over ports; no web framework.

The router (`api/routers/uploads.py`) calls these methods and maps `UploadError.code` to an HTTP response. Every
refusal is an `E-UPL-*` code (`errors.UploadError`); nothing else is raised for a bad request. What it never does:
use a file name (there is no parameter for one), keep a password (it is verified and forgotten), or parse a
document (stage 2 runs in a limited child through `validate_pdf`).

Rules, from the design note section 6b and the failure table (D1 to D13, D35 to D37):
- a session lives `session_ttl_h` hours (24); after that, or if unknown, every call is `E-UPL-001`;
- the declared size is checked before anything is stored: 0 is `E-UPL-007`, over `max_file_bytes` is `E-UPL-005`;
- a chunk's hash must match what the client declared (`E-UPL-006`, retryable); the same bytes again for an index
  is a no-op, different bytes is `E-UPL-008` and the first bytes are kept;
- the file is finished only when every chunk is there and the whole-file hash matches the declared one;
- passwords: accepted per request, held in memory, tried in the limited child and forgotten; never stored, logged,
  audited or put in an error. At most `max_password_attempts` (3) wrong ones per upload: each wrong one is `E-UPL-003`
  and one `DOCUMENT_UNLOCK_FAILED` audit event, the third is `E-UPL-009` and later attempts are refused without a
  check. An empty password, or a child that could not answer, is not an attempt;
- finalise rules: a missing chunk is `E-UPL-006` (the client sends it and finalises again); a whole-file hash that
  differs from the declared one ends the session (`E-UPL-006`); the file checks run in a limited child (`E-UPL-002`,
  `004`, `005`, `007` end the session and store nothing; an unreadable result of the child counts as `004`); an
  encrypted file is stored as uploaded and answers `E-UPL-003` until it is unlocked; a file with the same hash in
  the case is an idempotent success with the existing `doc_id`; a different file whose first 6 hex characters equal
  another document's is `E-UPL-010`, also when the other upload finishes at the same moment (the store checks it
  again inside its registration transaction);
- chunk errors: an index outside the session, or a chunk for a session that is no longer open, is not a valid upload
  (`E-UPL-008`, and `E-UPL-001` for a finished session); a chunk longer than its slot is `E-UPL-005`; a chunk that is
  too short, empty or whose hash differs from the declared one is `E-UPL-006`. Each chunk has an exact expected length,
  so the running total can never pass the declared size.

Owner: Hansika
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: IN PROGRESS (W3-HK-02): parts 1 to 4, sessions, chunks, finalise and passwords.
STATUS: see docs/architecture/ingestion/STATUS.md.
"""

from __future__ import annotations

import functools
import hashlib
import math
import re
import secrets
import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import timedelta
from typing import Any, Concatenate, Final, NoReturn
from weakref import WeakValueDictionary

from saakshya.contracts.audit import AuditAction
from saakshya.contracts.documents import Document
from saakshya.contracts.enums import DocType
from saakshya.contracts.ids import CaseId
from saakshya.contracts.ports import Clock, OriginalFileStore, UploadChunkAck, UploadSession
from saakshya.ingestion.child.parent import ChildOutcome, run_in_child
from saakshya.ingestion.child.results import FileCheckReport
from saakshya.ingestion.slots import BankSlot
from saakshya.ingestion.upload.errors import UploadError
from saakshya.ingestion.upload.ports import (
    AuditSink,
    DocumentDirectory,
    SessionStore,
    ShortIdTaken,
    SlotRecorder,
    StoredSession,
)
from saakshya.ingestion.upload.report import UnlockReport
from saakshya.ingestion.validate.limits import IngestLimits

DEFAULT_CHUNK_BYTES: Final = 5_242_880
"""`config/app.yaml` ingestion.upload_chunk_bytes (5 MiB); a test keeps them equal."""
DEFAULT_SESSION_TTL_H: Final = 24
"""`config/app.yaml` ingestion.upload_session_ttl_h; a test keeps them equal."""

_SHA256: Final = re.compile(r"^[0-9a-f]{64}$")


def _one_at_a_time[**P, R](
    method: Callable[Concatenate[UploadService, str, P], R],
) -> Callable[Concatenate[UploadService, str, P], R]:
    """Each of these methods reads a session, works on it and saves it whole. Two at once for the same session would
    lose a chunk, miss a wrong password, or refuse a paper that is already registered.
    shortcut: holds inside one API process (there is one), move it into the database before running a second."""

    def alone(self: UploadService, session_id: str, /, *args: P.args, **kwargs: P.kwargs) -> R:
        with self._locks_guard:
            lock = self._locks.setdefault(session_id, threading.Lock())
        with lock:
            return method(self, session_id, *args, **kwargs)

    functools.update_wrapper(alone, method)
    return alone


def _new_session_id() -> str:
    return "UPL-" + secrets.token_hex(12)


Runner = Callable[..., ChildOutcome[Any]]


@dataclass(frozen=True, slots=True)
class Finalised:
    """The outcome of a successful finalise. `duplicate` is True when the case already had these exact bytes."""

    document: Document
    duplicate: bool
    session: UploadSession


class UploadService:
    """Holds no state of its own: everything persistent is behind a port."""

    def __init__(
        self,
        *,
        sessions: SessionStore,
        directory: DocumentDirectory,
        originals: OriginalFileStore,
        audit: AuditSink,
        clock: Clock,
        limits: IngestLimits | None = None,
        runner: Runner = run_in_child,
        chunk_bytes: int = DEFAULT_CHUNK_BYTES,
        session_ttl_h: int = DEFAULT_SESSION_TTL_H,
        new_session_id: Callable[[], str] = _new_session_id,
        slots: SlotRecorder | None = None,
    ) -> None:
        if chunk_bytes < 1 or session_ttl_h < 1:
            raise ValueError("chunk_bytes and session_ttl_h must be positive")
        self._sessions = sessions
        self._directory = directory
        self._originals = originals
        self._runner = runner
        self._audit = audit
        self._clock = clock
        self._limits = limits or IngestLimits()
        self._chunk_bytes = chunk_bytes
        self._ttl = timedelta(hours=session_ttl_h)
        self._new_session_id = new_session_id
        self._slots = slots
        self._locks: WeakValueDictionary[str, threading.Lock] = WeakValueDictionary()
        self._locks_guard = threading.Lock()

    # -- part 1: sessions ---------------------------------------------------------------------------
    def create_session(
        self,
        *,
        case_id: CaseId,
        slot: DocType,
        expected_size_bytes: int,
        expected_sha256: str,
        actor_user_id: str,
        bank_slot: BankSlot | None = None,
    ) -> UploadSession:
        """Open an upload for one file. The size and hash are what the client says it will send. `bank_slot` is
        what the officer states about a bank statement; it is kept with the session and saved with the document
        once it is registered. `ValueError` if one is given for any other kind of document."""
        if bank_slot is not None and slot is not DocType.BANK_STATEMENT:
            raise ValueError("a bank slot belongs to a bank statement upload")
        if not _SHA256.fullmatch(expected_sha256):
            raise ValueError(
                "expected_sha256 must be 64 lowercase hex characters"
            )  # the router validates first
        if expected_size_bytes < 1:
            raise UploadError("E-UPL-007")  # an empty file
        if expected_size_bytes > self._limits.max_file_bytes:
            raise UploadError("E-UPL-005")  # refused before a byte of it is stored
        now = self._clock.now()
        session = UploadSession(
            session_id=self._new_session_id(),
            case_id=case_id,
            slot=slot,
            expected_size_bytes=expected_size_bytes,
            chunk_size_bytes=self._chunk_bytes,
            chunk_count=math.ceil(expected_size_bytes / self._chunk_bytes),
            expected_sha256=expected_sha256,
            created_at=now,
            expires_at=now + self._ttl,
            state="OPEN",
        )
        self._sessions.save(
            StoredSession(session=session, actor_user_id=actor_user_id, bank_slot=bank_slot)
        )
        return session

    def get_session(self, session_id: str) -> UploadSession:
        """The session as the client may see it (progress, expiry). `E-UPL-001` if unknown or expired."""
        return self._load(session_id).session

    # -- part 2: chunks -----------------------------------------------------------------------------
    @_one_at_a_time
    def accept_chunk(
        self, session_id: str, index: int, data: bytes, declared_sha256: str
    ) -> UploadChunkAck:
        """Store chunk `index` of the file. Raises `UploadError`; returns an accepted acknowledgement."""
        if not _SHA256.fullmatch(declared_sha256):
            raise ValueError(
                "declared_sha256 must be 64 lowercase hex characters"
            )  # the router validates first
        stored = self._load(session_id)
        session = stored.session
        if session.state != "OPEN":
            raise UploadError("E-UPL-001")  # a finished upload takes no more chunks
        if not 0 <= index < session.chunk_count:
            raise UploadError("E-UPL-008", {"index": index})
        expected = _chunk_length(session, index)
        if len(data) > expected:
            raise UploadError("E-UPL-005", {"index": index})
        actual = hashlib.sha256(data).hexdigest()
        if len(data) != expected or actual != declared_sha256:
            raise UploadError("E-UPL-006", {"index": index})
        known = stored.chunk_sha256.get(index)
        if known is not None:
            if known != actual:
                raise UploadError("E-UPL-008", {"index": index})  # the first bytes are kept
            return UploadChunkAck(
                session_id=session_id, index=index, chunk_sha256=actual, accepted=True
            )
        self._sessions.put_chunk(session_id, index, data)
        received = tuple(sorted({*session.chunks_received, index}))
        self._sessions.save(
            replace(
                stored,
                session=session.model_copy(update={"chunks_received": received}),
                chunk_sha256={**stored.chunk_sha256, index: actual},
            )
        )
        return UploadChunkAck(
            session_id=session_id, index=index, chunk_sha256=actual, accepted=True
        )

    # -- part 3: finalise ----------------------------------------------------------------------------
    @_one_at_a_time
    def finalise(self, session_id: str, *, actor_user_id: str, request_id: str) -> Finalised:
        """Assemble, verify, check, store and register the file. Idempotent for a finished session."""
        stored = self._load(session_id)
        session = stored.session
        replay = self._replay(stored)
        if replay is not None:
            return replay  # a repeated finalise returns the same document
        if session.state == "ASSEMBLED":
            raise UploadError("E-UPL-003")  # stored, waiting for its password
        if session.state != "OPEN":
            raise UploadError("E-UPL-001")
        missing = sorted(set(range(session.chunk_count)) - set(session.chunks_received))
        if missing:
            raise UploadError("E-UPL-006", {"missing": ",".join(str(i) for i in missing)})
        pieces: list[bytes] = []
        for index in range(session.chunk_count):
            piece = self._sessions.get_chunk(session_id, index)
            recorded = stored.chunk_sha256.get(index)
            # Every chunk is checked against the hash recorded when it arrived, before anything is joined: a chunk
            # that was replaced, corrupted or lost since then is refused here, whatever the whole-file hash says.
            if piece is None or recorded is None or hashlib.sha256(piece).hexdigest() != recorded:
                self._reject(stored, "E-UPL-006", request_id)
            pieces.append(piece)
        data = b"".join(pieces)
        if (
            len(data) != session.expected_size_bytes
            or hashlib.sha256(data).hexdigest() != session.expected_sha256
        ):
            self._reject(stored, "E-UPL-006", request_id)
        digest = session.expected_sha256

        report = self._check(data)
        if report is None:
            self._reject(
                stored, "E-UPL-004", request_id
            )  # the child could not read it: fail closed
        assert report is not None
        if report.encrypted:
            self._originals.put_original(
                session.case_id, data
            )  # stored as uploaded, parsed only once unlocked
            self._sessions.drop_chunks(session_id)
            self._sessions.save(
                replace(stored, session=session.model_copy(update={"state": "ASSEMBLED"}))
            )
            raise UploadError("E-UPL-003")
        if not report.ok and report.outcome != "PATHOLOGICAL_STRUCTURE":
            # a bomb is stored and registered: ingestion reports E-ING-005, which never reaches HTTP
            self._reject(stored, report.error_code or "E-UPL-004", request_id)
        return self._store_and_register(
            stored, data, digest, report.page_count or 1, request_id, actor_user_id
        )

    def _replay(self, stored: StoredSession) -> Finalised | None:
        """The outcome of an upload that already finished, if its document is still there."""
        session = stored.session
        if session.state != "VERIFIED" or stored.doc_id is None:
            return None
        existing = next(
            (d for d in self._directory.documents_of(session.case_id) if d.doc_id == stored.doc_id),
            None,
        )
        return None if existing is None else Finalised(existing, False, session)

    # -- part 4: passwords ---------------------------------------------------------------------------
    @_one_at_a_time
    def submit_password(
        self, session_id: str, password: str, *, actor_user_id: str, request_id: str
    ) -> Finalised:
        """Try `password` on the encrypted original this upload stored. The password is not kept anywhere."""
        stored = self._load(session_id)
        replay = self._replay(stored)
        if replay is not None:
            return replay
        session = stored.session
        if session.state != "ASSEMBLED":
            raise UploadError("E-UPL-001")  # nothing is waiting for a password
        limit = self._limits.max_password_attempts
        if stored.wrong_passwords >= limit:
            raise UploadError(
                "E-UPL-009"
            )  # refused without a check, and not audited: it is not an attempt
        if not password:
            raise UploadError("E-UPL-003")  # nothing to try: not an attempt
        try:
            data = self._originals.get_original(session.case_id, session.expected_sha256)
        except KeyError:
            raise UploadError("E-UPL-001") from None
        outcome = self._runner(
            "saakshya.ingestion.child.tasks:unlock_pdf",
            data,
            limits=self._limits,
            result_model=UnlockReport,
            params={"password": password},
        )
        report: UnlockReport | None = outcome.result
        if report is None:
            raise UploadError(
                "E-UPL-004"
            )  # the child could not answer: fail closed, not an attempt
        if report.ok:
            return self._store_and_register(
                stored,
                data,
                session.expected_sha256,
                report.page_count or 1,
                request_id,
                actor_user_id,
            )
        if report.error_code != "E-UPL-003":
            self._reject(
                stored, report.error_code or "E-UPL-004", request_id
            )  # unlocked, but not usable
        wrong = stored.wrong_passwords + 1
        code = "E-UPL-009" if wrong >= limit else "E-UPL-003"
        self._sessions.save(replace(stored, wrong_passwords=wrong))
        self._audit.record(
            AuditAction.DOCUMENT_UNLOCK_FAILED,
            case_id=session.case_id,
            subject_ref=session.session_id,
            actor_user_id=stored.actor_user_id,
            request_id=request_id,
            error_code=code,
        )
        raise UploadError(code)

    def _check(self, data: bytes) -> FileCheckReport | None:
        outcome = self._runner(
            "saakshya.ingestion.child.tasks:validate_pdf",
            data,
            limits=self._limits,
            result_model=FileCheckReport,
        )
        result: FileCheckReport | None = outcome.result
        return result

    def _store_and_register(
        self,
        stored: StoredSession,
        data: bytes,
        digest: str,
        page_count: int,
        request_id: str,
        actor_user_id: str,
    ) -> Finalised:
        session = stored.session
        case_docs = self._directory.documents_of(session.case_id)
        same = next((d for d in case_docs if d.sha256 == digest), None)
        if same is None and any(d.sha256[:6].upper() == digest[:6].upper() for d in case_docs):
            self._reject(
                stored, "E-UPL-010", request_id
            )  # evidence ids could not tell the two files apart
        self._originals.put_original(session.case_id, data)
        try:
            document = same or self._directory.register(
                Document(
                    doc_id=_doc_id(session.case_id, digest),
                    case_id=session.case_id,
                    sha256=digest,
                    doc_type=session.slot,
                    page_count=page_count,
                    size_bytes=len(data),
                ),
                actor_user_id,
                request_id,
            )
        except ShortIdTaken:
            self._reject(
                stored, "E-UPL-010", request_id
            )  # another upload of the case registered its twin after the check above
        if stored.bank_slot is not None and self._slots is not None:
            self._slots.record(
                document, stored.bank_slot
            )  # first slot recorded for a document wins
        done = session.model_copy(update={"state": "VERIFIED"})
        self._sessions.save(replace(stored, session=done, doc_id=document.doc_id))
        self._sessions.drop_chunks(session.session_id)
        return Finalised(document, same is not None, done)

    def _reject(self, stored: StoredSession, code: str, request_id: str) -> NoReturn:
        """End the upload for good: nothing is stored, the chunks go, the audit log says why, then raise."""
        session = stored.session
        self._sessions.save(
            replace(stored, session=session.model_copy(update={"state": "REJECTED"}))
        )
        self._sessions.drop_chunks(session.session_id)
        self._audit.record(
            AuditAction.DOCUMENT_REJECTED,
            case_id=session.case_id,
            subject_ref=session.session_id,
            actor_user_id=stored.actor_user_id,
            request_id=request_id,
            error_code=code,
        )
        raise UploadError(code)

    def _load(self, session_id: str) -> StoredSession:
        stored = self._sessions.get(session_id)
        if stored is None:
            raise UploadError("E-UPL-001")
        if (
            stored.session.state in ("OPEN", "ASSEMBLED")
            and self._clock.now() >= stored.session.expires_at
        ):
            expired = replace(
                stored, session=stored.session.model_copy(update={"state": "EXPIRED"})
            )
            self._sessions.save(expired)
            self._sessions.drop_chunks(session_id)
            raise UploadError("E-UPL-001")
        if stored.session.state == "EXPIRED":
            raise UploadError("E-UPL-001")
        return stored


def _doc_id(case_id: str, digest: str) -> str:
    """The document id covers the case (hardening 46): `documents.doc_id` is one global primary key, so an id built
    from the file hash alone made the same file in a second case collide with the first case's row."""
    return "DOC-" + hashlib.sha256(f"{case_id}:{digest}".encode()).hexdigest()[:12].upper()


def _chunk_length(session: UploadSession, index: int) -> int:
    """The exact number of bytes chunk `index` must have: every chunk is full except the last."""
    if index < session.chunk_count - 1:
        return session.chunk_size_bytes
    return session.expected_size_bytes - session.chunk_size_bytes * (session.chunk_count - 1)
