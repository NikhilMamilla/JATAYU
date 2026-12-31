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
    kind: Literal[
        "AMOUNT", "DATE", "BALANCE", "OPENING", "NARRATION", "REFERENCE", "LAYOUT", "CURRENCY"
    ]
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


class PageSequenceReport(_Report):
    """The printed page numbers do not match the pages. Numbers only, never document text."""

    issue: Literal["MISSING", "DUPLICATE_PAGE", "OUT_OF_ORDER"]
    printed_numbers: Annotated[
        str, Field(pattern=r"^(\.\.\. )?[0-9]{1,4}(, [0-9]{1,4}){0,11}( \.\.\.)?( of [0-9]{1,4})?$")
    ]
    pages: Annotated[
        tuple[Annotated[int, Field(ge=1, le=999)], ...], Field(min_length=1, max_length=2)
    ]


class StatementReport(_Report):
    """One parsed bank statement as the child saw it. The parent validates it, then converts it."""

    profile_id: Annotated[str, Field(pattern=r"^[A-Z0-9][A-Z0-9-]{1,63}$")]
    page_count: Annotated[int, Field(ge=1, le=999)]
    account_masked: Annotated[str, Field(pattern=r"^X{4,}[0-9]{4}$")] | None
    holder_name: Annotated[str, Field(pattern=r"^[\x20-\x7e]{2,99}$")] | None = None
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
    page_sequence: PageSequenceReport | None = None

    @model_validator(mode="after")
    def _pages_are_in_the_file(self) -> Self:
        if self.page_sequence and max(self.page_sequence.pages) > self.page_count:
            raise ValueError("a page named by the page numbers is past the last page")
        return self


class BankParseReport(_Report):
    """The `parse_bank` task's answer: a statement, or a failure (a catalogue code and a fixed string)."""

    statement: StatementReport | None
    failure_code: str | None
    failure_detail: Annotated[str, Field(max_length=120)] | None
    failure_page: Annotated[int, Field(ge=1)] | None = None
    """`E-ING-009` only: the page where the figures stop adding up. Numbers only, never document text."""
    failure_row: Annotated[int, Field(ge=1)] | None = None
    """`E-ING-009` only: the row on that page, counted among its transaction rows."""

    @field_validator("failure_code")
    @classmethod
    def _failure_code_is_catalogued(cls, value: str | None) -> str | None:
        return value if value is None else _catalogued(value)

    @model_validator(mode="after")
    def _exactly_one(self) -> Self:
        if (self.statement is None) == (self.failure_code is None):
            raise ValueError("exactly one of statement and failure_code is set")
        if self.failure_code is None and (self.failure_page, self.failure_row) != (None, None):
            raise ValueError("a page and row are given with a failure only")
        return self


class ClassifyReport(_Report):
    """One document's file and structure check, then the visible text of its first pages if the file passed.

    The text is for the classifier only: the parent never stores, logs or returns it. `pages` is empty when the
    reader could not open the pages (the classifier then finds no cue and the document fails closed)."""

    check: FileCheckReport
    pages: tuple[Annotated[str, Field(max_length=60_000)], ...] | None
    pictures: bool = False
    """The first pages show no text and one of them is a picture (a scan or a photo): never read, no OCR."""

    @model_validator(mode="after")
    def _pages_only_after_a_passing_check(self) -> Self:
        if (self.pages is not None) != self.check.ok:
            raise ValueError("the pages are present exactly when the file check passed")
        if self.pictures and (self.pages is None or any(text.strip() for text in self.pages)):
            raise ValueError("pictures are told only of a file whose first pages show no text")
        if self.pages is not None and len(self.pages) > 3:
            raise ValueError("at most the first three pages")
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


# ------------------------------------------------------------- GSTR-3B (Sathwik, W3-SW-01)

GstField = Literal[
    "legal_name",
    "period",
    "filing_frequency",
    "filing_status",
    "filed_on",
    "taxable_outward_paise",
    "zero_rated_paise",
    "nil_exempt_paise",
    "non_gst_paise",
    "igst_paise",
    "cgst_paise",
    "sgst_paise",
    "cess_paise",
]
"""`GstReturn` fields the G1 parser reads, each a valid `field_ev_ids` key."""

