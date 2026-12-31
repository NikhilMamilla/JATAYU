"""Parse one rendered bank statement PDF into printed rows, stated totals and balance breaks.

`parse_bank_statement` runs only in the child process. It never raises (except `MemoryError`, which
the child reports as E-ING-002) and never corrects a number: it reads what is printed, refuses what it
cannot read in exactly one way, and reports what does not add up (rule 4, design B1).

How a page is read (header-anchored, no stored coordinates, see `profile.py`):
1. words are grouped into lines by their top edge;
2. the header line (a line whose words name the date, narration, balance and amount columns) gives
   each column's anchor on that page. A page with no header of its own (a layout that prints it once)
   keeps the anchors of the page before. On a page with no one-line header, a header printed on two lines is
   read as one: each word of the lower line joins the label it sits under (`Withdrawal` over `Amount`), and a word
   under no label or under two means the lines are not a header;
3. on a table line, right-aligned columns (amounts, balance) take the words whose right edge is at
   their label's right edge, plus the words directly to their left (a `Cr` suffix), and left-aligned
   columns take the words from their label's left edge up to the next label;
4. an opening, closing, brought-forward or carried-forward line is a marker, not a row; a line with a
   date starts a row; a line with only narration text continues the row before it, joined with one
   space; a row that prints `0.00` and leaves the balance as it was is an information row, skipped;
   the repeated header, the page footer and the summary block are not rows.

A value that is refused (E-ING-007, 008, 010) drops that row and records an issue (code, kind, page,
line; never content). The rest of the document is used, and because the dropped row is missing, the
next row breaks the running balance, so a drop can never pass silently.

Two ways in: a NAMED profile (its own labels and date format; the result is returned with its breaks
reported) and the GENERIC profile (every common label, date format inferred from the document). A
generic result is accepted only if every row passes the balance check, otherwise it is refused
(E-ING-004); a date order the document cannot settle is refused as E-ING-008. A long generic result that adds
up everywhere but one place, where a printed total or the opening or closing balance also disagrees (a row left
out, an amount changed), is refused as E-ING-009 instead, with the page and row where the figures stop adding up
when the figures can say where: it is still not used, nothing is repaired. The GENERIC way also
copes with how banks commonly print (decision 93), and the balance check judges every one of these:
- newest transaction first: the rows are turned round only if they then add up and did not before;
- `0.00` or `-` in the empty one of the debit and credit columns;
- an opening balance printed above the table, and a period written in other words. With no period
  printed, the first and the last transaction dates are used, which never claims more than was seen;
- an account number in a bank's own words: it is masked at once, and two different ones leave it empty,
  so the statement is not taken;
- no opening balance at all: every row after the first must add up, and one BALANCE issue says that the
  first could not be checked, so the statement is never reported as fully read.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

from saakshya.contracts import ERROR_CATALOGUE
from saakshya.ingestion.normalize.amounts import balance_paise, parse_amount
from saakshya.ingestion.normalize.balance import (
    BalanceReport,
    BalanceRow,
    BreakKind,
    StatedTotals,
    check_balances,
)
from saakshya.ingestion.normalize.dates import DATE_FORMATS, parse_date
from saakshya.ingestion.parsers.bank.extract import (
    CPT,
    ExtractionError,
    PageWords,
    Word,
    extract_pages,
)
from saakshya.ingestion.parsers.bank.profile import (
    GENERIC,
    KNOWN_PROFILES,
    RIGHT_ALIGNED_ROLES,
    ROLES,
    UNUSED_ROLES,
    BankLayoutProfile,
)

CRASH_CODE: str = ERROR_CATALOGUE["E-ING-003"].code
UNSUPPORTED_LAYOUT_CODE: str = ERROR_CATALOGUE["E-ING-004"].code
NON_INR_CODE: str = ERROR_CATALOGUE["E-ING-007"].code
AMBIGUOUS_CODE: str = ERROR_CATALOGUE["E-ING-008"].code
FIELD_INVALID_CODE: str = ERROR_CATALOGUE["E-ING-010"].code
FIGURES_CODE: str = ERROR_CATALOGUE["E-ING-009"].code
PICTURE_CODE: str = ERROR_CATALOGUE["E-ING-011"].code

MAX_NARRATION_CHARS = 512
MAX_REF_CHARS = 64
TRUNCATION_MARK = "…"
LINE_TOLERANCE = 3 * CPT  # words whose tops differ by less than 3 pt are on one line
EDGE_TOLERANCE = 5 * CPT  # how far a word may sit from its column's anchor
CHAIN_GAP = 4 * CPT  # words closer than this to a right-aligned cell belong to it (`1,234.56 Cr`)

_HOLDER = re.compile(
    r"^(?:account name|name of (?:the )?account holder|account holder(?:'s)?(?: name)?|a/c name|customer name)"
    r"\s*[:\-]\s*([A-Za-z][A-Za-z0-9 .,&'()/-]{1,98})$",
    re.IGNORECASE,
)
_ACCOUNT = re.compile(r"^Account No : (\S+) Currency : (\S+)$")
_PERIOD = re.compile(r"^Statement Period : (\S+) to (\S+)$")
_PRINTED_DATE = r"[0-9]{1,2}(?:[/.-][0-9]{1,2}[/.-][0-9]{2,4}|[ -][A-Za-z]{3},?[ -][0-9]{2,4})"
_ANY_PERIOD = re.compile(
    rf"(?<![0-9])({_PRINTED_DATE})\s*(?:to|-)\s*:?\s*({_PRINTED_DATE})(?![0-9])", re.IGNORECASE
)
_PRINTED_OPENING = re.compile(
    rf"^(?:opening balance|balance as on {_PRINTED_DATE})\s*:?\s*(.+)$", re.IGNORECASE
)
_ANY_ACCOUNT = re.compile(
    r"\b(?:a/c|acc(?:oun)?t)\.?\s*(?:number|num|no)\b\.?\s*[:-]*\s*([X*]*[0-9]{4,18})(?![0-9*])",
    re.IGNORECASE,
)
_ANY_CURRENCY = re.compile(r"\bcurrency\s*[:-]?\s*([A-Z]{3})\b", re.IGNORECASE)
MIN_ACCOUNT_DIGITS = 8
MIN_CHAINED_ROWS = 5
"""With no opening balance printed, at least this many rows must follow the first and all add up."""
MIN_ROWS_TO_BLAME_ONE = 30
"""From this many rows on, one place that does not add up is blamed on the paper, not on the reading."""
MAX_LABEL_WORDS = 5
_SUMMARY_LINE = re.compile(r"^(.+?) : (\S+)$")
_DIRECTION_BY_MARKER: dict[str, Literal["CR", "DR"]] = {"dr": "DR", "cr": "CR"}

DETAIL_UNREADABLE = "the file could not be read as a PDF with text"
DETAIL_NO_HEADER = "no table header of a known layout was found"
DETAIL_NOT_INR = "the statement is not in Indian rupees"
DETAIL_DATE_AMBIGUOUS = "the date order cannot be settled from the document"
DETAIL_NOT_ALL_BALANCE = "the rows of an unprofiled layout do not all pass the balance check"
DETAIL_FIGURES = "the figures of the statement do not add up in one place"
DETAIL_PICTURE = "a page is a picture (a scan or a photo), and pictures are not read"


IssueKind = Literal[
    "AMOUNT", "DATE", "BALANCE", "OPENING", "NARRATION", "REFERENCE", "LAYOUT", "CURRENCY"
]


@dataclass(frozen=True, slots=True)
class ParseIssue:
    """A value or line that was not used. Never carries document content."""

    code: str
    kind: IssueKind
    page: int
    line: int


@dataclass(frozen=True, slots=True)
class ParsedRow:
    page: int
    """Physical page where the row starts (1-based)."""
    ordinal: int
    """1-based position among the transaction rows that start on that page."""
    txn_date: date
    value_date: date | None
    direction: Literal["CR", "DR"]
    amount_paise: int
    balance_paise: int
    narration: str
    ref: str | None


@dataclass(frozen=True, slots=True)
class ParsedBankStatement:
    profile_id: str
    """The named profile's id, or `GENERIC` for the fallback."""
    page_count: int
    """Physical pages read."""
    account_masked: str | None
    holder_name: str | None
    """The account holder as the bank prints it, when a line above the table says so."""
    period_start: date | None
    period_end: date | None
    opening_paise: int | None
    """From the OPENING BALANCE row."""
    stated: StatedTotals | None
    """From the summary block or the closing row, whatever the document printed."""
    rows: tuple[ParsedRow, ...]
    issues: tuple[ParseIssue, ...]
    balance: BalanceReport
    info_rows: int
    """Zero-amount information rows that left the balance as it was; skipped, not transactions."""
    ignored_lines: int
    """Lines that were neither a row, a header, a footer, a marker nor the summary. Text not kept."""
    page_sequence: PageSequence | None = None
    """The printed page numbers do not match the pages ("Page 4 of 5" and no page 5); None when they do or when
    none is printed. Nothing is filled in or reordered: the pages stay as they are in the file."""


