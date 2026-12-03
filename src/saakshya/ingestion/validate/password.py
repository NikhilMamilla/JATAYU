"""In-memory decryption of a password-protected PDF.

The password is never logged, never stored, never put into an exception message, a `repr` or a
return value. The caller (not this function) counts attempts against
`IngestLimits.max_password_attempts`; attempts exhausted is `E-UPL-009` and each failed attempt
is audited as `DOCUMENT_UNLOCK_FAILED` (both in contracts 0.2.3). Attempt counting belongs to the
upload service (PLANNED, Week 2), so this module does not implement it.

The decrypted bytes are for parsing only. The stored original and its SHA-256 stay the encrypted
file as uploaded. Like `check_pdf_bytes`, this runs in the parse child process in production.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field

from pypdf import PasswordType, PdfReader, PdfWriter

from saakshya.contracts import ERROR_CATALOGUE
from saakshya.ingestion.validate import _quiet_libraries  # noqa: F401  (silences pypdf logs)

E_UPL_ENCRYPTED = ERROR_CATALOGUE["E-UPL-003"].code
"""The file is encrypted and no password, or a wrong password, was given."""
E_UPL_CORRUPT = ERROR_CATALOGUE["E-UPL-004"].code
"""The encrypted file is truncated or structurally unreadable."""


@dataclass(frozen=True, slots=True)
class DecryptResult:
    ok: bool
    decrypted_bytes: bytes | None = field(repr=False)
    """Unencrypted PDF bytes when `ok`; None otherwise. Excluded from `repr` (document content)."""
    error_code: str | None


def decrypt_in_memory(data: bytes, password: str) -> DecryptResult:
    """Decrypt `data` with `password` in memory. Never raises for any input.

    - wrong password, or a password pypdf cannot use -> `ok=False`, E-UPL-003
    - bytes pypdf cannot open or re-write -> `ok=False`, E-UPL-004
    - a file that is not encrypted -> `ok=True` with the bytes unchanged (nothing to decrypt)
    - right password (user or owner) -> `ok=True` with an unencrypted copy of the document
    """
    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        encrypted = reader.is_encrypted
    except Exception:  # hostile or broken input: never surface the parser's message
        return DecryptResult(ok=False, decrypted_bytes=None, error_code=E_UPL_CORRUPT)
    if not encrypted:
        return DecryptResult(ok=True, decrypted_bytes=data, error_code=None)

    try:
        outcome = reader.decrypt(password)
    except Exception:  # e.g. a password the cipher cannot encode; treat as a wrong password
        return DecryptResult(ok=False, decrypted_bytes=None, error_code=E_UPL_ENCRYPTED)
    if outcome == PasswordType.NOT_DECRYPTED:
        return DecryptResult(ok=False, decrypted_bytes=None, error_code=E_UPL_ENCRYPTED)

    try:
        writer = PdfWriter(clone_from=reader)
        buffer = io.BytesIO()
        writer.write(buffer)
    except Exception:  # decrypted but structurally unreadable
        return DecryptResult(ok=False, decrypted_bytes=None, error_code=E_UPL_CORRUPT)
    return DecryptResult(ok=True, decrypted_bytes=buffer.getvalue(), error_code=None)
