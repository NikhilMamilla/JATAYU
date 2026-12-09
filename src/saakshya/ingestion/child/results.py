"""What the child may send back, as strict models the parent re-validates (R-ING-01).

The child processes hostile input, so its answer is untrusted: the parent parses the JSON and
validates it against these models (or a contract model) before using any field. No `FileCheckOutcome`
import here: that module imports pypdf, and the parent must not.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from saakshya.contracts import ERROR_CATALOGUE

Outcome = Literal[
    "OK",
    "EMPTY",
    "TOO_LARGE",
    "NOT_PDF",
    "TRUNCATED_OR_CORRUPT",
    "ENCRYPTED",
    "TOO_MANY_PAGES",
    "PATHOLOGICAL_STRUCTURE",
]
"""The `FileCheckOutcome` values plus the structure check's failure (a test keeps them in step)."""

Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class FileCheckReport(BaseModel):
    """Result of the `validate_pdf` task. `detail` is one of the fixed generic strings."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    ok: bool
    outcome: Outcome
    error_code: str | None
    sha256: Sha256
    size_bytes: Annotated[int, Field(ge=0)]
    page_count: Annotated[int, Field(ge=1)] | None
    encrypted: bool
    detail: Annotated[str, Field(max_length=120)]

    @field_validator("error_code")
    @classmethod
    def _code_is_in_the_catalogue(cls, value: str | None) -> str | None:
        if value is not None and value not in ERROR_CATALOGUE:
            raise ValueError("error_code is not in ERROR_CATALOGUE")
        return value


_MAX_PAISE = 10**15
Paise = Annotated[int, Field(strict=True, ge=-_MAX_PAISE, le=_MAX_PAISE)]


class _Report(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)


def _catalogued(value: str) -> str:
    if value not in ERROR_CATALOGUE:
        raise ValueError("code is not in ERROR_CATALOGUE")
    return value


class IssueReport(_Report):
    """A value or line the parser did not use. Never carries document content."""

    code: str
    kind: Literal["AMOUNT", "DATE", "BALANCE", "NARRATION", "REFERENCE", "LAYOUT", "CURRENCY"]
    page: Annotated[int, Field(ge=1, le=999)]
    line: Annotated[int, Field(ge=1)]

    _code = field_validator("code")(_catalogued)


class RowReport(_Report):
    page: Annotated[int, Field(ge=1, le=999)]
    ordinal: Annotated[int, Field(ge=1, le=999)]
    txn_date: date
    value_date: date | None
    direction: Literal["CR", "DR"]
    amount_paise: Annotated[int, Field(strict=True, gt=0, le=_MAX_PAISE)]
    balance_paise: Paise
    narration: Annotated[str, Field(max_length=512)]
    ref: Annotated[str, Field(max_length=64)] | None


class BreakReport(_Report):
    kind: Literal["ROW", "OPENING", "CLOSING", "TOTAL_DEBITS", "TOTAL_CREDITS"]
    index: Annotated[int, Field(ge=0)] | None
    stated_paise: Paise
    computed_paise: Paise

    @model_validator(mode="after")
    def _only_row_breaks_have_an_index(self) -> Self:
        if (self.kind == "ROW") != (self.index is not None):
            raise ValueError("a ROW break has an index; every other kind has none")
        return self


class StatementReport(_Report):
    """One parsed bank statement as the child saw it. The parent validates it, then converts it."""

    profile_id: Annotated[str, Field(pattern=r"^[A-Z0-9][A-Z0-9-]{1,63}$")]
    page_count: Annotated[int, Field(ge=1, le=999)]
    account_masked: Annotated[str, Field(pattern=r"^X{4,}\d{4}$")] | None
    period_start: date | None
    period_end: date | None
    opening_paise: Paise | None
    stated_opening_paise: Paise | None
    stated_debits_paise: Paise | None
    stated_credits_paise: Paise | None
    stated_closing_paise: Paise | None
    rows: tuple[RowReport, ...]
    issues: tuple[IssueReport, ...]
    breaks: tuple[BreakReport, ...]
    info_rows: Annotated[int, Field(ge=0)]
    ignored_lines: Annotated[int, Field(ge=0)]


class BankParseReport(_Report):
    """The `parse_bank` task's answer: a statement, or a failure (a catalogue code and a fixed string)."""

    statement: StatementReport | None
    failure_code: str | None
    failure_detail: Annotated[str, Field(max_length=120)] | None

    @field_validator("failure_code")
    @classmethod
    def _failure_code_is_catalogued(cls, value: str | None) -> str | None:
        return value if value is None else _catalogued(value)

    @model_validator(mode="after")
    def _exactly_one(self) -> Self:
        if (self.statement is None) == (self.failure_code is None):
            raise ValueError("exactly one of statement and failure_code is set")
        return self


class BankIngestReport(_Report):
    """One document's whole child run: the file and structure check, then the parse if the file passed."""

    check: FileCheckReport
    parse: BankParseReport | None

    @model_validator(mode="after")
    def _parse_only_after_a_passing_check(self) -> Self:
        if (self.parse is not None) != self.check.ok:
            raise ValueError("the parse is present exactly when the file check passed")
        return self