PageSequenceIssue = Literal["MISSING", "DUPLICATE_PAGE", "OUT_OF_ORDER"]


@dataclass(frozen=True, slots=True)
class PageSequence:
    issue: PageSequenceIssue
    printed_numbers: str
    """The numbers as printed, in the file's order, e.g. "1, 2, 3, 4 of 5"; around the problem when there are many."""
    pages: tuple[int, ...]
    """The physical pages (1-based) where the run of numbers goes wrong: one or two."""


@dataclass(frozen=True, slots=True)
class ParseFailure:
    code: str
    detail: str
    page: int | None = None
    """`E-ING-009` only: the page of the row where the figures stop adding up (1-based)."""
    row: int | None = None
    """`E-ING-009` only: that row's position among the transaction rows that start on its page (1-based)."""


@dataclass(frozen=True, slots=True)
class BankParseResult:
    statement: ParsedBankStatement | None
    failure: ParseFailure | None


def _failed(
    code: str, detail: str, page: int | None = None, row: int | None = None
) -> BankParseResult:
    return BankParseResult(None, ParseFailure(code, detail, page, row))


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


def _header_anchors(line: list[Word], profile: BankLayoutProfile) -> dict[str, _Anchor] | None:
    """The column anchors if `line` is a table header of `profile`, else None."""
    found: dict[str, _Anchor] = {}
    i = 0
    while i < len(line):
        for span in range(MAX_LABEL_WORDS, 0, -1):
            if i + span > len(line):
                continue
            key = _norm("".join(w.text for w in line[i : i + span]))
            role = next(
                (r for r in ROLES if r not in found and key in profile.synonyms.get(r, ())), None
            )
            if role is not None:
                found[role] = _Anchor(line[i].x0, line[i + span - 1].x1)
                i += span
                break
        else:
            i += 1
    has_amounts = {"debit", "credit"} <= found.keys() or "amount" in found
    if not ({"date", "narration", "balance"} <= found.keys() and has_amounts):
        return None
    return found


