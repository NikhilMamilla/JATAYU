"""Evidence: one citable, provenance-tagged fact extracted from a document.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.
"""

from __future__ import annotations

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from saakshya.contracts.enums import ExtractionSource
from saakshya.contracts.ids import CaseId, DocId, EvidenceId

EvidenceKind = Literal["T", "R", "F", "P", "S"]
"""T transaction, R table row, F field, P page, S scan signal — mirrors ids.py's EvidenceId kinds."""


class Evidence(BaseModel):
    """One citable fact extracted from a document, with full provenance. Producer: ingestion
    (`EvidenceWriter`, architecture.md 5.5). Consumer: every agent and the audit trail, via
    `ev_ids`. `text_excerpt` must carry no more of the document than the cited line itself shows."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    ev_id: EvidenceId
    case_id: CaseId
    doc_id: DocId
    page: int = Field(ge=0, le=999)
    row: int = Field(ge=0, le=999)
    kind: EvidenceKind
    extraction_source: ExtractionSource
    confidence_pct: int | None = Field(default=None, ge=0, le=100, strict=True)
    text_excerpt: str = Field(max_length=200)
    created_run_no: int = Field(ge=1)

    @model_validator(mode="after")
    def _confidence_required_for_ocr(self) -> Self:
        if self.extraction_source == ExtractionSource.OCR and self.confidence_pct is None:
            raise ValueError("confidence_pct is required when extraction_source is 'ocr'")
        return self
