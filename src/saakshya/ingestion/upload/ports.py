"""What the upload service needs from its surroundings, as small protocols. Nothing here touches a database,
a file system or the clock itself: the real storage is the store's (Nikhil), and the tests use in-memory fakes.

Session bytes are kept apart from the session record on purpose: the record is small, queryable state; the chunk
bytes are blobs, written once. Neither carries a file name, a path or a password (the contract
`UploadSession` has no field for any of them).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Protocol

from saakshya.contracts.audit import AuditAction
from saakshya.contracts.documents import Document
from saakshya.contracts.ids import CaseId
from saakshya.contracts.ports import UploadSession
from saakshya.ingestion.slots import BankSlot


@dataclass(frozen=True, slots=True)
class StoredSession:
    """The persisted state of one upload."""

    session: UploadSession
    actor_user_id: str
    """The officer who started it. An upload is finished by the same user (the router enforces it)."""
    chunk_sha256: Mapping[int, str] = field(default_factory=dict)
    """Index -> lowercase SHA-256 of the chunk stored for that index."""
    doc_id: str | None = None
    """Set once the `Document` is registered."""
    wrong_passwords: int = 0
    """Wrong password attempts so far for this upload's document."""
    bank_slot: BankSlot | None = None
    """What the officer stated about a bank statement (role, account type, holder, bank IFSC), if they did."""


class SessionStore(Protocol):
    def get(self, session_id: str) -> StoredSession | None: ...

    def save(self, stored: StoredSession) -> None:
        """Insert or replace by `session.session_id`."""
        ...

    def put_chunk(self, session_id: str, index: int, data: bytes) -> None: ...

    def get_chunk(self, session_id: str, index: int) -> bytes | None: ...

    def drop_chunks(self, session_id: str) -> None:
        """Forget the chunk bytes (after the file is assembled and stored, or the session is dead)."""
        ...


class SlotRecorder(Protocol):
    def record(self, document: Document, slot: BankSlot) -> None:
        """Keep the officer's slot for this document. The first one recorded for a document wins; a second
        write changes nothing (the store's `document_slots`)."""
        ...


class ShortIdTaken(Exception):
    """Raised by `DocumentDirectory.register`: a different file of the case already has the same first 6 hex
    characters of its SHA-256, so nothing was registered. The upload service answers it with `E-UPL-010`."""


class DocumentDirectory(Protocol):
    def documents_of(self, case_id: CaseId) -> tuple[Document, ...]: ...

    def register(self, document: Document, actor_user_id: str, request_id: str) -> Document:
        """Persist the document, idempotent on `(case_id, sha256)` (the store's `register_document`). Raises
        `ShortIdTaken` if another file of the case was registered with the same first 6 hex characters in the
        meantime (two uploads finishing at the same moment)."""
        ...


class AuditSink(Protocol):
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
        """One audit event. `subject_ref` is a session or document id, never a file name. The caller never
        passes a password: the signature has no place for one."""
        ...