def _stacked(upper: list[Word], lower: list[Word]) -> list[Word] | None:
    """A header printed on two lines, read as one line: each word of the lower line joins the word of the upper line
    it sits under, the one its span overlaps most. With no overlap at all, the one word within `EDGE_TOLERANCE`. None
    when a lower word sits under no upper word, or equally under two: then the two lines are not one header, and
    nothing is guessed."""
    joined = {i: [w] for i, w in enumerate(upper)}
    for word in lower:
        overlap = [min(word.x1, top.x1) - max(word.x0, top.x0) for top in upper]
        best = max(overlap, default=0)
        if best > 0:
            above = [i for i, o in enumerate(overlap) if o == best]
        else:
            above = [
                i
                for i, top in enumerate(upper)
                if word.x0 <= top.x1 + EDGE_TOLERANCE and top.x0 - EDGE_TOLERANCE <= word.x1
            ]
        if len(above) != 1:
            return None
        joined[above[0]].append(word)
    return [
        Word(
            " ".join(w.text for w in parts),
            min(w.x0 for w in parts),
            max(w.x1 for w in parts),
            parts[0].top,
        )
        for parts in joined.values()
    ]


def _two_line_header(
    lines: list[list[Word]], index: int, profile: BankLayoutProfile
) -> dict[str, _Anchor] | None:
    """The anchors if `lines[index]` and the line after it are one header printed on two lines (0-based index)."""
    if index + 1 >= len(lines):
        return None
    merged = _stacked(lines[index], lines[index + 1])
    return None if merged is None else _header_anchors(merged, profile)


def _cells(line: list[Word], anchors: dict[str, _Anchor]) -> dict[str, str] | None:
    """Text per column, or None if some word belongs to no column."""
    claimed: dict[int, str] = {}
    by_right_edge = sorted(range(len(line)), key=lambda i: -line[i].x1)
    for role in sorted(
        (r for r in anchors if r in RIGHT_ALIGNED_ROLES), key=lambda r: -anchors[r].x1
    ):
        start = next(
            (
                i
                for i in by_right_edge
                if i not in claimed and abs(line[i].x1 - anchors[role].x1) <= EDGE_TOLERANCE
            ),
            None,
        )
        if start is None:
            continue
        claimed[start] = role
        left = line[start].x0
        grew = True
        while grew:  # words directly to the left of the cell belong to it
            grew = False
            for i in by_right_edge:
                if i not in claimed and left - CHAIN_GAP <= line[i].x1 <= left + CPT:
                    claimed[i] = role
                    left = min(left, line[i].x0)
                    grew = True
    starts = sorted(a.x0 for a in anchors.values())
    left_roles = sorted((anchors[r].x0, r) for r in anchors if r not in RIGHT_ALIGNED_ROLES)
    parts: dict[str, list[str]] = {}
    for i, word in enumerate(line):
        assigned = claimed.get(i)
        if assigned is None:
            for x0, candidate in reversed(left_roles):
                if word.x0 >= x0 - EDGE_TOLERANCE:
                    following = next((s for s in starts if s > x0), None)
                    if following is None or word.x0 < following - EDGE_TOLERANCE:
                        assigned = candidate
                    break
        if assigned is None:
            return None
        parts.setdefault(assigned, []).append(word.text)
    return {role: " ".join(texts) for role, texts in parts.items() if role not in UNUSED_ROLES}


