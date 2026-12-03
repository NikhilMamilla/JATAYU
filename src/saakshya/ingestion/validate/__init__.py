"""ingestion.validate: first-pass checks on uploaded files.

Owner: Hansika
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (plus pypdf for reading the PDF structure)
Status: DONE (tested, 100 % branch coverage): limits, hashing, filename, file_checks, password,
_quiet_libraries. Error codes are TEMP constants in `_temp_codes.py` until `ERROR_CATALOGUE` has them
(PENDING contracts 0.2.3, F-12).
STATUS: see docs/architecture/ingestion/STATUS.md.
"""

from saakshya.ingestion.validate.file_checks import (
    FileCheckOutcome,
    FileCheckResult,
    check_pdf_bytes,
)
from saakshya.ingestion.validate.filename import sanitize_display_name
from saakshya.ingestion.validate.hashing import doc_short, sha256_hex, verify_chunk
from saakshya.ingestion.validate.limits import IngestLimits
from saakshya.ingestion.validate.password import DecryptResult, decrypt_in_memory

__all__ = [
    "DecryptResult",
    "FileCheckOutcome",
    "FileCheckResult",
    "IngestLimits",
    "check_pdf_bytes",
    "decrypt_in_memory",
    "doc_short",
    "sanitize_display_name",
    "sha256_hex",
    "verify_chunk",
]
