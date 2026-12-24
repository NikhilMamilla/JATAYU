"""Parse one rendered GSTR-3B PDF (the synthetic G1 layout) into printed values, stated totals and breaks.

Owner: Sathwik (W3-SW-01). Layer: L2 (ingestion). Allowed imports: contracts and this package.
Status: WORKING on the synthetic G1 layout only (same-author renderer); no real return format is claimed.

`parse_gst3b` runs only in the child process. It never raises (except `MemoryError`, which the child
reports as E-ING-002) and never corrects a number: it reads what is printed, refuses what it cannot read
in exactly one way, and reports what does not add up (PARSER_GUIDE section 4).

How the page is read (header-anchored, no stored coordinates):
1. words are grouped into lines by their top edge;
2. the layout is accepted only if a line carries the form mark `FORM GSTR-3B` and a table header names
   all six columns (nature of supplies, taxable value, IGST, CGST, SGST, Cess); anchors come from that
   header on each page;
3. on a table line, an amount column takes the word whose right edge is at its label's right edge, plus
   the words directly to its left (`USD 1,000.00`, `1,000.00 Cr` are then refused as one cell); the
   remaining words, left of every amount column, are the row's label;
4. the header lines (GSTIN, return period, filing frequency, status, date of filing), the section line
   (which states the currency), the tax summary and the page footer are read by their fixed labels.

Every line must be ASCII before anything on it is read (as in the KYC, Udyam and bureau parsers): a
full-width digit, a Cyrillic or Greek look-alike, a zero-width or direction mark anywhere on a line
refuses the whole line with E-ING-010 (kind: DATE, CURRENCY, AMOUNT or LAYOUT, by what the line would
have been), so its values are dropped and the totals they feed break; a refused section line also fails
the return as not in rupees (E-ING-007), and a refused title or table header leaves the layout
unrecognised (E-ING-004). Never normalised. Patterns use
`[0-9]`, never the regex digit class, which also matches other scripts' digits.

A refused amount (E-ING-007, 008, 010; a sign marker is E-ING-010, a return amount is never negative)
drops that value and records an issue (code, kind, page, line; never content). The same row printed twice
with different values is a conflict (E-ING-009) and drops the value. Totals are the balance check: the
Total row's taxable value against the four rows' taxable values, each tax column against the outward
taxable row's tax, and the tax liability against the sum of the taxes. A mismatch is a break that keeps
both numbers as printed; a missing value counts as zero there, so a dropped or deleted value always
shows. A total that is not printed is not checked.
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

PROFILE_ID = "GST3B-G1"
FORM_MARK = "FORM GSTR-3B"
DATE_FORMAT = "%d/%m/%Y"

CRASH_CODE: str = ERROR_CATALOGUE["E-ING-003"].code
UNSUPPORTED_LAYOUT_CODE: str = ERROR_CATALOGUE["E-ING-004"].code
NON_INR_CODE: str = ERROR_CATALOGUE["E-ING-007"].code
CONFLICT_CODE: str = ERROR_CATALOGUE["E-ING-009"].code
FIELD_INVALID_CODE: str = ERROR_CATALOGUE["E-ING-010"].code

DETAIL_UNREADABLE = "the file could not be read as a PDF with text"
DETAIL_NOT_GST3B = "no GSTR-3B title and outward-supplies table header of a known layout was found"
DETAIL_NOT_INR = "the return is not in Indian rupees"

LINE_TOLERANCE = 3 * CPT  # words whose tops differ by less than 3 pt are on one line
EDGE_TOLERANCE = 5 * CPT  # how far an amount's right edge may sit from its label's right edge
CHAIN_GAP = 4 * CPT  # words closer than this to an amount cell belong to it

AMOUNT_ROLES = ("taxable", "igst", "cgst", "sgst", "cess")
TAX_ROLES = ("igst", "cgst", "sgst", "cess")
_HEADER_KEYS = {
    "nature": "natureofsupplies",
    "taxable": "taxablevalue",
    "igst": "igst",
    "cgst": "cgst",
    "sgst": "sgst",
    "cess": "cess",
}
_TAX_FIELDS = {role: f"{role}_paise" for role in TAX_ROLES}
# normalised row label -> (field in the taxable column, fields by tax role)
_ROWS: dict[str, tuple[str, dict[str, str]]] = {
    "outwardtaxablesupplies": ("taxable_outward_paise", _TAX_FIELDS),
    "zeroratedsupplies": ("zero_rated_paise", {}),
    "nilratedandexemptsupplies": ("nil_exempt_paise", {}),
    "nongstoutwardsupplies": ("non_gst_paise", {}),
}
TAXABLE_COLUMN_FIELDS = tuple(taxable for taxable, _ in _ROWS.values())
_TOTAL_KEY = "total"

_GSTIN = re.compile(r"^GSTIN : (\S+)$")
_LEGAL_NAME = re.compile(r"^Legal Name : ([\x20-\x7e]{2,120})$")
_MASKED_GSTIN = re.compile(r"^X{11}[0-9]{4}$")
_PERIOD = re.compile(r"^Return Period : (\S+) to (\S+)$")
_FREQUENCY = re.compile(r"^Filing Frequency : (\S+)$")
_STATUS = re.compile(r"^Filing Status : (.+)$")
_FILED_ON = re.compile(r"^Date of Filing : (\S+)$")
_SECTION = re.compile(r"^OUTWARD SUPPLIES \(AMOUNTS IN (\S+)\)$")
_SUMMARY_TITLE = "TAX SUMMARY"
_LIABILITY = re.compile(r"^Total Tax Liability : (\S+)$")
_FOOTER = re.compile(r"^Page [0-9]+ of [0-9]+$")
_STATUSES: dict[str, Literal["FILED", "NOT_FILED"]] = {"FILED": "FILED", "NOT FILED": "NOT_FILED"}

BreakKind = Literal["TAXABLE", "IGST", "CGST", "SGST", "CESS", "LIABILITY"]
_BREAK_KIND: dict[str, BreakKind] = {"igst": "IGST", "cgst": "CGST", "sgst": "SGST", "cess": "CESS"}


@dataclass(frozen=True, slots=True)
class AmountRead:
    paise: int
    """Always >= 0: a return amount with a sign marker is refused."""
    page: int
    line: int


@dataclass(frozen=True, slots=True)
class GstBreak:
    """A printed total that differs from the sum of its printed parts. Both numbers are as printed."""

    kind: BreakKind
    stated_paise: int
    computed_paise: int


@dataclass(frozen=True, slots=True)
class ParsedGstReturn:
    profile_id: str
    page_count: int
    gstin_masked: str | None
    """Only a masked GSTIN (eleven `X` and four digits) is kept; anything else is not stored."""
    legal_name: str | None
    period_start: date | None
    period_end: date | None
    filing_frequency: Literal["MONTHLY", "QUARTERLY"] | None
    filing_status: Literal["FILED", "NOT_FILED", "UNKNOWN"]
    filed_on: date | None
    amounts: dict[str, AmountRead]
    """Contract amount field -> the value printed in its cell (absent: empty, refused or conflicting)."""
    stated: dict[str, int]
    """The Total row by column (`taxable` and the tax roles) and `liability`, as printed."""
    breaks: tuple[GstBreak, ...]
    issues: tuple[ParseIssue, ...]
    positions: dict[str, tuple[int, int]]
    """Contract field -> (page, 1-based ordinal among the fields read on that page, in reading order):
    the place its `F` evidence id is built from."""
    ignored_lines: int
    """Lines that were none of the known parts of the layout. Their text is not kept."""


@dataclass(frozen=True, slots=True)
class GstParseResult:
    gst_return: ParsedGstReturn | None
    failure: ParseFailure | None


def _failed(code: str, detail: str) -> GstParseResult:
    return GstParseResult(None, ParseFailure(code, detail))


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
    """The column anchors if `line` is the outward-supplies table header, else None."""
    found: dict[str, _Anchor] = {}
    i = 0
    while i < len(line):
        for span in (3, 2, 1):
            if i + span > len(line):
                continue
            key = _norm("".join(w.text for w in line[i : i + span]))
            role = next((r for r, k in _HEADER_KEYS.items() if r not in found and key == k), None)
            if role is not None:
                found[role] = _Anchor(line[i].x0, line[i + span - 1].x1)
                i += span
                break
        else:
            i += 1
    return found if set(found) == set(_HEADER_KEYS) else None


def _cells(line: list[Word], anchors: dict[str, _Anchor]) -> dict[str, str] | None:
    """Text per column, or None if some word belongs to no column."""
    claimed: dict[int, str] = {}
    for role in AMOUNT_ROLES:
        anchor = anchors[role]
        start = next(
            (
                i
                for i, w in enumerate(line)
                if i not in claimed and abs(w.x1 - anchor.x1) <= EDGE_TOLERANCE
            ),
            None,
        )
        if start is None:
            continue
        claimed[start] = role
        left, grew = line[start].x0, True
        while grew:  # words directly to the left of the cell belong to it
            grew = False
            for i, w in enumerate(line):
                if i not in claimed and left - CHAIN_GAP <= w.x1 <= left + CPT:
                    claimed[i], left, grew = role, min(left, w.x0), True
    first_amount = min(anchors[r].x0 for r in AMOUNT_ROLES)
    parts: dict[str, list[str]] = {}
    for i, word in enumerate(line):
        cell: str | None = claimed.get(i)
        if (
            cell is None
            and anchors["nature"].x0 - EDGE_TOLERANCE <= word.x0
            and word.x1 < first_amount
        ):
            cell = "nature"
        if cell is None:
            return None
        parts.setdefault(cell, []).append(word.text)
    return {role: " ".join(texts) for role, texts in parts.items()}


# ---------------------------------------------------------------------------------------- read


@dataclass(slots=True)
class _Reader:
    pages: int = 0
    saw_mark: bool = False
    saw_header: bool = False
    currency_ok: bool = True
    gstin: str | None = None
    legal_name: str | None = None
    period: tuple[date, date] | None = None
    frequency: Literal["MONTHLY", "QUARTERLY"] | None = None
    status: Literal["FILED", "NOT_FILED", "UNKNOWN"] = "UNKNOWN"
    filed_on: date | None = None
    amounts: dict[str, AmountRead] = field(default_factory=dict)
    conflicts: set[str] = field(default_factory=set)
    stated: dict[str, int] = field(default_factory=dict)
    issues: list[ParseIssue] = field(default_factory=list)
    places: dict[str, tuple[int, int, int]] = field(default_factory=dict)
    """Contract field -> (page, line, x0) of the first place it was read."""
    ignored: int = 0

    def issue(self, code: str, kind: IssueKind, page: int, line: int) -> None:
        self.issues.append(ParseIssue(code, kind, page, line))

    def place(self, name: str, page: int, line: int, x0: int) -> None:
        self.places.setdefault(name, (page, line, x0))

    def info(self, text: str, page: int, line: int, x0: int) -> bool:
        """Read a header, section, summary or footer line; False if it is none of them."""
        if FORM_MARK in text:
            self.saw_mark = True
        elif gstin := _GSTIN.match(text):
            self.gstin = gstin.group(1) if _MASKED_GSTIN.match(gstin.group(1)) else None
        elif name := _LEGAL_NAME.match(text):
            self.legal_name = name.group(1).strip()
            self.place("legal_name", page, line, x0)
        elif period := _PERIOD.match(text):
            start = parse_date(period.group(1), DATE_FORMAT)
            end = parse_date(period.group(2), DATE_FORMAT)
            if start.value is None or end.value is None:
                bad = start if start.value is None else end
                self.issue(bad.error_code or FIELD_INVALID_CODE, "DATE", page, line)
            else:
                self.period = (start.value, end.value)
                self.place("period", page, line, x0)
        elif frequency := _FREQUENCY.match(text):
            value = frequency.group(1)
            if value in ("MONTHLY", "QUARTERLY"):
                self.frequency = "MONTHLY" if value == "MONTHLY" else "QUARTERLY"
                self.place("filing_frequency", page, line, x0)
            else:
                self.issue(FIELD_INVALID_CODE, "LAYOUT", page, line)
        elif status := _STATUS.match(text):
            known = _STATUSES.get(status.group(1))
            if known is not None:  # anything else stays UNKNOWN: never a default
                self.status = known
                self.place("filing_status", page, line, x0)
        elif filed := _FILED_ON.match(text):
            parsed = parse_date(filed.group(1), DATE_FORMAT)
            if parsed.value is None:
                self.issue(parsed.error_code or FIELD_INVALID_CODE, "DATE", page, line)
            else:
                self.filed_on = parsed.value
                self.place("filed_on", page, line, x0)
        elif section := _SECTION.match(text):
            self.currency_ok = self.currency_ok and section.group(1) == "INR"
        elif liability := _LIABILITY.match(text):
            amount = self.amount(liability.group(1), page, line)
            if amount is not None:
                self.stated["liability"] = amount
        elif not (text == _SUMMARY_TITLE or _FOOTER.match(text)):
            return False
        return True

    def amount(self, text: str, page: int, line: int) -> int | None:
        """One printed amount as non-negative paise, or None with an issue."""
        result = parse_amount(text)
        if result.value is None:
            self.issue(result.error_code or FIELD_INVALID_CODE, "AMOUNT", page, line)
            return None
        if result.value.sign_marker != "NONE":
            self.issue(FIELD_INVALID_CODE, "AMOUNT", page, line)
            return None
        return result.value.magnitude_paise

    def table_line(self, cells: dict[str, str], page: int, line: int, xs: dict[str, int]) -> None:
        key = _norm(cells.get("nature", ""))
        if key == _TOTAL_KEY:
            for role in AMOUNT_ROLES:
                if role in cells and (value := self.amount(cells[role], page, line)) is not None:
                    self.stated[role] = value
            return
        if key not in _ROWS:
            self.ignored += 1
            return
        taxable_field, tax_fields = _ROWS[key]
        for role, name in (("taxable", taxable_field), *tax_fields.items()):
            if role not in cells:
                continue
            value = self.amount(cells[role], page, line)
            if value is None or name in self.conflicts:
                continue
            seen = self.amounts.get(name)
            if seen is None:
                self.amounts[name] = AmountRead(value, page, line)
                self.place(name, page, line, xs[role])
            elif seen.paise != value:
                self.conflicts.add(name)
                self.issue(CONFLICT_CODE, "AMOUNT", page, line)

    def breaks(self) -> tuple[GstBreak, ...]:
        values = {
            name: read.paise for name, read in self.amounts.items() if name not in self.conflicts
        }
        checks: list[tuple[BreakKind, str, int]] = [
            ("TAXABLE", "taxable", sum(values.get(n, 0) for n in TAXABLE_COLUMN_FIELDS))
        ]
        for role in TAX_ROLES:
            kind = _BREAK_KIND[role]
            checks.append((kind, role, values.get(_TAX_FIELDS[role], 0)))
        checks.append(
            ("LIABILITY", "liability", sum(values.get(n, 0) for n in _TAX_FIELDS.values()))
        )
        return tuple(
            GstBreak(kind, self.stated[key], computed)
            for kind, key, computed in checks
            if key in self.stated and self.stated[key] != computed
        )


def _non_ascii_kind(text: str, in_table: bool) -> IssueKind:
    """The issue kind for a refused non-ASCII line: what the line would have been read as."""
    if _PERIOD.match(text) or _FILED_ON.match(text):
        return "DATE"
    if _SECTION.match(text):
        return "CURRENCY"
    if in_table or _LIABILITY.match(text):
        return "AMOUNT"
    return "LAYOUT"


def _read(pages: tuple[PageWords, ...]) -> _Reader:
    reader = _Reader(pages=len(pages))
    in_summary = False
    for page in pages:
        anchors: dict[str, _Anchor] | None = None
        for index, line in enumerate(_lines(page.words), start=1):
            text = _text(line)
            if not text.isascii():  # before any header or value on the line is read
                kind = _non_ascii_kind(text, anchors is not None and not in_summary)
                reader.issue(FIELD_INVALID_CODE, kind, page.number, index)
                if kind == "CURRENCY":  # a currency that cannot be read is not rupees: fail closed
                    reader.currency_ok = False
                continue
            if text == _SUMMARY_TITLE:
                in_summary = True
            if anchors is None and (found := _header_anchors(line)) is not None:
                anchors, reader.saw_header = found, True
                continue
            if reader.info(text, page.number, index, line[0].x0):
                continue
            if anchors is None or in_summary:
                reader.ignored += 1
                continue
            cells = _cells(line, anchors)
            if cells is None:
                reader.ignored += 1
                continue
            xs = {role: a.x1 for role, a in anchors.items()}
            reader.table_line(cells, page.number, index, xs)
    return reader


def _positions(places: dict[str, tuple[int, int, int]]) -> dict[str, tuple[int, int]]:
    """1-based ordinals per page, in reading order (line, then left edge)."""
    positions: dict[str, tuple[int, int]] = {}
    per_page: dict[int, int] = {}
    for name, (page, _line, _x0) in sorted(places.items(), key=lambda item: item[1]):
        per_page[page] = per_page.get(page, 0) + 1
        positions[name] = (page, per_page[page])
    return positions


def parse_gst3b(data: bytes, *, max_pages: int = 20) -> GstParseResult:
    """Parse `data` as a GSTR-3B in the G1 layout. Returns a return or a failure, never raises."""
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
        return _failed(UNSUPPORTED_LAYOUT_CODE, DETAIL_NOT_GST3B)
    if not reader.currency_ok:
        return _failed(NON_INR_CODE, DETAIL_NOT_INR)
    amounts = {n: r for n, r in reader.amounts.items() if n not in reader.conflicts}
    places = {n: p for n, p in reader.places.items() if n not in reader.conflicts}
    return GstParseResult(
        ParsedGstReturn(
            profile_id=PROFILE_ID,
            page_count=reader.pages,
            gstin_masked=reader.gstin,
            legal_name=reader.legal_name,
            period_start=reader.period[0] if reader.period else None,
            period_end=reader.period[1] if reader.period else None,
            filing_frequency=reader.frequency,
            filing_status=reader.status,
            filed_on=reader.filed_on,
            amounts=amounts,
            stated=dict(reader.stated),
            breaks=reader.breaks(),
            issues=tuple(reader.issues),
            positions=_positions(places),
            ignored_lines=reader.ignored,
        ),
        None,
    )