# ---------------------------------------------------------------------------------------- scan


@dataclass(slots=True)
class _Scan:
    records: list[tuple[str, int, int, object]] = field(default_factory=list)
    """(kind, page, line, payload): kind is info, cells, summary_title or summary."""
    saw_header: bool = False
    ignored: int = 0
    pages: int = 0
    page_numbers: list[tuple[int, int, int | None]] = field(default_factory=list)
    """(physical page, printed number, printed total or None): the first footer read on each page, and only one whose
    numbers have at most `_PAGE_DIGITS` digits."""


def _scan(pages: tuple[PageWords, ...], profile: BankLayoutProfile) -> _Scan:
    scan = _Scan(pages=len(pages))
    footer = re.compile(profile.footer_pattern, re.IGNORECASE)
    anchors: dict[str, _Anchor] | None = None
    in_summary = False
    for page in pages:
        lines = _lines(page.words)
        before_header = any(_header_anchors(line, profile) for line in lines)
        # Only a page with no one-line header is read for a header on two lines, so every layout read before is read
        # exactly as before.
        two_lines = not before_header and any(
            _two_line_header(lines, i, profile) for i in range(len(lines))
        )
        before_header = before_header or two_lines
        skip = 0
        for index, line in enumerate(lines, start=1):
            if index == skip:
                continue  # the lower line of a two-line header
            text = _text(line)
            if footer.match(text):
                printed = _DIGITS.findall(text)  # the length is looked at before `int` reads it
                if all(len(n) <= _PAGE_DIGITS for n in printed) and all(
                    at != page.number for at, _, _ in scan.page_numbers
                ):  # a number printed at the top and the bottom of a page is that page once
                    numbers = [int(n) for n in printed]
                    scan.page_numbers.append(
                        (page.number, numbers[0], numbers[1] if len(numbers) > 1 else None)
                    )
                continue
            if before_header:
                found = (
                    _two_line_header(lines, index - 1, profile)
                    if two_lines
                    else _header_anchors(line, profile)
                )
                if found is None:
                    scan.records.append(("info", page.number, index, text))
                    continue
                anchors, scan.saw_header, before_header = found, True, False
                skip = index + 1 if two_lines else 0
                continue
            if anchors is None:
                scan.ignored += 1
            elif text == profile.summary_title:
                in_summary = True
                scan.records.append(("summary_title", page.number, index, text))
            elif in_summary:
                scan.records.append(("summary", page.number, index, text))
            else:
                cells = _cells(line, anchors)
                if cells is None:
                    scan.ignored += 1
                else:
                    scan.records.append(("cells", page.number, index, cells))
    return scan


# ---------------------------------------------------------------------------------------- build


@dataclass(slots=True)
class _OpenRow:
    page: int
    line: int
    ordinal: int
    txn_date: date
    value_date: date | None
    direction: Literal["CR", "DR"]
    amount_paise: int
    balance_paise: int
    narration: str
    ref: str | None


def _marker(cells: dict[str, str], profile: BankLayoutProfile) -> str | None:
    text = " ".join(cells.get("narration", "").split())
    for kind, pattern in (
        ("opening", profile.opening_pattern),
        ("closing", profile.closing_pattern),
        ("bf", profile.brought_forward_pattern),
        ("cf", profile.carried_forward_pattern),
    ):
        if re.match(pattern, text, re.IGNORECASE):
            return kind
    return None


def _masked(number: str) -> str | None:
    """`XXXXXXXX4321`: an account number is cut to its last four digits here and never leaves the reader whole."""
    if number.isascii() and number.isdigit() and len(number) < MIN_ACCOUNT_DIGITS:
        return None
    if not (number[-4:].isascii() and number[-4:].isdigit()):
        return None
    return "X" * max(len(number) - 4, 4) + number[-4:]


def _blank(text: str) -> bool:
    """What a bank prints in the empty one of its two amount columns."""
    if text.strip() == "-":
        return True
    amount = parse_amount(text)
    return amount.value is not None and amount.value.magnitude_paise == 0


