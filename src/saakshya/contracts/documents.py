"""Document: one uploaded file's identity and classification — never a path or raw filename.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from saakshya.contracts.enums import DocType
from saakshya.contracts.errors import ERROR_CATALOGUE
from saakshya.contracts.ids import CaseId, DocId

_SHA256_HEX = r"^[0-9a-f]{64}$"


class Document(BaseModel):
    """One uploaded document's identity. Producer: ingestion/upload. Consumer: evidence, parsed
    docs, agents. The original filename is never stored as a path or free string — only
    `original_name_hash_only`, a hash, may carry any trace of it; the content hash (`sha256`) is
    the document's identity (architecture.md 5.5 / master.md 7.2 #5). A case+sha256 uniqueness
    constraint is enforced by the store, not here (contracts carry no I/O)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    doc_id: DocId
    case_id: CaseId
    sha256: str = Field(pattern=_SHA256_HEX)
    doc_type: DocType
    page_count: int = Field(ge=1, strict=True)
    size_bytes: int = Field(ge=0)
    original_name_hash_only: str | None = Field(default=None, pattern=_SHA256_HEX)


class DocumentProfile(BaseModel):
    """Facts ingestion learns about one `(doc_id, run_no)` parse attempt: encryption, PDF
    metadata, revision count, and how the pages were read. Additive — no change to `Document`
    or its table (CCR-001 item 1). Producer: ingestion. Consumer: Intake, Fraud (tamper
    signals), UI."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    doc_id: DocId
    case_id: CaseId
    run_no: int = Field(ge=1)
    parse_status: Literal["PARSED", "PARTIAL", "FAILED", "NEEDS_PASSWORD", "REJECTED"]
    error_code: str | None = None
    encrypted: bool
    pdf_producer: str | None = Field(
        default=None, max_length=200, json_schema_extra={"x-untrusted": True}
    )
    pdf_creator: str | None = Field(
        default=None, max_length=200, json_schema_extra={"x-untrusted": True}
    )
    pdf_creation_date: datetime | None = None
    pdf_mod_date: datetime | None = None
    revision_count: int = Field(ge=1)
    pages_text: int = Field(ge=0)
    pages_ocr: int = Field(ge=0)
    classifier_confidence_pct: int = Field(ge=0, le=100, strict=True)
    classified_by: Literal["RULE", "LLM_SUGGESTION", "OFFICER"]
    display_name: str | None = Field(
        default=None, max_length=100, json_schema_extra={"x-untrusted": True}
    )

    @model_validator(mode="after")
    def _error_code_valid_and_required(self) -> Self:
        if self.error_code is not None and self.error_code not in ERROR_CATALOGUE:
            raise ValueError(f"error_code {self.error_code!r} is not in ERROR_CATALOGUE")
        if self.parse_status in ("FAILED", "REJECTED") and self.error_code is None:
            raise ValueError(f"error_code is required when parse_status is {self.parse_status!r}")
        return self
