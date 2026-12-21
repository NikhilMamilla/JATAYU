"""What the bureau-report parser may send back from the child, as strict models the parent re-validates.

Imports no PDF library, so the parent can import it. The child builds a `BureauParseReport`; the parent
validates its JSON against this model before using any field, then converts it with
`ingestion.bureau_evidence.to_bureau_report`.

R-HK-02 (answered Sun 6 Dec): `history_months`, `dpd30_12m_count` and `dpd90_24m_count` come only from a value
the report prints in its summary. Account rows are never counted and the history is never derived from an
account's open date; a value that is not printed is `None`. `report_kind` that is not printed is `UNKNOWN`.

Patterns are ASCII only (`[0-9]`, never `\\d`). Nothing is repaired.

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

BureauField = Literal[
    "report_kind",
    "name",
    "pan",
    "report_date",
    "bureau_score",
    "history_months",
    "account_count",
    "dpd30_12m_count",
    "dpd90_24m_count",
    "utilisation_bp",
    "enquiries_6m_count",
]
BUREAU_FIELDS: tuple[BureauField, ...] = (
    "report_kind",
    "name",
    "pan",
    "report_date",
    "bureau_score",
    "history_months",
    "account_count",
    "dpd30_12m_count",
    "dpd90_24m_count",
    "utilisation_bp",
    "enquiries_6m_count",
)
INT_FIELDS: tuple[BureauField, ...] = (
    "bureau_score",
    "history_months",
    "account_count",
    "dpd30_12m_count",
    "dpd90_24m_count",
    "enquiries_6m_count",
)
ReportKind = Literal["COMMERCIAL", "CONSUMER", "UNKNOWN"]

PAN_PATTERN = r"^[A-Z]{5}[0-9]{4}[A-Z]$"
NAME_PATTERN = r"^[ -~]{1,200}$"
COUNT_PATTERN = r"^(0|[1-9][0-9]{0,5})$"
"""A whole number as printed: ASCII digits, no sign, no grouping, no leading zero, at most 6 digits."""
PERCENT_PATTERN = r"^(0|[1-9][0-9]{0,2})\.[0-9]{2}$"
"""A percentage with exactly two decimals (`20.00`), read into basis points."""
TEXT_PATTERN = r"^[ -~]{1,200}$"
_COUNT_MAX = 999_999

Count = Annotated[int, Field(strict=True, ge=0, le=_COUNT_MAX)]


class _Report(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)


def _catalogued(value: str) -> str:
    if value not in ERROR_CATALOGUE:
        raise ValueError("code is not in ERROR_CATALOGUE")
    return value


class BureauFieldRef(_Report):
    """Where one used value was printed (page, 1-based ordinal among the field lines on that page) and the
    printed text, which is the field's own value."""

    field: BureauField
    page: Annotated[int, Field(ge=1, le=999)]
    ordinal: Annotated[int, Field(ge=1, le=999)]
    text: Annotated[str, Field(pattern=TEXT_PATTERN)]


class BureauIssueReport(_Report):
    """A value that was not used. Never carries document content."""

    code: str
    field: BureauField
    page: Annotated[int, Field(ge=1, le=999)]
    line: Annotated[int, Field(ge=1, le=999)]

    _code = field_validator("code")(_catalogued)


class BureauSummaryReport(_Report):
    """One parsed bureau report's summary as the child saw it."""

    page_count: Annotated[int, Field(ge=1, le=999)]
    report_kind: ReportKind
    name: Annotated[str, Field(pattern=NAME_PATTERN)] | None
    pan: Annotated[str, Field(pattern=PAN_PATTERN)] | None
    report_date: date | None
    bureau_score: Count | None
    history_months: Count | None
    account_count: Count | None
    dpd30_12m_count: Count | None
    dpd90_24m_count: Count | None
    utilisation_bp: Annotated[int, Field(strict=True, ge=0, le=10000)] | None
    enquiries_6m_count: Count | None
    refs: tuple[BureauFieldRef, ...]
    issues: tuple[BureauIssueReport, ...]
    ignored_lines: Annotated[int, Field(ge=0)]

    @model_validator(mode="after")
    def _one_ref_for_each_value(self) -> Self:
        named = [ref.field for ref in self.refs]
        if len(named) != len(set(named)):
            raise ValueError("a field has more than one ref")
        filled = {name for name in BUREAU_FIELDS if getattr(self, name) not in (None, "UNKNOWN")}
        if filled != set(named):
            raise ValueError("every printed value has exactly one ref and every ref has a value")
        if any(ref.page > self.page_count for ref in self.refs):
            raise ValueError("a ref is on a page the document does not have")
        return self


class BureauParseReport(_Report):
    """The parser's answer: a summary, or a failure (a catalogue code and a fixed string)."""

    bureau: BureauSummaryReport | None
    failure_code: str | None
    failure_detail: Annotated[str, Field(max_length=120)] | None

    @field_validator("failure_code")
    @classmethod
    def _failure_code_is_catalogued(cls, value: str | None) -> str | None:
        return value if value is None else _catalogued(value)

    @model_validator(mode="after")
    def _exactly_one(self) -> Self:
        if (self.bureau is None) == (self.failure_code is None):
            raise ValueError("exactly one of bureau and failure_code is set")
        if (self.failure_code is None) != (self.failure_detail is None):
            raise ValueError("a failure has a code and a detail")
        return self