class _Builder:
    def __init__(self, profile: BankLayoutProfile, date_format: str) -> None:
        self.profile = profile
        self.date_format = date_format
        self.rows: list[ParsedRow] = []
        self.issues: list[ParseIssue] = []
        self.ignored = 0
        self.info_rows = 0
        self.account: str | None = None
        self.holder: str | None = None
        self.accounts_differ = False
        self.period: tuple[date, date] | None = None
        self.currency_ok = True
        self.opening: int | None = None
        self.last_balance: int | None = None
        self.stated: dict[str, int] = {}
        self.open_row: _OpenRow | None = None
        self.open_row_dropped = False
        self.per_page: dict[int, int] = {}

    def issue(self, code: str, kind: IssueKind, page: int, line: int) -> None:
        self.issues.append(ParseIssue(code, kind, page, line))

    def header_info(self, text: str) -> None:
        account = _ACCOUNT.match(text)
        period = _PERIOD.match(text)
        if account:
            self.account = _masked(account.group(1)) or account.group(1)
            if account.group(2).upper() != "INR":
                self.currency_ok = False
        elif period:
            start = parse_date(period.group(1), self.date_format)
            end = parse_date(period.group(2), self.date_format)
            if start.value is not None and end.value is not None:
                self.period = (start.value, end.value)
        elif self.profile.is_generic and self._loose_info(text):
            return
        else:
            self.ignored += 1

    def _loose_info(self, text: str) -> bool:
        """An account number, a currency, an opening balance or a period in a bank's own words, above the table.
        One line may hold more than one of them."""
        used = False
        holder = _HOLDER.match(text.strip())
        if holder and self.holder is None:
            self.holder = " ".join(holder.group(1).split())
            used = True
        number = _ANY_ACCOUNT.search(text)
        if number and (masked := _masked(number.group(1))) is not None:
            used = True
            if self.account is None:
                self.account = masked
            elif self.account != masked:
                self.accounts_differ = True
        currency = _ANY_CURRENCY.search(text)
        if currency and currency.group(1).upper() != "INR":
            self.currency_ok = False
        opening = _PRINTED_OPENING.match(text)
        if opening and self.opening is None:
            amount = parse_amount(opening.group(1))
            if amount.value is not None:
                self.opening = self.last_balance = balance_paise(amount.value)
                used = True
        period = _ANY_PERIOD.search(text)
        if period and self.period is None:
            start, end = (self._date_in_same_order(period.group(i)) for i in (1, 2))
            if start is not None and end is not None and start <= end:
                self.period = (start, end)
                used = True
        return used

    def _date_in_same_order(self, text: str) -> date | None:
        """The period may be written in another style than the table, never in another order."""
        formats = [self.date_format, *(f for f in DATE_FORMATS if f[:2] == self.date_format[:2])]
        return next((d.value for f in formats if (d := parse_date(text, f)).ok), None)

    def flush(self) -> None:
        row, self.open_row = self.open_row, None
        if row is None:
            return
        narration = row.narration
        if len(narration) > MAX_NARRATION_CHARS:
            narration = narration[: MAX_NARRATION_CHARS - 1] + TRUNCATION_MARK
            self.issue(FIELD_INVALID_CODE, "NARRATION", row.page, row.line)
        ref = row.ref
        if ref is not None and len(ref) > MAX_REF_CHARS:
            ref = None  # the contract caps an instrument reference at 64 characters; never cut one short
            self.issue(FIELD_INVALID_CODE, "REFERENCE", row.page, row.line)
        self.rows.append(
            ParsedRow(
                page=row.page,
                ordinal=row.ordinal,
                txn_date=row.txn_date,
                value_date=row.value_date,
                direction=row.direction,
                amount_paise=row.amount_paise,
                balance_paise=row.balance_paise,
                narration=narration,
                ref=ref,
            )
        )

    def marker_row(self, kind: str, cells: dict[str, str], page: int, line: int) -> None:
        if kind in ("bf", "cf"):
            # Page bookkeeping, not data. It must NOT end the open row: a row split across a page
            # break prints its continuation after the C/F and B/F lines (spike S4, design B16).
            return
        self.flush()
        self.open_row_dropped = True  # an opening or closing line takes no continuation
        balance = parse_amount(cells.get("balance", ""))
        if balance.value is None:
            self.issue(balance.error_code or FIELD_INVALID_CODE, "BALANCE", page, line)
        elif kind == "opening":
            self.opening = balance_paise(balance.value)
            self.last_balance = self.opening
        else:
            self.stated["closing"] = balance_paise(balance.value)

    def _direction_and_amount(
        self, cells: dict[str, str]
    ) -> tuple[Literal["CR", "DR"], int] | tuple[None, str]:
        """(direction, paise) or (None, error code)."""
        if self.profile.is_generic and "debit" in cells and "credit" in cells:
            cells = {
                k: v for k, v in cells.items() if k not in ("debit", "credit") or not _blank(v)
            }
        if "debit" in cells or "credit" in cells:
            if ("debit" in cells) == ("credit" in cells):
                return None, FIELD_INVALID_CODE  # none or both: no single direction
            text = cells.get("debit") or cells.get("credit", "")
            direction: Literal["CR", "DR"] = "DR" if "debit" in cells else "CR"
        else:
            text = cells.get("amount", "")
            parsed = parse_amount(text)
            from_cell = _DIRECTION_BY_MARKER.get(_norm(cells.get("drcr", "")))
            from_text = (
                _DIRECTION_BY_MARKER.get(parsed.value.sign_marker.lower()) if parsed.value else None
            )
            chosen = from_cell or from_text
            if chosen is None:
                return None, FIELD_INVALID_CODE  # a Dr/Cr marker is required (design B11)
            direction = chosen
        amount = parse_amount(text)
        if amount.value is None:
            return None, amount.error_code or FIELD_INVALID_CODE
        return direction, amount.value.magnitude_paise

    def start_row(self, cells: dict[str, str], page: int, line: int) -> None:
        self.flush()
        self.open_row_dropped = True
        txn_date = parse_date(cells["date"], self.date_format)
        if txn_date.value is None:
            self.issue(txn_date.error_code or FIELD_INVALID_CODE, "DATE", page, line)
            return
        value_date = None
        if "value_date" in cells:
            parsed = parse_date(cells["value_date"], self.date_format)
            if parsed.value is None:
                self.issue(parsed.error_code or FIELD_INVALID_CODE, "DATE", page, line)
                return
            value_date = parsed.value
        balance = parse_amount(cells.get("balance", ""))
        if balance.value is None:
            self.issue(balance.error_code or FIELD_INVALID_CODE, "BALANCE", page, line)
            return
        direction, amount = self._direction_and_amount(cells)
        if direction is None:
            self.issue(str(amount), "AMOUNT", page, line)
            return
        assert isinstance(amount, int)
        printed_balance = balance_paise(balance.value)
        if amount == 0:
            if printed_balance == self.last_balance:
                self.info_rows += 1  # printed information, not a transaction
            else:
                self.issue(FIELD_INVALID_CODE, "AMOUNT", page, line)
            return
        self.open_row_dropped = False
        self.per_page[page] = self.per_page.get(page, 0) + 1
        self.last_balance = printed_balance
        self.open_row = _OpenRow(
            page=page,
            line=line,
            ordinal=self.per_page[page],
            txn_date=txn_date.value,
            value_date=value_date,
            direction=direction,
            amount_paise=amount,
            balance_paise=printed_balance,
            narration=cells.get("narration", ""),
            ref=cells.get("ref"),
        )

    def continuation(self, text: str) -> None:
        assert self.open_row is not None
        self.open_row.narration = f"{self.open_row.narration} {text}".strip()

    def summary_line(self, text: str) -> None:
        match = _SUMMARY_LINE.match(text)
        field_name = next(
            (f for label, f in self.profile.summary_labels if match and match.group(1) == label),
            None,
        )
        amount = parse_amount(match.group(2)) if match and field_name else None
        if amount is None or amount.value is None or field_name is None:
            self.ignored += 1
            return
        self.stated[field_name] = balance_paise(amount.value)