_TaxPaise = Annotated[int, Field(strict=True, ge=0, le=_MAX_PAISE)]
"""A return amount: never negative (a sign marker is refused by the parser)."""


class GstPositionReport(_Report):
    """Where a field was read: its page and 1-based ordinal among the fields read on that page."""

    field: GstField
    page: Annotated[int, Field(ge=1, le=999)]
    ordinal: Annotated[int, Field(ge=1, le=999)]


class GstBreakReport(_Report):
    """A printed total against the sum of its printed parts, both as printed."""

    kind: Literal["TAXABLE", "IGST", "CGST", "SGST", "CESS", "LIABILITY"]
    stated_paise: _TaxPaise
    computed_paise: _TaxPaise


class GstReturnReport(_Report):
    """One parsed GSTR-3B as the child saw it. The parent validates it, then converts it. The
    `stated_*` values are the printed Total row and tax liability, kept for the break findings."""

    profile_id: Annotated[str, Field(pattern=r"^[A-Z0-9][A-Z0-9-]{1,63}$")]
    page_count: Annotated[int, Field(ge=1, le=999)]
    gstin_masked: Annotated[str, Field(pattern=r"^X{11}[0-9]{4}$")] | None
    legal_name: Annotated[str, Field(pattern=r"^[\x20-\x7e]{2,120}$")] | None = None
    period_start: date | None
    period_end: date | None
    filing_frequency: Literal["MONTHLY", "QUARTERLY"] | None
    filing_status: Literal["FILED", "NOT_FILED", "UNKNOWN"]
    filed_on: date | None
    taxable_outward_paise: _TaxPaise | None
    zero_rated_paise: _TaxPaise | None
    nil_exempt_paise: _TaxPaise | None
    non_gst_paise: _TaxPaise | None
    igst_paise: _TaxPaise | None
    cgst_paise: _TaxPaise | None
    sgst_paise: _TaxPaise | None
    cess_paise: _TaxPaise | None
    stated_taxable_paise: _TaxPaise | None
    stated_igst_paise: _TaxPaise | None
    stated_cgst_paise: _TaxPaise | None
    stated_sgst_paise: _TaxPaise | None
    stated_cess_paise: _TaxPaise | None
    stated_liability_paise: _TaxPaise | None
    positions: tuple[GstPositionReport, ...]
    issues: tuple[IssueReport, ...]
    breaks: tuple[GstBreakReport, ...]
    ignored_lines: Annotated[int, Field(ge=0)]

    @model_validator(mode="after")
    def _one_position_per_field(self) -> Self:
        fields = [p.field for p in self.positions]
        if len(fields) != len(set(fields)):
            raise ValueError("a field has more than one position")
        if len({(p.page, p.ordinal) for p in self.positions}) != len(fields):
            raise ValueError("two fields share a position")
        if any(p.page > self.page_count for p in self.positions):
            raise ValueError("a position is on a page the document does not have")
        return self


class GstParseReport(_Report):
    """The GSTR-3B parse answer: a return, or a failure (a catalogue code and a fixed string)."""

    gst_return: GstReturnReport | None
    failure_code: str | None
    failure_detail: Annotated[str, Field(max_length=120)] | None

    @field_validator("failure_code")
    @classmethod
    def _failure_code_is_catalogued(cls, value: str | None) -> str | None:
        return value if value is None else _catalogued(value)

    @model_validator(mode="after")
    def _exactly_one(self) -> Self:
        if (self.gst_return is None) == (self.failure_code is None):
            raise ValueError("exactly one of gst_return and failure_code is set")
        return self


class GstIngestReport(_Report):
    """One GSTR-3B document's whole child run: the file and structure check, then the parse if the
    file passed."""

    check: FileCheckReport
    parse: GstParseReport | None

    @model_validator(mode="after")
    def _parse_only_after_a_passing_check(self) -> Self:
        if (self.parse is not None) != self.check.ok:
            raise ValueError("the parse is present exactly when the file check passed")
        return self


