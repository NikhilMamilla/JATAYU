"""Tasks that run inside the child. Never imported by the parent.

A task is `(data: bytes, params: Mapping[str, Any]) -> bytes`: it gets the document bytes and the
parameters the parent chose, and returns the JSON of a model the parent will re-validate. It may
import parsing libraries at the top of this module, because the worker imports this module only after
it has set the memory cap.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from saakshya.ingestion.child.results import FileCheckReport
from saakshya.ingestion.scan.document import scan_pdf
from saakshya.ingestion.validate.file_checks import check_pdf_bytes
from saakshya.ingestion.validate.limits import IngestLimits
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


def scan_document(data: bytes, params: Mapping[str, Any]) -> bytes:
    """`scan_pdf` on `data`, as a `ScanReport`. Not for unchecked bytes: run `validate_pdf` first.
    The scan thresholds are the accepted defaults of `ScanConfig`, constants in the scan module."""
    limits = IngestLimits(**params["limits"])
    return scan_pdf(data, max_pages=limits.max_pages).model_dump_json().encode()