def _infer_date_format(scan: _Scan, profile: BankLayoutProfile) -> str | None:
    """The one format that reads every date in the document, else None (none fit, or more than one
    fits). The dates are the table's and the statement period's (design B3)."""
    texts: list[str] = []
    for kind, _page, _line, payload in scan.records:
        if kind == "cells" and isinstance(payload, dict) and _marker(payload, profile) is None:
            texts += [payload[k] for k in ("date", "value_date") if k in payload]
        elif kind == "info" and (period := _PERIOD.match(str(payload))):
            texts += [
                period.group(1),
                period.group(2),
            ]  # the printed period can settle the order too
    fits = [f for f in DATE_FORMATS if all(parse_date(t, f).ok for t in texts)]
    if not texts:
        return next(iter(DATE_FORMATS))
    return fits[0] if len(fits) == 1 else None


def _build(scan: _Scan, profile: BankLayoutProfile) -> BankParseResult:
    date_format = profile.date_format or _infer_date_format(scan, profile)
    if date_format is None:
        return _failed(AMBIGUOUS_CODE, DETAIL_DATE_AMBIGUOUS)
    builder = _Builder(profile, date_format)
    builder.ignored = scan.ignored
    for kind, page, line, payload in scan.records:
        if kind == "info":
            builder.header_info(str(payload))
        elif kind == "summary_title":
            builder.flush()
        elif kind == "summary":
            builder.summary_line(str(payload))
        else:
            cells = payload
            assert isinstance(cells, dict)
            marker = _marker(cells, profile)
            if marker is not None:
                builder.marker_row(marker, cells, page, line)
            elif "date" in cells:
                builder.start_row(cells, page, line)
            elif set(cells) == {"narration"} and builder.open_row is not None:
                builder.continuation(cells["narration"])
            elif set(cells) == {"narration"} and builder.open_row_dropped:
                continue  # the continuation of a dropped row is dropped with it
            else:
                builder.ignored += 1
    builder.flush()
    if not builder.currency_ok:
        return _failed(NON_INR_CODE, DETAIL_NOT_INR)

    stated = builder.stated
    totals = (
        StatedTotals(
            stated.get("opening"),
            stated.get("debits"),
            stated.get("credits"),
            stated.get("closing"),
        )
        if stated
        else None
    )
    rows = tuple(builder.rows)
    report = _check(builder.opening, rows, totals)
    if profile.is_generic and not _adds_up(report, builder.opening):
        turned = _check(builder.opening, rows[::-1], totals)
        if _adds_up(turned, builder.opening) or (
            _one_place_wrong(turned) and not _one_place_wrong(report)
        ):
            rows, report = rows[::-1], turned
    if profile.is_generic and rows and builder.opening is None:
        builder.issue(FIELD_INVALID_CODE, "OPENING", rows[0].page, 1)
    period = builder.period
    if period is None and profile.is_generic and rows:
        days = [r.txn_date for r in rows]
        period = (min(days), max(days))
    statement = ParsedBankStatement(
        profile_id=profile.profile_id,
        page_count=scan.pages,
        account_masked=None if builder.accounts_differ else builder.account,
        holder_name=builder.holder,
        period_start=period[0] if period else None,
        period_end=period[1] if period else None,
        opening_paise=builder.opening,
        stated=totals,
        rows=rows,
        issues=tuple(builder.issues),
        balance=report,
        info_rows=builder.info_rows,
        ignored_lines=builder.ignored,
        page_sequence=page_sequence(scan.page_numbers, pages=scan.pages),
    )
    unread = [i for i in statement.issues if i.kind != "OPENING"]
    if profile.is_generic and not (
        rows and not unread and (_adds_up(report, builder.opening) or _one_place_wrong(report))
    ):
        if rows and not unread and _figures_stop_in_one_place(report, rows):
            where = _where_figures_stop(report, rows)
            return _failed(FIGURES_CODE, DETAIL_FIGURES, *(where or (None, None)))
        return _failed(UNSUPPORTED_LAYOUT_CODE, DETAIL_NOT_ALL_BALANCE)
    return BankParseResult(statement, None)


