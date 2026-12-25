"""Parse one rendered GSTR-3B PDF (the synthetic G1 or P1 layout) into printed values, stated totals and breaks.

Owner: Sathwik (W3-SW-01). Layer: L2 (ingestion). Allowed imports: contracts and this package.
Status: WORKING on the two synthetic layouts only (same-author renderers); no real return format is claimed.

Two layouts, told apart by the title of table 3.1 (P1 has it, G1 has none):
- G1 (`GST3B-G1`): one table of outward supplies with a Total row and a tax summary, read as below.
- P1 (`GST3B-P1`): shaped like the public form. The header rows are read by their labels (Year, Period,
  Frequency, 1. GSTIN, 2(a) legal name, 2(c) ARN, 2(d) date of ARN). Table 3.1 row (a) gives the
  taxable value and the four taxes, rows (b), (c) and (e) the zero-rated, nil/exempt and non-GST values;
  row (d) (reverse charge) and the taxes of (b), (c) and (e) are not contract fields and are not read.
  Table 6.1 part (A) gives the tax payable of each tax: that is the stated total each tax of 3.1 (a) is
  checked against. Part (B) and tables 3.1.1, 3.2, 4, 5 and 5.1 are counted as ignored lines. The
  filing status comes only from the ARN row: an ARN is FILED, "Not filed" is NOT_FILED, no row is
  UNKNOWN. P1 prints no total of the taxable values, so a changed taxable value cannot break anything
  (a known miss of this layout, written down here and in its pull request).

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
PROFILE_ID_PUBLIC = "GST3B-P1"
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

# ---- P1: the public-form layout. Exact titles and labels; amounts as in G1.
P1_TITLE_31 = "3.1 Details of Outward Supplies and inward supplies liable to reverse charge"
P1_TITLE_61 = "6.1 Payment of tax"
_P1_SECTIONS = {
    P1_TITLE_31: "3.1",
    "3.1.1 Details of Supplies notified under section 9(5) of the CGST Act, 2017": "3.1.1",
    "3.2 Of the supplies shown in 3.1 (a), inter-State supplies to unregistered persons, "
    "composition taxable persons and UIN holders": "3.2",
    "4. Eligible ITC": "4",
    "5. Values of exempt, nil-rated and non-GST inward supplies": "5",
    "5.1 Interest and Late fee payable": "5.1",
    P1_TITLE_61: "6.1",
}
_P1_KEYS_31 = {
    "nature": "natureofsupplies",
    "taxable": "totaltaxablevalue",
    "igst": "integratedtax",
    "cgst": "centraltax",
    "sgst": "stateuttax",
    "cess": "cess",
}
_P1_KEYS_61 = {
    "nature": "description",
    "payable": "taxpayable",
    "itc_igst": "integratedtax",
    "itc_cgst": "centraltax",
    "itc_sgst": "stateuttax",
    "itc_cess": "cess",
    "cash": "taxpaidincash",
    "interest": "interestpaidincash",
    "late_fee": "latefeepaidincash",
}
_P1_ROLES_61 = tuple(role for role in _P1_KEYS_61 if role != "nature")
_RowMap = dict[str, tuple[str, dict[str, str]] | None]
# normalised row label -> (field in the taxable column, fields by tax role); None: known, not read
_P1_ROWS_31: _RowMap = {
    "aoutwardtaxablesuppliesotherthanzeroratednilratedandexempted": (
        "taxable_outward_paise",
        _TAX_FIELDS,
    ),
    "boutwardtaxablesupplieszerorated": ("zero_rated_paise", {}),
    "cotheroutwardsuppliesnilratedexempted": ("nil_exempt_paise", {}),
    "dinwardsuppliesliabletoreversecharge": None,
    "enongstoutwardsupplies": ("non_gst_paise", {}),
}
_P1_TAX_ROWS = {"integratedtax": "igst", "centraltax": "cgst", "stateuttax": "sgst", "cess": "cess"}
_P1_PART_A = "aotherthanreversecharge"
_P1_PART_B = "breversecharge"
_P1_YEAR = re.compile(r"^Year : ([0-9]{4})-([0-9]{2})$")
_P1_PERIOD = re.compile(r"^Period : ([A-Z][a-z]{2,8})(?: - ([A-Z][a-z]{2,8}))?$")
_P1_FREQUENCY = re.compile(r"^Frequency : (\S+)$")
_P1_GSTIN = re.compile(r"^1\. GSTIN (\S+)$")
_P1_GSTIN_EMPTY = "1. GSTIN"
_P1_LEGAL = re.compile(r"^2\(a\)\. Legal name of the registered person ([\x20-\x7e]{2,120})$")
_P1_LEGAL_EMPTY = "2(a). Legal name of the registered person"
_P1_TRADE = "2(b). Trade name, if any"
_P1_ARN = re.compile(r"^2\(c\)\. ARN (.+)$")
_P1_ARN_VALUE = re.compile(r"^AA[0-9]{13}$")
_P1_NOT_FILED = "Not filed"
_P1_ARN_DATE = re.compile(r"^2\(d\)\. Date of ARN (\S+)$")
_P1_CURRENCY = re.compile(r"^\(Amounts in (\S+)\)$")
_P1_DATE_LIKE = re.compile(r"^(Year :|Period :|2\(d\)\. Date of ARN)")
_P1_CURRENCY_LIKE = re.compile(r"^\(Amounts in ")
MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)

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


def _header_anchors(
    line: list[Word], keys: dict[str, str] = _HEADER_KEYS, max_span: int = 3
) -> dict[str, _Anchor] | None:
    """The column anchors if `line` is the header of a table with these columns, else None."""
    found: dict[str, _Anchor] = {}
    i = 0
    while i < len(line):
        for span in range(max_span, 0, -1):
            if i + span > len(line):
                continue
            key = _norm("".join(w.text for w in line[i : i + span]))
            role = next((r for r, k in keys.items() if r not in found and key == k), None)
            if role is not None:
                found[role] = _Anchor(line[i].x0, line[i + span - 1].x1)
                i += span
                break
        else:
            i += 1
    return found if set(found) == set(keys) else None


def _cells(
    line: list[Word], anchors: dict[str, _Anchor], roles: tuple[str, ...] = AMOUNT_ROLES
) -> dict[str, str] | None:
    """Text per column, or None if some word belongs to no column."""
    claimed: dict[int, str] = {}
    for role in roles:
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
    first_amount = min(anchors[r].x0 for r in roles)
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
    stated_conflicts: set[str] = field(default_factory=set)
    """P1: a 6.1 tax payable printed twice with different values; it is then not a stated total."""
    part: str | None = None
    """P1: the part of table 6.1 being read, `A` or `B`."""
    fy_first: int | None = None
    """P1: the first calendar year of the printed financial year."""
    months: tuple[int, int, int, int, int] | None = None
    """P1: (first month, last month, page, line, x0) of the printed period."""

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

    def table_line(
        self,
        cells: dict[str, str],
        page: int,
        line: int,
        xs: dict[str, int],
        rows: _RowMap | None = None,
    ) -> None:
        """A line of the outward-supplies table: G1's table (with its Total row) or P1's table 3.1."""
        key = _norm(cells.get("nature", ""))
        if rows is None and key == _TOTAL_KEY:
            for role in AMOUNT_ROLES:
                if role in cells and (value := self.amount(cells[role], page, line)) is not None:
                    self.stated[role] = value
            return
        known: _RowMap = {**_ROWS} if rows is None else rows
        if key not in known:
            self.ignored += 1
            return
        row = known[key]
        if row is None:  # a row the layout has but the contract does not carry
            return
        taxable_field, tax_fields = row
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

    def payment_line(self, cells: dict[str, str], page: int, line: int) -> None:
        """P1: a line of table 6.1. Part (A) tax payable is the stated total of each tax."""
        key = _norm(cells.get("nature", ""))
        if key in (_P1_PART_A, _P1_PART_B):
            self.part = "A" if key == _P1_PART_A else "B"
            return
        role = _P1_TAX_ROWS.get(key)
        if role is None:
            self.ignored += 1
            return
        if self.part != "A" or "payable" not in cells or role in self.stated_conflicts:
            return  # reverse charge is not checked against table 3.1
        value = self.amount(cells["payable"], page, line)
        if value is None:
            return
        seen = self.stated.get(role)
        if seen is None:
            self.stated[role] = value
        elif seen != value:
            del self.stated[role]
            self.stated_conflicts.add(role)
            self.issue(CONFLICT_CODE, "AMOUNT", page, line)

    def public_info(self, text: str, page: int, line: int, x0: int) -> bool:
        """P1: read a header, currency or footer line; False if it is none of them."""
        if FORM_MARK in text or text in (_P1_GSTIN_EMPTY, _P1_LEGAL_EMPTY, _P1_TRADE):
            self.saw_mark = self.saw_mark or FORM_MARK in text
        elif currency := _P1_CURRENCY.match(text):
            self.currency_ok = self.currency_ok and currency.group(1) == "INR"
        elif year := _P1_YEAR.match(text):
            first, suffix = int(year.group(1)), int(year.group(2))
            if suffix == (first + 1) % 100:
                self.fy_first = first
            else:
                self.issue(FIELD_INVALID_CODE, "DATE", page, line)
        elif period := _P1_PERIOD.match(text):
            names = (period.group(1), period.group(2) or period.group(1))
            if all(name in MONTHS for name in names):
                first, last = (MONTHS.index(name) + 1 for name in names)
                self.months = (first, last, page, line, x0)
            else:
                self.issue(FIELD_INVALID_CODE, "DATE", page, line)
        elif frequency := _P1_FREQUENCY.match(text):
            value = frequency.group(1)
            if value in ("MONTHLY", "QUARTERLY"):
                self.frequency = "MONTHLY" if value == "MONTHLY" else "QUARTERLY"
                self.place("filing_frequency", page, line, x0)
            else:
                self.issue(FIELD_INVALID_CODE, "LAYOUT", page, line)
        elif gstin := _P1_GSTIN.match(text):
            self.gstin = gstin.group(1) if _MASKED_GSTIN.match(gstin.group(1)) else None
        elif name := _P1_LEGAL.match(text):
            self.legal_name = name.group(1).strip()
            self.place("legal_name", page, line, x0)
        elif arn := _P1_ARN.match(text):
            value = arn.group(1)
            if value == _P1_NOT_FILED or _P1_ARN_VALUE.match(value):
                self.status = "NOT_FILED" if value == _P1_NOT_FILED else "FILED"
                self.place("filing_status", page, line, x0)
            else:  # an ARN we cannot read says nothing: the status stays UNKNOWN
                self.issue(FIELD_INVALID_CODE, "LAYOUT", page, line)
        elif filed := _P1_ARN_DATE.match(text):
            parsed = parse_date(filed.group(1), DATE_FORMAT)
            if parsed.value is None:
                self.issue(parsed.error_code or FIELD_INVALID_CODE, "DATE", page, line)
            else:
                self.filed_on = parsed.value
                self.place("filed_on", page, line, x0)
        elif not _FOOTER.match(text):
            return False
        return True

    def public_period(self) -> None:
        """P1: the period from the financial year and its months (April is the first month)."""
        if self.fy_first is None or self.months is None:
            return
        first, last, page, line, x0 = self.months
        if (last - 4) % 12 < (first - 4) % 12:  # the period would run past March
            self.issue(FIELD_INVALID_CODE, "DATE", page, line)
            return
        start_year = self.fy_first if first >= 4 else self.fy_first + 1
        end_year = self.fy_first if last >= 4 else self.fy_first + 1
        following = date(end_year + last // 12, last % 12 + 1, 1)
        self.period = (date(start_year, first, 1), date.fromordinal(following.toordinal() - 1))
        self.place("period", page, line, x0)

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


def _non_ascii_kind_public(text: str, in_table: bool) -> IssueKind:
    """P1: the issue kind for a refused non-ASCII line."""
    if _P1_DATE_LIKE.match(text):
        return "DATE"
    if _P1_CURRENCY_LIKE.match(text):
        return "CURRENCY"
    return "AMOUNT" if in_table else "LAYOUT"


def _is_public(pages: tuple[PageWords, ...]) -> bool:
    """True if a page carries the title of P1's table 3.1."""
    return any(_text(line) == P1_TITLE_31 for page in pages for line in _lines(page.words))


