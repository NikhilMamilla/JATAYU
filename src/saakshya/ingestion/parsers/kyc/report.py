"""What the KYC parser may send back from the child, as strict models the parent re-validates.

Imports no PDF library, so the parent can import it. The child builds a `KycParseReport`; the parent validates
its JSON against this model, then converts it with `ingestion.kyc_evidence.to_kyc_pack`.

`subject` is NOT in this report: it comes from the officer's upload slot, never from document text (CCR-001
A4). Related persons are not read yet (PLANNED). Patterns are ASCII only (`[0-9]`, never a Unicode digit
class); the GSTIN is checked for structure only, its check character is not verified (the synthetic GSTINs
fail the real checksum on purpose). Nothing is repaired.

Owner: Rishith (W3-RS-07, on Hansika's parser guide, R-HK-03)
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: IN PROGRESS (W3-RS-07). The child task and the service branch are Hansika's wires (PARSER_GUIDE 6).
STATUS: see docs/architecture/ingestion/STATUS.md.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from saakshya.contracts import ERROR_CATALOGUE

KycField = Literal["name", "pan", "gstin", "date_of_birth_or_incorporation"]
KYC_FIELDS: tuple[KycField, ...] = ("name", "pan", "gstin", "date_of_birth_or_incorporation")

PAN_PATTERN = r"^[A-Z]{5}[0-9]{4}[A-Z]$"
GSTIN_PATTERN = r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$"
NAME_PATTERN = r"^[ -~]{1,200}$"
TEXT_PATTERN = r"^[ -~]{1,200}$"


class _Report(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)


def _catalogued(value: str) -> str:
    if value not in ERROR_CATALOGUE:
        raise ValueError("code is not in ERROR_CATALOGUE")
    return value


class KycFieldRef(_Report):
    field: KycField
    page: Annotated[int, Field(ge=1, le=999)]
    ordinal: Annotated[int, Field(ge=1, le=999)]
    text: Annotated[str, Field(pattern=TEXT_PATTERN)]


class KycIssueReport(_Report):
    """A value that was not used. Never carries document content."""

    code: str
    field: KycField
    page: Annotated[int, Field(ge=1, le=999)]
    line: Annotated[int, Field(ge=1, le=999)]

    _code = field_validator("code")(_catalogued)


class KycReport(_Report):
    page_count: Annotated[int, Field(ge=1, le=999)]
    name: Annotated[str, Field(pattern=NAME_PATTERN)] | None
    pan: Annotated[str, Field(pattern=PAN_PATTERN)] | None
    gstin: Annotated[str, Field(pattern=GSTIN_PATTERN)] | None
    date_of_birth_or_incorporation: date | None
    refs: tuple[KycFieldRef, ...]
    issues: tuple[KycIssueReport, ...]
    ignored_lines: Annotated[int, Field(ge=0)]

    @model_validator(mode="after")
    def _one_ref_for_each_value(self) -> Self:
        named = [ref.field for ref in self.refs]
        if len(named) != len(set(named)):
            raise ValueError("a field has more than one ref")
        if {n for n in KYC_FIELDS if getattr(self, n) is not None} != set(named):
            raise ValueError("every value has exactly one ref and every ref has a value")
        if any(ref.page > self.page_count for ref in self.refs):
            raise ValueError("a ref is on a page the document does not have")
        return self


class KycParseReport(_Report):
    kyc: KycReport | None
    failure_code: str | None
    failure_detail: Annotated[str, Field(max_length=120)] | None

    @field_validator("failure_code")
    @classmethod
    def _failure_code_is_catalogued(cls, value: str | None) -> str | None:
        return value if value is None else _catalogued(value)

    @model_validator(mode="after")
    def _exactly_one(self) -> Self:
        if (self.kyc is None) == (self.failure_code is None):
            raise ValueError("exactly one of kyc and failure_code is set")
        if (self.failure_code is None) != (self.failure_detail is None):
            raise ValueError("a failure has a code and a detail")
        return self
