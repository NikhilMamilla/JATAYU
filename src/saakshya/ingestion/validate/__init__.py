"""ingestion.validate: first-pass checks on uploaded files.

Owner: Hansika
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (plus pypdf for reading the PDF structure)
Status: DONE (tested, 100 % branch coverage): limits, hashing, filename, file_checks, password,
_quiet_libraries, structure. Error codes are read from `contracts.ERROR_CATALOGUE` (contracts 0.2.3).
STATUS: see docs/architecture/ingestion/STATUS.md.

The names below are loaded on first use (PEP 562), not at import. Importing `IngestLimits` or
`sha256_hex` must not import pypdf: the parent process of the child runner imports this package, and
the parent never imports a PDF library (R-ING-01; `tests/ingestion/child/test_parent_imports.py`).
"""

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from saakshya.ingestion.validate.file_checks import (
        FileCheckOutcome,
        FileCheckResult,
        check_pdf_bytes,
    )
    from saakshya.ingestion.validate.filename import sanitize_display_name
    from saakshya.ingestion.validate.hashing import doc_short, sha256_hex, verify_chunk
    from saakshya.ingestion.validate.limits import IngestLimits
    from saakshya.ingestion.validate.password import DecryptResult, decrypt_in_memory
    from saakshya.ingestion.validate.structure import StructureResult, check_structure

_LAZY: dict[str, str] = {
    "DecryptResult": "password",
    "FileCheckOutcome": "file_checks",
    "FileCheckResult": "file_checks",
    "IngestLimits": "limits",
    "StructureResult": "structure",
    "check_pdf_bytes": "file_checks",
    "check_structure": "structure",
    "decrypt_in_memory": "password",
    "doc_short": "hashing",
    "sanitize_display_name": "filename",
    "sha256_hex": "hashing",
    "verify_chunk": "hashing",
}

__all__ = [
    "DecryptResult",
    "FileCheckOutcome",
    "FileCheckResult",
    "IngestLimits",
    "StructureResult",
    "check_pdf_bytes",
    "check_structure",
    "decrypt_in_memory",
    "doc_short",
    "sanitize_display_name",
    "sha256_hex",
    "verify_chunk",
]


def __getattr__(name: str) -> Any:
    module = _LAZY.get(name)
    if module is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(importlib.import_module(f"{__name__}.{module}"), name)
    globals()[name] = value  # cache: later lookups skip __getattr__
    return value
