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
- the file is finished only when every chunk is there and the whole-file hash matches the declared one.

Owner: Hansika
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: IN PROGRESS (W3-HK-02): part 1, sessions. Chunks, finalise and passwords follow.
STATUS: see docs/architecture/ingestion/STATUS.md.
"""

from __future__ import annotations

import math
import re
import secrets
from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
from typing import Final

from saakshya.contracts.enums import DocType
from saakshya.contracts.ids import CaseId
from saakshya.contracts.ports import Clock, UploadSession
from saakshya.ingestion.upload.errors import UploadError
from saakshya.ingestion.upload.ports import (
    AuditSink,
    DocumentDirectory,
    SessionStore,
    StoredSession,
)
from saakshya.ingestion.validate.limits import IngestLimits

DEFAULT_CHUNK_BYTES: Final = 5_242_880
"""`config/app.yaml` ingestion.upload_chunk_bytes (5 MiB); a test keeps them equal."""
DEFAULT_SESSION_TTL_H: Final = 24
"""`config/app.yaml` ingestion.upload_session_ttl_h; a test keeps them equal."""

_SHA256: Final = re.compile(r"^[0-9a-f]{64}$")


def _new_session_id() -> str:
    return "UPL-" + secrets.token_hex(12)


class UploadService:
    """Holds no state of its own: everything persistent is behind a port."""

    def __init__(
        self,
        *,
        sessions: SessionStore,
        directory: DocumentDirectory,
        audit: AuditSink,
        clock: Clock,
        limits: IngestLimits | None = None,
        chunk_bytes: int = DEFAULT_CHUNK_BYTES,
        session_ttl_h: int = DEFAULT_SESSION_TTL_H,
        new_session_id: Callable[[], str] = _new_session_id,
    ) -> None:
        if chunk_bytes < 1 or session_ttl_h < 1:
            raise ValueError("chunk_bytes and session_ttl_h must be positive")
        self._sessions = sessions
        self._directory = directory
        self._audit = audit
        self._clock = clock
        self._limits = limits or IngestLimits()
        self._chunk_bytes = chunk_bytes
        self._ttl = timedelta(hours=session_ttl_h)
        self._new_session_id = new_session_id

    # -- part 1: sessions ---------------------------------------------------------------------------
    def create_session(
        self,
        *,
        case_id: CaseId,
        slot: DocType,
        expected_size_bytes: int,
        expected_sha256: str,
        actor_user_id: str,
    ) -> UploadSession:
        """Open an upload for one file. The size and hash are what the client says it will send."""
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
        self._sessions.save(StoredSession(session=session, actor_user_id=actor_user_id))
        return session

    def get_session(self, session_id: str) -> UploadSession:
        """The session as the client may see it (progress, expiry). `E-UPL-001` if unknown or expired."""
        return self._load(session_id).session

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