def _read_public(pages: tuple[PageWords, ...]) -> _Reader:
    reader = _Reader(pages=len(pages))
    section: str | None = None
    anchors: dict[str, _Anchor] | None = None
    for page in pages:
        for index, line in enumerate(_lines(page.words), start=1):
            text = _text(line)
            in_table = anchors is not None and section in ("3.1", "6.1")
            if not text.isascii():  # before any header or value on the line is read
                kind = _non_ascii_kind_public(text, in_table)
                reader.issue(FIELD_INVALID_CODE, kind, page.number, index)
                if kind == "CURRENCY":  # a currency that cannot be read is not rupees: fail closed
                    reader.currency_ok = False
                continue
            if text in _P1_SECTIONS:
                section, anchors = _P1_SECTIONS[text], None
                continue
            if section in ("3.1", "6.1") and anchors is None:
                keys = _P1_KEYS_31 if section == "3.1" else _P1_KEYS_61
                if (found := _header_anchors(line, keys, max_span=5)) is not None:
                    anchors = found
                    reader.saw_header = reader.saw_header or section == "3.1"
                    continue
            if reader.public_info(text, page.number, index, line[0].x0):
                continue
            if anchors is None or section not in ("3.1", "6.1"):
                reader.ignored += 1
                continue
            roles = AMOUNT_ROLES if section == "3.1" else _P1_ROLES_61
            cells = _cells(line, anchors, roles)
            if cells is None:
                reader.ignored += 1
                continue
            if section == "3.1":
                xs = {role: a.x1 for role, a in anchors.items()}
                reader.table_line(cells, page.number, index, xs, _P1_ROWS_31)
            else:
                reader.payment_line(cells, page.number, index)
    reader.public_period()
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
    """Parse `data` as a GSTR-3B in the G1 or the P1 layout. Returns a return or a failure, never raises."""
    try:
        pages = extract_pages(data, max_pages=max_pages)
    except ExtractionError:
        return _failed(CRASH_CODE, DETAIL_UNREADABLE)
    except MemoryError:
        raise
    except Exception:  # pragma: no cover  (extract_pages converts everything it can)
        return _failed(CRASH_CODE, DETAIL_UNREADABLE)
    public = _is_public(pages)
    reader = _read_public(pages) if public else _read(pages)
    if not (reader.saw_mark and reader.saw_header):
        return _failed(UNSUPPORTED_LAYOUT_CODE, DETAIL_NOT_GST3B)
    if not reader.currency_ok:
        return _failed(NON_INR_CODE, DETAIL_NOT_INR)
    amounts = {n: r for n, r in reader.amounts.items() if n not in reader.conflicts}
    places = {n: p for n, p in reader.places.items() if n not in reader.conflicts}
    return GstParseResult(
        ParsedGstReturn(
            profile_id=PROFILE_ID_PUBLIC if public else PROFILE_ID,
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
