"""In-memory ports for the upload tests. Nothing here is a real store; it records what the service does."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from saakshya.contracts.audit import AuditAction
from saakshya.contracts.documents import Document
from saakshya.ingestion.upload.ports import StoredSession


class MutableClock:
    def __init__(self, start: datetime | None = None) -> None:
        self.current = start or datetime(2026, 12, 8, 9, 0, tzinfo=UTC)

    def now(self) -> datetime:
        return self.current

    def advance(self, **delta: int) -> None:
        self.current += timedelta(**delta)


class MemorySessions:
    def __init__(self) -> None:
        self.sessions: dict[str, StoredSession] = {}
        self.chunks: dict[tuple[str, int], bytes] = {}
        self.dropped: list[str] = []

    def get(self, session_id: str) -> StoredSession | None:
        return self.sessions.get(session_id)

    def save(self, stored: StoredSession) -> None:
        self.sessions[stored.session.session_id] = stored

    def put_chunk(self, session_id: str, index: int, data: bytes) -> None:
        self.chunks[(session_id, index)] = data

    def get_chunk(self, session_id: str, index: int) -> bytes | None:
        return self.chunks.get((session_id, index))

    def drop_chunks(self, session_id: str) -> None:
        self.dropped.append(session_id)
        for key in [k for k in self.chunks if k[0] == session_id]:
            del self.chunks[key]


class MemoryDirectory:
    def __init__(self, existing: tuple[Document, ...] = ()) -> None:
        self.documents: list[Document] = list(existing)
        self.registered: list[tuple[str, str]] = []

    def documents_of(self, case_id: str) -> tuple[Document, ...]:
        return tuple(d for d in self.documents if d.case_id == case_id)

    def register(self, document: Document, actor_user_id: str, request_id: str) -> Document:
        for known in self.documents:
            if known.case_id == document.case_id and known.sha256 == document.sha256:
                return known
        self.documents.append(document)
        self.registered.append((document.doc_id, request_id))
        return document


@dataclass
class AuditRecord:
    action: AuditAction
    case_id: str
    subject_ref: str
    actor_user_id: str
    request_id: str
    error_code: str | None


@dataclass
class RecordingAudit:
    records: list[AuditRecord] = field(default_factory=list)

    def record(
        self,
        action: AuditAction,
        *,
        case_id: str,
        subject_ref: str,
        actor_user_id: str,
        request_id: str,
        error_code: str | None = None,
    ) -> None:
        self.records.append(
            AuditRecord(action, case_id, subject_ref, actor_user_id, request_id, error_code)
        )


class MemoryOriginals:
    """An in-memory `OriginalFileStore`: content-addressed, idempotent, with a call log."""

    def __init__(self) -> None:
        self.files: dict[tuple[str, str], bytes] = {}
        self.puts = 0

    def put_original(self, case_id: str, data: bytes) -> str:
        import hashlib

        digest = hashlib.sha256(data).hexdigest()
        self.puts += 1
        self.files.setdefault((case_id, digest), data)
        return digest

    def get_original(self, case_id: str, sha256: str) -> bytes:
        return self.files[(case_id, sha256)]


def in_process_runner(task, data, *, limits, result_model, params=None, **_):  # type: ignore[no-untyped-def]
    """Runs a child task in this process (the same code, without the process), for fast tests."""
    from dataclasses import asdict

    from saakshya.ingestion.child import tasks
    from saakshya.ingestion.child.parent import ChildOutcome

    raw = getattr(tasks, task.split(":")[1])(data, {**(params or {}), "limits": asdict(limits)})
    return ChildOutcome(result=result_model.model_validate_json(raw), error_code=None, detail="ok")


def failing_runner(*_args, **_kwargs):  # type: ignore[no-untyped-def]
    from saakshya.ingestion.child.parent import ChildOutcome

    return ChildOutcome(result=None, error_code="E-ING-003", detail="the parser stopped abnormally")


def doc_id_of(case_id: str, digest: str) -> str:
    """The id the upload service gives a file in a case (hardening 46): the case is part of it, so the same
    bytes in two cases are two documents."""
    return "DOC-" + hashlib.sha256(f"{case_id}:{digest}".encode()).hexdigest()[:12].upper()


class RecordingSlots:
    """A `SlotRecorder` that keeps the first slot recorded for a document, as the store does."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, object]] = []
        self.slots: dict[str, object] = {}

    def record(self, document: Document, slot: object) -> None:
        self.calls.append((document.doc_id, slot))
        self.slots.setdefault(document.doc_id, slot)
