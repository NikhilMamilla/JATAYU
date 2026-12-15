"""What the loan-application parser may send back from the child, as strict models the parent re-validates.

Imports no PDF library, so the parent can import it. The child builds an `ApplicationParseReport`; the parent
validates its JSON against this model, then converts it with `ingestion.application_evidence.to_loan_application`.

Patterns are ASCII only (`[0-9]`, never a Unicode digit class). The amount is integer paise read by the shared
normaliser (`normalize.amounts.parse_amount`); a sign marker on a requested amount is refused. Nothing is
repaired.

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

ApplicationField = Literal[
    "applicant_name",
    "pan",
    "gstin",
    "requested_amount_paise",
    "tenure_months",
    "purpose",
    "date_of_commencement",
]
APPLICATION_FIELDS: tuple[ApplicationField, ...] = (
    "applicant_name",
    "pan",
    "gstin",
    "requested_amount_paise",
    "tenure_months",
    "purpose",
    "date_of_commencement",
)

PAN_PATTERN = r"^[A-Z]{5}[0-9]{4}[A-Z]$"
GSTIN_PATTERN = r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$"
TEXT_PATTERN = r"^[ -~]{1,200}$"
"""Printable ASCII, 1 to 200 characters: the name, the purpose and every ref's printed text."""
TENURE_PATTERN = r"^[1-9][0-9]{0,2}$"
"""Whole months, 1 to 999, ASCII digits, no sign, no leading zero."""
MAX_PAISE = 10**15


class _Report(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)


def _catalogued(value: str) -> str:
    if value not in ERROR_CATALOGUE:
        raise ValueError("code is not in ERROR_CATALOGUE")
    return value


class ApplicationFieldRef(_Report):
    field: ApplicationField
    page: Annotated[int, Field(ge=1, le=999)]
    ordinal: Annotated[int, Field(ge=1, le=999)]
    text: Annotated[str, Field(pattern=TEXT_PATTERN)]


class ApplicationIssueReport(_Report):
    """A value that was not used. Never carries document content."""

    code: str
    field: ApplicationField
    page: Annotated[int, Field(ge=1, le=999)]
    line: Annotated[int, Field(ge=1, le=999)]

    _code = field_validator("code")(_catalogued)


class ApplicationReport(_Report):
    page_count: Annotated[int, Field(ge=1, le=999)]
    applicant_name: Annotated[str, Field(pattern=TEXT_PATTERN)] | None
    pan: Annotated[str, Field(pattern=PAN_PATTERN)] | None
    gstin: Annotated[str, Field(pattern=GSTIN_PATTERN)] | None
    requested_amount_paise: Annotated[int, Field(strict=True, ge=0, le=MAX_PAISE)] | None
    tenure_months: Annotated[int, Field(strict=True, ge=1, le=999)] | None
    purpose: Annotated[str, Field(pattern=TEXT_PATTERN)] | None
    date_of_commencement: date | None
    refs: tuple[ApplicationFieldRef, ...]
    issues: tuple[ApplicationIssueReport, ...]
    ignored_lines: Annotated[int, Field(ge=0)]

    @model_validator(mode="after")
    def _one_ref_for_each_value(self) -> Self:
        named = [ref.field for ref in self.refs]
        if len(named) != len(set(named)):
            raise ValueError("a field has more than one ref")
        if {n for n in APPLICATION_FIELDS if getattr(self, n) is not None} != set(named):
            raise ValueError("every value has exactly one ref and every ref has a value")
        if any(ref.page > self.page_count for ref in self.refs):
            raise ValueError("a ref is on a page the document does not have")
        return self


class ApplicationParseReport(_Report):
    application: ApplicationReport | None
    failure_code: str | None
    failure_detail: Annotated[str, Field(max_length=120)] | None

    @field_validator("failure_code")
    @classmethod
    def _failure_code_is_catalogued(cls, value: str | None) -> str | None:
        return value if value is None else _catalogued(value)

    @model_validator(mode="after")
    def _exactly_one(self) -> Self:
        if (self.application is None) == (self.failure_code is None):
            raise ValueError("exactly one of application and failure_code is set")
        if (self.failure_code is None) != (self.failure_detail is None):
            raise ValueError("a failure has a code and a detail")
        return self
