"""What the Udyam parser may send back from the child, as strict models the parent re-validates (R-ING-01).

Imports no PDF library, so the parent can import it (T-RUN-20 style check in the tests). The child builds a
`UdyamParseReport`; the parent validates its JSON against this model before using any field, then converts it
with `ingestion.udyam_evidence.to_udyam_record`.

Every identifier is checked for its STRUCTURE only, with ASCII-only patterns (`[0-9]`, never `\\d`, which also
matches Devanagari or full-width digits). Nothing is repaired: no case folding, no look-alike mapping.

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

UdyamField = Literal[
    "registration_number", "name", "enterprise_class", "pan", "date_of_incorporation", "nic_code"
]
UDYAM_FIELDS: tuple[UdyamField, ...] = (
    "registration_number",
    "name",
    "enterprise_class",
    "pan",
    "date_of_incorporation",
    "nic_code",
)
EnterpriseClass = Literal["MICRO", "SMALL", "MEDIUM"]

REGISTRATION_PATTERN = r"^UDYAM-[A-Z]{2}-[0-9]{2}-[0-9]{7}$"
"""`UDYAM-XX-00-0000000` as printed on the certificate. `UDYAM-I-` (Udyam Assist) numbers are out of scope."""
PAN_PATTERN = r"^[A-Z]{5}[0-9]{4}[A-Z]$"
NIC_PATTERN = r"^[0-9]{2,5}$"
"""A NIC 2008 code at any level: 2-digit division to 5-digit sub-class."""
NAME_PATTERN = r"^[ -~]{1,200}$"
"""Printable ASCII, 1 to 200 characters. A name in another script is refused, not transliterated."""
TEXT_PATTERN = r"^[ -~]{1,200}$"


class _Report(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)


def _catalogued(value: str) -> str:
    if value not in ERROR_CATALOGUE:
        raise ValueError("code is not in ERROR_CATALOGUE")
    return value


class FieldRef(_Report):
    """Where one used field value was printed: its page and its 1-based ordinal among the field lines on
    that page (the row of its kind-F evidence id), and the printed text (at most 200 ASCII characters,
    which is the field's own value)."""

    field: UdyamField
    page: Annotated[int, Field(ge=1, le=999)]
    ordinal: Annotated[int, Field(ge=1, le=999)]
    text: Annotated[str, Field(pattern=TEXT_PATTERN)]


class UdyamIssueReport(_Report):
    """A field value that was not used. Never carries document content."""

    code: str
    field: UdyamField
    page: Annotated[int, Field(ge=1, le=999)]
    line: Annotated[int, Field(ge=1, le=999)]
    """The field line's ordinal on its page."""

    _code = field_validator("code")(_catalogued)


class UdyamReport(_Report):
    """One parsed Udyam certificate as the child saw it."""

    page_count: Annotated[int, Field(ge=1, le=999)]
    registration_number: Annotated[str, Field(pattern=REGISTRATION_PATTERN)] | None
    name: Annotated[str, Field(pattern=NAME_PATTERN)] | None
    enterprise_class: EnterpriseClass | None
    pan: Annotated[str, Field(pattern=PAN_PATTERN)] | None
    date_of_incorporation: date | None
    nic_code: Annotated[str, Field(pattern=NIC_PATTERN)] | None
    refs: tuple[FieldRef, ...]
    issues: tuple[UdyamIssueReport, ...]
    ignored_lines: Annotated[int, Field(ge=0)]

    @model_validator(mode="after")
    def _one_ref_for_each_value(self) -> Self:
        named = [ref.field for ref in self.refs]
        if len(named) != len(set(named)):
            raise ValueError("a field has more than one ref")
        filled = {name for name in UDYAM_FIELDS if getattr(self, name) is not None}
        if filled != set(named):
            raise ValueError("every value has exactly one ref and every ref has a value")
        if any(ref.page > self.page_count for ref in self.refs):
            raise ValueError("a ref is on a page the document does not have")
        return self


class UdyamParseReport(_Report):
    """The parser's answer: a report, or a failure (a catalogue code and a fixed string)."""

    udyam: UdyamReport | None
    failure_code: str | None
    failure_detail: Annotated[str, Field(max_length=120)] | None

    @field_validator("failure_code")
    @classmethod
    def _failure_code_is_catalogued(cls, value: str | None) -> str | None:
        return value if value is None else _catalogued(value)

    @model_validator(mode="after")
    def _exactly_one(self) -> Self:
        if (self.udyam is None) == (self.failure_code is None):
            raise ValueError("exactly one of udyam and failure_code is set")
        if (self.failure_code is None) != (self.failure_detail is None):
            raise ValueError("a failure has a code and a detail")
        return self
