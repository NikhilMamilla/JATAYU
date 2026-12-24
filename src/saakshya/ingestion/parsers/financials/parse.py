"""Parse one rendered financial-statements PDF (the synthetic F1 layout) into printed values and breaks.

Owner: Sathwik (W3-SW-01). Layer: L2 (ingestion). Allowed imports: contracts and this package.
Status: WORKING on the synthetic F1 layout only (same-author renderer); no real accounts format is
claimed.

`parse_financial_statements` runs only in the child process. It never raises (except `MemoryError`,
which the child reports as E-ING-002) and never corrects a number (PARSER_GUIDE section 4).

How the page is read (header-anchored, no stored coordinates):
1. words are grouped into lines by their top edge;
2. the layout is accepted only if a line carries the mark `FINANCIAL STATEMENTS` and a table header
   names the two columns (particulars, amount); anchors come from each header, so the profit and loss
   block and the borrowings block are each read against their own header;
3. on a table line, the amount column takes the word whose right edge is at its label's right edge,
   plus the words directly to its left; the words left of the amount column are the line's label;
4. the header lines (financial period, months in the period, audit status), the section titles (which
   state the currency) and the page footer are read by their fixed labels.

Every line must be ASCII before anything on it is read (as in the GSTR-3B, KYC, Udyam and bureau
parsers): a full-width digit, a Cyrillic or Greek look-alike, a zero-width or direction mark anywhere on
a line refuses the whole line with E-ING-010 (kind: DATE, CURRENCY, AMOUNT or LAYOUT, by what the line
would have been), so its value is dropped and the profit check breaks if it was a profit-and-loss line;
a refused section title also fails the statements as not in rupees (E-ING-007), and a refused title or
table header leaves the layout unrecognised (E-ING-004). Never normalised. Patterns use `[0-9]`, never
the regex digit class, which also matches other scripts' digits.

Refusals: an amount the shared normaliser refuses (E-ING-007, 008, 010) drops the value with an issue
(code, kind, page, line; never content). Only the profit after tax may be negative (a minus sign or
parentheses); a sign marker on any other line, and `Dr`/`Cr` on any line, is E-ING-010. The same line
twice with different values is a conflict (E-ING-009) and drops the value. `audited` is None unless the
document states AUDITED or UNAUDITED.

The balance check: revenue from operations minus operating expenses, depreciation and finance costs must
equal the printed profit after tax. A mismatch is a break that keeps both numbers as printed; a missing
value counts as zero there, so a dropped or deleted line always shows. The borrowings lines have no
printed total in this layout, so they are read but cannot be checked inside the document.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

from saakshya.contracts import ERROR_CATALOGUE
from saakshya.ingestion.normalize.amounts import parse_amount
from saakshya.ingestion.normalize.dates import parse_date
from saakshya.ingestion.parsers.bank.extract import (
    CPT,
    ExtractionError,
    PageWords,
    Word,
    extract_pages,
)
from saakshya.ingestion.parsers.bank.parse import IssueKind, ParseFailure, ParseIssue

PROFILE_ID = "FS-F1"
FORM_MARK = "FINANCIAL STATEMENTS"
DATE_FORMAT = "%d/%m/%Y"

CRASH_CODE: str = ERROR_CATALOGUE["E-ING-003"].code
UNSUPPORTED_LAYOUT_CODE: str = ERROR_CATALOGUE["E-ING-004"].code
NON_INR_CODE: str = ERROR_CATALOGUE["E-ING-007"].code
CONFLICT_CODE: str = ERROR_CATALOGUE["E-ING-009"].code
FIELD_INVALID_CODE: str = ERROR_CATALOGUE["E-ING-010"].code

DETAIL_UNREADABLE = "the file could not be read as a PDF with text"
DETAIL_NOT_FS = (
    "no financial-statements title and particulars table header of a known layout was found"
)
DETAIL_NOT_INR = "the statements are not in Indian rupees"

LINE_TOLERANCE = 3 * CPT  # words whose tops differ by less than 3 pt are on one line
EDGE_TOLERANCE = 5 * CPT  # how far an amount's right edge may sit from its label's right edge
CHAIN_GAP = 4 * CPT  # words closer than this to an amount cell belong to it

OPEX = "operating_expenses_paise"
"""Printed and checked, never a contract field: it gets no evidence position."""
PROFIT = "profit_after_tax_paise"
_HEADER_KEYS = {"particulars": "particulars", "amount": "amount"}
# normalised row label -> field
_PL_ROWS: dict[str, str] = {
    "revenuefromoperations": "revenue_from_operations_paise",
    "operatingexpenses": OPEX,
    "depreciationandamortisation": "depreciation_paise",
    "financecosts": "finance_cost_paise",
    "profitaftertax": PROFIT,
}
_BORROWING_ROWS: dict[str, str] = {
    "currentmaturitiesoflongtermdebt": "current_maturities_ltd_paise",
    "totalborrowings": "total_borrowings_paise",
}
_ROWS = {**_PL_ROWS, **_BORROWING_ROWS}
_EXPENSES = (OPEX, "depreciation_paise", "finance_cost_paise")

_PERIOD = re.compile(r"^Financial Period : (\S+) to (\S+)$")
_ENTITY = re.compile(r"^Name of the Entity : ([\x20-\x7e]{2,120})$")
_MONTHS = re.compile(r"^Months in Period : (\S+)$")
_MONTHS_VALUE = re.compile(r"^[0-9]{1,2}$")
_AUDIT = re.compile(r"^Audit Status : (.+)$")
_SECTION = re.compile(r"^(?:STATEMENT OF PROFIT AND LOSS|BORROWINGS) \(AMOUNTS IN (\S+)\)$")
_FOOTER = re.compile(r"^Page [0-9]+ of [0-9]+$")
_AUDITS = {"AUDITED": True, "UNAUDITED": False}

BreakKind = Literal["PROFIT"]


@dataclass(frozen=True, slots=True)
class AmountRead:
    paise: int
    """Signed only for the profit after tax; every other value is >= 0."""
    page: int
    line: int


@dataclass(frozen=True, slots=True)
class FsBreak:
    """The printed profit after tax differs from revenue less the printed expenses. Both as printed; a
    missing value counts as zero."""

    kind: BreakKind
    stated_paise: int
    computed_paise: int


@dataclass(frozen=True, slots=True)
class ParsedFinancialStatements:
    profile_id: str
    page_count: int
    period_start: date | None
    period_end: date | None
    months_in_period: int | None
    audited: bool | None
    """None unless the document states AUDITED or UNAUDITED: never a default."""
    entity_name: str | None
    amounts: dict[str, AmountRead]
    """Field (a contract field or `operating_expenses_paise`) -> the value printed in its cell (absent:
    empty, refused or conflicting)."""
    breaks: tuple[FsBreak, ...]
    issues: tuple[ParseIssue, ...]
    positions: dict[str, tuple[int, int]]
    """Contract field -> (page, 1-based ordinal among the contract fields read on that page, in reading
    order): the place its `F` evidence id is built from."""
    ignored_lines: int
    """Lines that were none of the known parts of the layout. Their text is not kept."""


@dataclass(frozen=True, slots=True)
class FinancialsParseResult:
    statements: ParsedFinancialStatements | None
    failure: ParseFailure | None


def _failed(code: str, detail: str) -> FinancialsParseResult:
    return FinancialsParseResult(None, ParseFailure(code, detail))


# ---------------------------------------------------------------------------------------- lines


def _lines(words: tuple[Word, ...]) -> list[list[Word]]:
    lines: list[list[Word]] = []
    top = 0
    for word in sorted(words, key=lambda w: (w.top, w.x0)):
        if lines and word.top - top < LINE_TOLERANCE:
            lines[-1].append(word)
        else:
            lines.append([word])
            top = word.top
    return [sorted(line, key=lambda w: w.x0) for line in lines]


def _text(line: list[Word]) -> str:
    return " ".join(w.text for w in line)


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


@dataclass(frozen=True, slots=True)
class _Anchor:
    x0: int
    x1: int


def _header_anchors(line: list[Word]) -> dict[str, _Anchor] | None:
    """The column anchors if `line` is exactly a particulars-and-amount table header, else None."""
    if len(line) != len(_HEADER_KEYS):
        return None
    found = {
        role: _Anchor(word.x0, word.x1)
        for word in line
        for role, key in _HEADER_KEYS.items()
        if _norm(word.text) == key
    }
    return found if set(found) == set(_HEADER_KEYS) else None


def _cells(line: list[Word], anchors: dict[str, _Anchor]) -> tuple[str, str | None] | None:
    """(label, amount text or None), or None if some word belongs to neither column."""
    anchor = anchors["amount"]
    claimed: set[int] = set()
    start = next((i for i, w in enumerate(line) if abs(w.x1 - anchor.x1) <= EDGE_TOLERANCE), None)
    if start is not None:
        claimed.add(start)
        left, grew = line[start].x0, True
        while grew:  # words directly to the left of the cell belong to it
            grew = False
            for i, w in enumerate(line):
                if i not in claimed and left - CHAIN_GAP <= w.x1 <= left + CPT:
                    claimed.add(i)
                    left, grew = min(left, w.x0), True
    label: list[str] = []
    for i, word in enumerate(line):
        if i in claimed:
            continue
        if not (anchors["particulars"].x0 - EDGE_TOLERANCE <= word.x0 and word.x1 < anchor.x0):
            return None
        label.append(word.text)
    amount = " ".join(w.text for i, w in enumerate(line) if i in claimed) if claimed else None
    return " ".join(label), amount


# ---------------------------------------------------------------------------------------- read


@dataclass(slots=True)
class _Reader:
    pages: int = 0
    saw_mark: bool = False
    saw_header: bool = False
    saw_pl_line: bool = False
    currency_ok: bool = True
    period: tuple[date, date] | None = None
    months: int | None = None
    audited: bool | None = None
    entity_name: str | None = None
    amounts: dict[str, AmountRead] = field(default_factory=dict)
    conflicts: set[str] = field(default_factory=set)
    issues: list[ParseIssue] = field(default_factory=list)
    places: dict[str, tuple[int, int, int]] = field(default_factory=dict)
    """Contract field -> (page, line, x0) of the first place it was read."""
    ignored: int = 0

    def issue(self, code: str, kind: IssueKind, page: int, line: int) -> None:
        self.issues.append(ParseIssue(code, kind, page, line))

    def place(self, name: str, page: int, line: int, x0: int) -> None:
        if name != OPEX:
            self.places.setdefault(name, (page, line, x0))

    def info(self, text: str, page: int, line: int, x0: int) -> bool:
        """Read a header, section or footer line; False if it is none of them."""
        if FORM_MARK in text:
            self.saw_mark = True
        elif entity := _ENTITY.match(text):
            self.entity_name = entity.group(1).strip()
            self.place("entity_name", page, line, x0)
        elif period := _PERIOD.match(text):
            start = parse_date(period.group(1), DATE_FORMAT)
            end = parse_date(period.group(2), DATE_FORMAT)
            if start.value is None or end.value is None:
                bad = start if start.value is None else end
                self.issue(bad.error_code or FIELD_INVALID_CODE, "DATE", page, line)
            else:
                self.period = (start.value, end.value)
                self.place("period", page, line, x0)
        elif months := _MONTHS.match(text):
            value = months.group(1)
            if _MONTHS_VALUE.match(value) and 1 <= int(value) <= 12:
                self.months = int(value)
                self.place("months_in_period", page, line, x0)
            else:
                self.issue(FIELD_INVALID_CODE, "LAYOUT", page, line)
        elif audit := _AUDIT.match(text):
            known = _AUDITS.get(audit.group(1))
            if known is not None:  # anything else stays None: never a default
                self.audited = known
                self.place("audited", page, line, x0)
        elif section := _SECTION.match(text):
            self.currency_ok = self.currency_ok and section.group(1) == "INR"
        elif not _FOOTER.match(text):
            return False
        return True

    def amount(self, text: str, name: str, page: int, line: int) -> int | None:
        """One printed amount as paise (negative only for a loss), or None with an issue."""
        result = parse_amount(text)
        if result.value is None:
            self.issue(result.error_code or FIELD_INVALID_CODE, "AMOUNT", page, line)
            return None
        marker, magnitude = result.value.sign_marker, result.value.magnitude_paise
        if marker == "NONE":
            return magnitude
        if name == PROFIT and marker in ("MINUS", "PARENS"):
            return -magnitude
        self.issue(FIELD_INVALID_CODE, "AMOUNT", page, line)
        return None

    def table_line(self, label: str, text: str | None, page: int, line: int, x0: int) -> None:
        key = _norm(label)
        name = _ROWS.get(key)
        if name is None:
            self.ignored += 1
            return
        self.saw_pl_line = self.saw_pl_line or key in _PL_ROWS
        if text is None:
            return
        value = self.amount(text, name, page, line)
        if value is None or name in self.conflicts:
            return
        seen = self.amounts.get(name)
        if seen is None:
            self.amounts[name] = AmountRead(value, page, line)
            self.place(name, page, line, x0)
        elif seen.paise != value:
            self.conflicts.add(name)
            self.issue(CONFLICT_CODE, "AMOUNT", page, line)

    def breaks(self) -> tuple[FsBreak, ...]:
        if not self.saw_pl_line:
            return ()
        values = {
            name: read.paise for name, read in self.amounts.items() if name not in self.conflicts
        }
        stated = values.get(PROFIT, 0)
        computed = values.get("revenue_from_operations_paise", 0) - sum(
            values.get(n, 0) for n in _EXPENSES
        )
        return () if stated == computed else (FsBreak("PROFIT", stated, computed),)


def _non_ascii_kind(text: str, in_table: bool) -> IssueKind:
    """The issue kind for a refused non-ASCII line: what the line would have been read as."""
    if _PERIOD.match(text):
        return "DATE"
    if _SECTION.match(text):
        return "CURRENCY"
    return "AMOUNT" if in_table else "LAYOUT"


def _read(pages: tuple[PageWords, ...]) -> _Reader:
    reader = _Reader(pages=len(pages))
    for page in pages:
        anchors: dict[str, _Anchor] | None = None
        for index, line in enumerate(_lines(page.words), start=1):
            text = _text(line)
            if not text.isascii():  # before any header or value on the line is read
                kind = _non_ascii_kind(text, anchors is not None)
                reader.issue(FIELD_INVALID_CODE, kind, page.number, index)
                if kind == "CURRENCY":  # a currency that cannot be read is not rupees: fail closed
                    reader.currency_ok = False
                continue
            if (found := _header_anchors(line)) is not None:  # each table has its own header
                anchors, reader.saw_header = found, True
                continue
            if reader.info(text, page.number, index, line[0].x0):
                continue
            if anchors is None or (cells := _cells(line, anchors)) is None:
                reader.ignored += 1
                continue
            reader.table_line(cells[0], cells[1], page.number, index, anchors["amount"].x1)
    return reader


def _positions(places: dict[str, tuple[int, int, int]]) -> dict[str, tuple[int, int]]:
    """1-based ordinals per page, in reading order (line, then left edge)."""
    positions: dict[str, tuple[int, int]] = {}
    per_page: dict[int, int] = {}
    for name, (page, _line, _x0) in sorted(places.items(), key=lambda item: item[1]):
        per_page[page] = per_page.get(page, 0) + 1
        positions[name] = (page, per_page[page])
    return positions


def parse_financial_statements(data: bytes, *, max_pages: int = 20) -> FinancialsParseResult:
    """Parse `data` as financial statements in the F1 layout. Returns statements or a failure, never
    raises."""
    try:
        pages = extract_pages(data, max_pages=max_pages)
    except ExtractionError:
        return _failed(CRASH_CODE, DETAIL_UNREADABLE)
    except MemoryError:
        raise
    except Exception:  # pragma: no cover  (extract_pages converts everything it can)
        return _failed(CRASH_CODE, DETAIL_UNREADABLE)
    reader = _read(pages)
    if not (reader.saw_mark and reader.saw_header):
        return _failed(UNSUPPORTED_LAYOUT_CODE, DETAIL_NOT_FS)
    if not reader.currency_ok:
        return _failed(NON_INR_CODE, DETAIL_NOT_INR)
    amounts = {n: r for n, r in reader.amounts.items() if n not in reader.conflicts}
    places = {n: p for n, p in reader.places.items() if n not in reader.conflicts}
    return FinancialsParseResult(
        ParsedFinancialStatements(
            profile_id=PROFILE_ID,
            page_count=reader.pages,
            period_start=reader.period[0] if reader.period else None,
            period_end=reader.period[1] if reader.period else None,
            months_in_period=reader.months,
            audited=reader.audited,
            entity_name=reader.entity_name,
            amounts=amounts,
            breaks=reader.breaks(),
            issues=tuple(reader.issues),
            positions=_positions(places),
            ignored_lines=reader.ignored,
        ),
        None,
    )
