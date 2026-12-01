"""Document: one uploaded file's identity and classification — never a path or raw filename.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from saakshya.contracts.enums import DocType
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
    page_count: int = Field(ge=1)
    size_bytes: int = Field(ge=0)
    original_name_hash_only: str | None = Field(default=None, pattern=_SHA256_HEX)