def _check(
    opening: int | None, rows: tuple[ParsedRow, ...], totals: StatedTotals | None
) -> BalanceReport:
    return check_balances(
        opening, [BalanceRow(r.direction, r.amount_paise, r.balance_paise) for r in rows], totals
    )


def _adds_up(report: BalanceReport, opening: int | None) -> bool:
    """Every row passes. With no opening balance the first row has nothing to be checked against, so it is
    left out, but only when enough rows after it prove the reading."""
    if opening is not None:
        return report.clean
    rest = report.row_status[1:]
    return not report.breaks and len(rest) >= MIN_CHAINED_ROWS and all(s == "OK" for s in rest)


def _one_place_wrong(report: BalanceReport) -> bool:
    """A long statement where every row adds up but one place: the columns were read right, so the odd row is a fact
    about the paper (somebody changed a number), not a failure to read it. One changed amount breaks one row; one
    changed balance breaks its own row and the next. It is accepted WITH its breaks, and Intake reports each of them."""
    wrong = [i for i, status in enumerate(report.row_status) if status == "BREAK"]
    if len(report.row_status) < MIN_ROWS_TO_BLAME_ONE or not wrong or wrong[-1] - wrong[0] > 1:
        return False
    return all(b.kind == "ROW" for b in report.breaks)


def _figures_stop_in_one_place(report: BalanceReport, rows: tuple[ParsedRow, ...]) -> bool:
    """A long statement where every row adds up but one place, and a printed total, the opening or the closing balance
    disagrees as well: one row left out or one amount changed, the columns read right. It stays refused, but as
    figures that contradict each other (E-ING-009), not as a layout we cannot read. False when this is not one place:
    then the layout itself is in doubt (E-ING-004). Breaks in rows only are read with their breaks
    (`_one_place_wrong`)."""
    if len(report.row_status) < MIN_ROWS_TO_BLAME_ONE or len(rows) != len(report.row_status):
        return False
    wrong = [i for i, status in enumerate(report.row_status) if status == "BREAK"]
    if wrong and wrong[-1] - wrong[0] > 1:
        return False
    return any(b.kind != BreakKind.ROW for b in report.breaks)


def _where_figures_stop(
    report: BalanceReport, rows: tuple[ParsedRow, ...]
) -> tuple[int, int] | None:
    """(page, row) of the first row that breaks. With no row break, only a printed end that disagrees on its own points
    at its end: the opening at the first row, the closing at the last row printed (a row after it is what is missing).
    A total alone, or the opening and the closing both, point nowhere: the missing row may be before the first row or
    after the last, so no place is named rather than a wrong one."""
    wrong = [i for i, status in enumerate(report.row_status) if status == "BREAK"]
    if wrong:
        at = rows[wrong[0]]
        return at.page, at.ordinal
    kinds = {b.kind for b in report.breaks}
    opening, closing = BreakKind.OPENING in kinds, BreakKind.CLOSING in kinds
    if opening == closing:
        return None
    at = rows[0] if opening else rows[-1]
    return at.page, at.ordinal