# ------------------------------------------------- financial statements (Sathwik, W3-SW-01)

FinancialsField = Literal[
    "entity_name",
    "period",
    "months_in_period",
    "audited",
    "revenue_from_operations_paise",
    "depreciation_paise",
    "finance_cost_paise",
    "profit_after_tax_paise",
    "current_maturities_ltd_paise",
    "total_borrowings_paise",
]
"""`FinancialStatements` fields the F1 parser reads, each a valid `field_ev_ids` key."""


class FieldPositionReport(_Report):
    """Where a field was read: its page and 1-based ordinal among the fields read on that page."""

    field: FinancialsField
    page: Annotated[int, Field(ge=1, le=999)]
    ordinal: Annotated[int, Field(ge=1, le=999)]


class FinancialsBreakReport(_Report):
    """The printed profit after tax against revenue less the printed expenses, both as printed."""

    kind: Literal["PROFIT"]
    stated_paise: Paise
    computed_paise: Paise


_Amount = Annotated[int, Field(strict=True, ge=0, le=_MAX_PAISE)]


class FinancialsReport(_Report):
    """One parsed financial-statements document as the child saw it. The parent validates it, then
    converts it. `operating_expenses_paise` is printed and checked but is not a contract field."""

    profile_id: Annotated[str, Field(pattern=r"^[A-Z0-9][A-Z0-9-]{1,63}$")]
    page_count: Annotated[int, Field(ge=1, le=999)]
    period_start: date | None
    period_end: date | None
    months_in_period: Annotated[int, Field(ge=1, le=12)] | None
    audited: bool | None
    entity_name: Annotated[str, Field(pattern=r"^[\x20-\x7e]{2,120}$")] | None = None
    revenue_from_operations_paise: _Amount | None
    operating_expenses_paise: _Amount | None
    depreciation_paise: _Amount | None
    finance_cost_paise: _Amount | None
    profit_after_tax_paise: Paise | None
    current_maturities_ltd_paise: _Amount | None
    total_borrowings_paise: _Amount | None
    positions: tuple[FieldPositionReport, ...]
    issues: tuple[IssueReport, ...]
    breaks: tuple[FinancialsBreakReport, ...]
    ignored_lines: Annotated[int, Field(ge=0)]

    @model_validator(mode="after")
    def _one_position_per_field(self) -> Self:
        fields = [p.field for p in self.positions]
        if len(fields) != len(set(fields)):
            raise ValueError("a field has more than one position")
        if len({(p.page, p.ordinal) for p in self.positions}) != len(fields):
            raise ValueError("two fields share a position")
        if any(p.page > self.page_count for p in self.positions):
            raise ValueError("a position is on a page the document does not have")
        return self


class FinancialsParseReport(_Report):
    """The financial-statements parse answer: statements, or a failure (a catalogue code and a fixed
    string)."""

    statements: FinancialsReport | None
    failure_code: str | None
    failure_detail: Annotated[str, Field(max_length=120)] | None

    @field_validator("failure_code")
    @classmethod
    def _failure_code_is_catalogued(cls, value: str | None) -> str | None:
        return value if value is None else _catalogued(value)

    @model_validator(mode="after")
    def _exactly_one(self) -> Self:
        if (self.statements is None) == (self.failure_code is None):
            raise ValueError("exactly one of statements and failure_code is set")
        return self


class FinancialsIngestReport(_Report):
    """One financial-statements document's whole child run: the file and structure check, then the
    parse if the file passed."""

    check: FileCheckReport
    parse: FinancialsParseReport | None

    @model_validator(mode="after")
    def _parse_only_after_a_passing_check(self) -> Self:
        if (self.parse is not None) != self.check.ok:
            raise ValueError("the parse is present exactly when the file check passed")
        return self


class PageImageReport(_Report):
    """One drawn page (`ingestion/page_image.py`). `png_base64` is None when the document has no such page."""

    pages: Annotated[int, Field(ge=1)]
    png_base64: Annotated[str, Field(max_length=20_000_000, pattern=r"^[A-Za-z0-9+/]+=*$")] | None
    marked: bool
