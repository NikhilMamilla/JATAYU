"""First-pass checks on uploaded bytes: is this a readable, unencrypted PDF within the limits?

`check_pdf_bytes` is a pure function: no filesystem, no network, no clock, no logging of content,
and it never raises for any input. Every failure becomes a `FileCheckResult`.

In production it runs inside a child process with a wall-clock timeout and a memory cap (R-ING-01,
Week 2), because opening the PDF parses hostile input. The function itself stays pure so it can be
tested directly.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from enum import StrEnum

from pypdf import PdfReader

from saakshya.contracts import ERROR_CATALOGUE
from saakshya.ingestion.validate import _quiet_libraries  # noqa: F401  (silences pypdf logs)
from saakshya.ingestion.validate.hashing import sha256_hex
from saakshya.ingestion.validate.limits import IngestLimits

PDF_MAGIC = b"%PDF-"
EOF_MARKER = b"%%EOF"
EOF_SEARCH_WINDOW_BYTES = 1024


class FileCheckOutcome(StrEnum):
    OK = "OK"
    EMPTY = "EMPTY"
    TOO_LARGE = "TOO_LARGE"
    NOT_PDF = "NOT_PDF"
    TRUNCATED_OR_CORRUPT = "TRUNCATED_OR_CORRUPT"
    ENCRYPTED = "ENCRYPTED"
    TOO_MANY_PAGES = "TOO_MANY_PAGES"


# Codes are read from the contracts catalogue (0.2.3), so a code missing from `ERROR_CATALOGUE`
# fails at import time instead of reaching a caller. Meanings: design note section 6b.
ERROR_CODE_BY_OUTCOME: dict[FileCheckOutcome, str | None] = {
    FileCheckOutcome.OK: None,
    FileCheckOutcome.EMPTY: ERROR_CATALOGUE["E-UPL-007"].code,
    FileCheckOutcome.TOO_LARGE: ERROR_CATALOGUE["E-UPL-005"].code,
    FileCheckOutcome.NOT_PDF: ERROR_CATALOGUE["E-UPL-002"].code,
    FileCheckOutcome.TRUNCATED_OR_CORRUPT: ERROR_CATALOGUE["E-UPL-004"].code,
    FileCheckOutcome.ENCRYPTED: ERROR_CATALOGUE["E-UPL-003"].code,
    FileCheckOutcome.TOO_MANY_PAGES: ERROR_CATALOGUE["E-UPL-005"].code,
}

# Fixed, generic reasons. `detail` is only ever one of these strings, so it can never carry file
# content, a file name or a parser message.
DETAIL_BY_OUTCOME: dict[FileCheckOutcome, str] = {
    FileCheckOutcome.OK: "ok",
    FileCheckOutcome.EMPTY: "file is empty",
    FileCheckOutcome.TOO_LARGE: "file is larger than the size limit",
    FileCheckOutcome.NOT_PDF: "file does not start with a PDF header",
    FileCheckOutcome.TRUNCATED_OR_CORRUPT: "file is truncated or its PDF structure is unreadable",
    FileCheckOutcome.ENCRYPTED: "file is encrypted; a password is needed",
    FileCheckOutcome.TOO_MANY_PAGES: "file has more pages than the page limit",
}


@dataclass(frozen=True, slots=True)
class FileCheckResult:
    ok: bool
    outcome: FileCheckOutcome
    error_code: str | None
    sha256: str
    """Lowercase hex SHA-256 of the bytes as given; always filled in, even on failure."""
    size_bytes: int
    page_count: int | None
    """Known only when the page tree was read: OK and TOO_MANY_PAGES. Otherwise None."""
    encrypted: bool
    detail: str
    """A short generic reason from `DETAIL_BY_OUTCOME`; never file content."""


def _result(
    outcome: FileCheckOutcome,
    sha256: str,
    size_bytes: int,
    *,
    page_count: int | None = None,
    encrypted: bool = False,
) -> FileCheckResult:
    return FileCheckResult(
        ok=outcome is FileCheckOutcome.OK,
        outcome=outcome,
        error_code=ERROR_CODE_BY_OUTCOME[outcome],
        sha256=sha256,
        size_bytes=size_bytes,
        page_count=page_count,
        encrypted=encrypted,
        detail=DETAIL_BY_OUTCOME[outcome],
    )


def check_pdf_bytes(data: bytes, limits: IngestLimits) -> FileCheckResult:
    """Check `data` in this exact order, cheapest first, stopping at the first failure:

    1. zero bytes -> EMPTY
    2. more than `limits.max_file_bytes` -> TOO_LARGE (before any parsing)
    3. first 5 bytes are not `%PDF-` -> NOT_PDF (strict at offset 0; names and extensions ignored)
    4. no `%%EOF` in the last 1024 bytes -> TRUNCATED_OR_CORRUPT
    5. pypdf (`strict=False`) cannot open it -> TRUNCATED_OR_CORRUPT; encrypted -> ENCRYPTED, and
       no page is read
    6. zero pages, or the page tree cannot be read -> TRUNCATED_OR_CORRUPT; more than
       `limits.max_pages` -> TOO_MANY_PAGES
    7. otherwise OK with the page count.
    """
    size = len(data)
    digest = sha256_hex(data)

    if size == 0:
        return _result(FileCheckOutcome.EMPTY, digest, size)
    if size > limits.max_file_bytes:
        return _result(FileCheckOutcome.TOO_LARGE, digest, size)
    if data[: len(PDF_MAGIC)] != PDF_MAGIC:
        return _result(FileCheckOutcome.NOT_PDF, digest, size)
    if EOF_MARKER not in data[-EOF_SEARCH_WINDOW_BYTES:]:
        return _result(FileCheckOutcome.TRUNCATED_OR_CORRUPT, digest, size)

    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        encrypted = reader.is_encrypted
    except Exception:  # any parser failure on hostile input is a corrupt file, never a crash
        return _result(FileCheckOutcome.TRUNCATED_OR_CORRUPT, digest, size)
    if encrypted:
        return _result(FileCheckOutcome.ENCRYPTED, digest, size, encrypted=True)

    try:
        page_count = len(reader.pages)
    except Exception:  # a broken page tree is a corrupt file
        return _result(FileCheckOutcome.TRUNCATED_OR_CORRUPT, digest, size)
    if page_count == 0:
        return _result(FileCheckOutcome.TRUNCATED_OR_CORRUPT, digest, size)
    if page_count > limits.max_pages:
        return _result(FileCheckOutcome.TOO_MANY_PAGES, digest, size, page_count=page_count)
    return _result(FileCheckOutcome.OK, digest, size, page_count=page_count)