_DIGITS = re.compile(r"[0-9]+")
_PAGE_DIGITS = 4
"""A page number with more digits is not judged: no statement has that many pages, and a reader must not fail on it."""
_SHOWN_PAGES = 12
"""Up to this many printed numbers are shown in full; more are shown around the pages where the run goes wrong."""


def page_sequence(
    printed: list[tuple[int, int, int | None]], *, pages: int | None = None
) -> PageSequence | None:
    """What the printed page numbers say about the file: a page there twice, pages out of order, or a page missing.
    `printed`: (physical page, printed number, printed total or None); `pages`: the pages of the file (by default the
    last one with a number).

    The numbers are compared with the physical pages, so a page that prints no number is never blamed:
    - missing before the first number only when that number is higher than its physical page;
    - missing between two numbers only when the number jumps by more than the physical page does;
    - missing at the end only when more pages are wanting up to the printed total than the file still has after the
      last numbered page.
    A number printed twice on one page counts once."""
    one: dict[int, tuple[int, int, int | None]] = {}
    for entry in printed:
        one.setdefault(entry[0], entry)
    if not one:
        return None
    physical = sorted(one)
    numbers = [one[p][1] for p in physical]
    total = max((t for _, _, t in one.values() if t is not None), default=None)
    pages = physical[-1] if pages is None else pages
    found: tuple[PageSequenceIssue, tuple[int, ...]] | None = None
    seen: dict[int, int] = {}
    for index, number in enumerate(numbers):
        if number in seen:
            found = ("DUPLICATE_PAGE", (seen[number], index))
            break
        seen[number] = index
    if found is None:
        back = next((i for i in range(1, len(numbers)) if numbers[i] < numbers[i - 1]), None)
        if back is not None:
            found = ("OUT_OF_ORDER", (back - 1, back))
    if found is None:
        steps = range(1, len(numbers))
        gap = next((i for i in steps if numbers[i] - numbers[i - 1] > physical[i] - physical[i - 1]), None)  # fmt: skip
        if numbers[0] > physical[0]:
            found = ("MISSING", (0,))
        elif gap is not None:
            found = ("MISSING", (gap - 1, gap))
        elif total is not None and total - numbers[-1] > pages - physical[-1]:
            found = ("MISSING", (len(numbers) - 1,))
    if found is None:
        return None
    issue, at = found
    return PageSequence(issue, _shown(numbers, at, total), tuple(physical[i] for i in at))


def _shown(numbers: list[int], at: tuple[int, ...], total: int | None) -> str:
    first, last = 0, len(numbers)
    if len(numbers) > _SHOWN_PAGES:
        first, last = max(0, at[0] - 2), min(len(numbers), at[-1] + 3)
    text = ", ".join(str(n) for n in numbers[first:last])
    text = ("... " if first > 0 else "") + text + (" ..." if last < len(numbers) else "")
    return text + (f" of {total}" if total is not None else "")


def parse_bank_statement(
    data: bytes,
    profile: BankLayoutProfile | None = None,
    *,
    max_pages: int = 300,
) -> BankParseResult:
    """Parse `data`. With no profile given, the known profiles are tried in order, then GENERIC.
    Returns a statement or a failure, never raises."""
    try:
        pages = extract_pages(data, max_pages=max_pages)
    except ExtractionError:
        return _failed(CRASH_CODE, DETAIL_UNREADABLE)
    except MemoryError:
        raise
    except Exception:  # pragma: no cover  (extract_pages converts everything it can)
        return _failed(CRASH_CODE, DETAIL_UNREADABLE)
    if any(page.picture for page in pages):
        # A page that is a picture is never read (no OCR: a wrongly read digit is worse than a refusal), and a
        # statement without it is not the statement: its rows would be missing and the balance would break there.
        return _failed(PICTURE_CODE, DETAIL_PICTURE)

    for candidate in [profile] if profile is not None else [*KNOWN_PROFILES, GENERIC]:
        scan = _scan(pages, candidate)
        if scan.saw_header:
            result = _build(scan, candidate)
            other_dates = (
                profile is None
                and not candidate.is_generic
                and result.statement is not None
                and not result.statement.rows
                and result.statement.opening_paise is None
                and bool(result.statement.issues)
                and all(i.kind == "DATE" for i in result.statement.issues)
            )
            if other_dates:
                continue  # the labels are the same but not one date is: another bank's layout
            return result
    return _failed(UNSUPPORTED_LAYOUT_CODE, DETAIL_NO_HEADER)
