"""Tasks that run inside the child. Never imported by the parent.

A task is `(data: bytes, params: Mapping[str, Any]) -> bytes`: it gets the document bytes and the
parameters the parent chose, and returns the JSON of a model the parent will re-validate. It may
import parsing libraries at the top of this module, because the worker imports this module only after
it has set the memory cap.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Literal

from saakshya.ingestion.child.results import FileCheckReport
from saakshya.ingestion.upload.report import UnlockReport
from saakshya.ingestion.validate.file_checks import check_pdf_bytes
from saakshya.ingestion.validate.limits import IngestLimits
from saakshya.ingestion.validate.password import decrypt_in_memory
from saakshya.ingestion.validate.structure import check_structure


def validate_pdf(data: bytes, params: Mapping[str, Any]) -> bytes:
    """`check_pdf_bytes`, then `check_structure` if the file is a readable, unencrypted PDF."""
    limits = IngestLimits(**params["limits"])
    result = check_pdf_bytes(data, limits)
    if result.ok:
        structure = check_structure(data, limits)
        if not structure.ok:
            report = FileCheckReport(
                ok=False,
                outcome="PATHOLOGICAL_STRUCTURE",
                error_code=structure.error_code,
                sha256=result.sha256,
                size_bytes=result.size_bytes,
                page_count=result.page_count,
                encrypted=False,
                detail=structure.detail,
            )
            return report.model_dump_json().encode()
    report = FileCheckReport(
        ok=result.ok,
        outcome=result.outcome.value,  # a test keeps the literals in step with `FileCheckOutcome`
        error_code=result.error_code,
        sha256=result.sha256,
        size_bytes=result.size_bytes,
        page_count=result.page_count,
        encrypted=result.encrypted,
        detail=result.detail,
    )
    return report.model_dump_json().encode()


def unlock_pdf(data: bytes, params: Mapping[str, Any]) -> bytes:
    """Try `params["password"]` on an encrypted PDF, in this child only. The answer is a yes or a no and the page
    count of the decrypted file; the password and the decrypted bytes never leave this process."""
    limits = IngestLimits(**params["limits"])
    password = params.get("password")
    result = decrypt_in_memory(data, password if isinstance(password, str) else "")
    if not result.ok or result.decrypted_bytes is None:
        code: Literal["E-UPL-003", "E-UPL-004", "E-UPL-005"] = (
            "E-UPL-004" if result.error_code == "E-UPL-004" else "E-UPL-003"
        )
        return UnlockReport(ok=False, error_code=code, page_count=None).model_dump_json().encode()
    check = check_pdf_bytes(result.decrypted_bytes, limits)
    if not check.ok or check.page_count is None:
        code = "E-UPL-005" if check.error_code == "E-UPL-005" else "E-UPL-004"
        return UnlockReport(ok=False, error_code=code, page_count=None).model_dump_json().encode()
    return (
        UnlockReport(ok=True, error_code=None, page_count=check.page_count)
        .model_dump_json()
        .encode()
    )
