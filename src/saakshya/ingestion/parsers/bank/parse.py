"""Parse one rendered bank statement PDF into printed rows, stated totals and balance breaks.

`parse_bank_statement` runs only in the child process. It never raises (except `MemoryError`, which
the child reports as E-ING-002) and never corrects a number: it reads what is printed, refuses what it
cannot read in exactly one way, and reports what does not add up (rule 4, design B1).

How a page is read (header-anchored, no stored coordinates, see `profile.py`):
1. words are grouped into lines by their top edge;
2. the header line (every required column label, in order) gives each column's anchor on that page;
3. a right-aligned column takes the words whose right edge is at its label's right edge, a left-aligned
   column the words from its label's left edge up to the next label;
4. a line with a date starts a row; a line with only narration text continues the row before it,
   joined with one space; the repeated header, the page footer and the summary block are not rows.

A value that is refused (E-ING-007, 008, 010) drops that row and records an issue (code, kind, page,
line; never content). The rest of the document is used, and because the dropped row is missing, the
next row breaks the running balance, so a drop can never pass silently.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Literal

from saakshya.contracts import ERROR_CATALOGUE
from saakshya.ingestion.normalize.amounts import AmountValue, balance_paise, parse_amount
from saakshya.ingestion.normalize.balance import (
    BalanceReport,
    BalanceRow,
    StatedTotals,
    check_balances,
)
from saakshya.ingestion.normalize.dates import parse_date
from saakshya.ingestion.parsers.bank.extract import (
    CPT,
    ExtractionError,
    Word,
    extract_pages,
)
from saakshya.ingestion.parsers.bank.profile import (
    SYNTHETIC_BANK_ONE,
    BankLayoutProfile,
    ColumnSpec,
)

CRASH_CODE: str = ERROR_CATALOGUE["E-ING-003"].code
UNSUPPORTED_LAYOUT_CODE: str = ERROR_CATALOGUE["E-ING-004"].code
NON_INR_CODE: str = ERROR_CATALOGUE["E-ING-007"].code
FIELD_INVALID_CODE: str = ERROR_CATALOGUE["E-ING-010"].code

MAX_NARRATION_CHARS = 512
TRUNCATION_MARK = "…"
LINE_TOLERANCE = 3 * CPT  # words whose tops differ by less than 3 pt are on one line
EDGE_TOLERANCE = 5 * CPT  # how far a word may sit from its column's anchor

_FOOTER = re.compile(r"^Page \d+ of \d+$")
_ACCOUNT = re.compile(r"^Account No : (\S+) Currency : (\S+)$")
_PERIOD = re.compile(r"^Statement Period : (\S+) to (\S+)$")
_SUMMARY_LINE = re.compile(r"^(.+?) : (\S+)$")


@dataclass(frozen=True, slots=True)
class ParseIssue:
    """A value or line that was not used. Never carries document content."""

    code: str
    kind: Literal["AMOUNT", "DATE", "BALANCE", "NARRATION", "LAYOUT", "CURRENCY"]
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
    account_masked: str | None
    period_start: date | None
    period_end: date | None
    opening_paise: int | None
    """From the dated OPENING BALANCE row."""
    stated: StatedTotals | None
    """From the summary block, if the document printed one."""
    rows: tuple[ParsedRow, ...]
    issues: tuple[ParseIssue, ...]
    balance: BalanceReport
    ignored_lines: int
    """Lines that were neither a row, a header, a footer nor the summary. Their text is not kept."""


@dataclass(frozen=True, slots=True)
class ParseFailure:
    code: str
    detail: str


@dataclass(frozen=True, slots=True)
class BankParseResult:
    statement: ParsedBankStatement | None
    failure: ParseFailure | None


DETAIL_UNREADABLE = "the file could not be read as a PDF with text"
DETAIL_NO_HEADER = "no table header of the expected layout was found"
DETAIL_NOT_INR = "the statement is not in Indian rupees"


def _failed(code: str, detail: str) -> BankParseResult:
    return BankParseResult(None, ParseFailure(code, detail))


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


@dataclass(frozen=True, slots=True)
class _Anchor:
    x0: int
    x1: int


def _header_anchors(line: list[Word], profile: BankLayoutProfile) -> dict[str, _Anchor] | None:
    """The column anchors if `line` is the table header, else None."""
    texts = [w.text.lower() for w in line]
    found: dict[str, _Anchor] = {}
    start = 0
    for column in profile.columns:
        labels = [label.lower() for label in column.labels]
        position = next(
            (
                i
                for i in range(start, len(texts) - len(labels) + 1)
                if texts[i : i + len(labels)] == labels
            ),
            None,
        )
        if position is None:
            if column.required:
                return None
            continue
        found[column.role] = _Anchor(line[position].x0, line[position + len(labels) - 1].x1)
        start = position + len(labels)
    return found


def _role_of(word: Word, anchors: dict[str, _Anchor], profile: BankLayoutProfile) -> str | None:
    specs = {c.role: c for c in profile.columns if c.role in anchors}
    for role, spec in specs.items():
        if spec.align == "RIGHT" and abs(word.x1 - anchors[role].x1) <= EDGE_TOLERANCE:
            return role
    left: list[tuple[int, str]] = sorted(
        (anchors[role].x0, role) for role, spec in specs.items() if spec.align == "LEFT"
    )
    all_starts = sorted(a.x0 for a in anchors.values())
    for x0, role in reversed(left):
        if word.x0 >= x0 - EDGE_TOLERANCE:
            following = next((s for s in all_starts if s > x0), None)
            if following is None or word.x0 < following - EDGE_TOLERANCE:
                return role
            return None
    return None


def _cells(
    line: list[Word], anchors: dict[str, _Anchor], profile: BankLayoutProfile
) -> dict[str, str] | None:
    """Text per column, or None if some word belongs to no column."""
    parts: dict[str, list[str]] = {}
    for word in line:
        role = _role_of(word, anchors, profile)
        if role is None:
            return None
        parts.setdefault(role, []).append(word.text)
    return {role: " ".join(texts) for role, texts in parts.items()}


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


class _Builder:
    def __init__(self, profile: BankLayoutProfile) -> None:
        self.profile = profile
        self.rows: list[ParsedRow] = []
        self.issues: list[ParseIssue] = []
        self.ignored = 0
        self.account: str | None = None
        self.period: tuple[date, date] | None = None
        self.currency_ok = True
        self.opening: int | None = None
        self.stated: dict[str, int] = {}
        self.open_row: _OpenRow | None = None
        self.open_row_dropped = False
        self.per_page: dict[int, int] = {}

    # -- header information (before the table) --------------------------------------------------
    def header_info(self, text: str) -> bool:
        account = _ACCOUNT.match(text)
        if account:
            self.account = account.group(1)
            if account.group(2).upper() != "INR":
                self.currency_ok = False
            return True
        period = _PERIOD.match(text)
        if period:
            start = parse_date(period.group(1), self.profile.date_format)
            end = parse_date(period.group(2), self.profile.date_format)
            if start.value is not None and end.value is not None:
                self.period = (start.value, end.value)
            return True
        return False

    # -- rows -----------------------------------------------------------------------------------
    def flush(self) -> None:
        row, self.open_row = self.open_row, None
        if row is None:
            return
        narration = row.narration
        if len(narration) > MAX_NARRATION_CHARS:
            narration = narration[: MAX_NARRATION_CHARS - 1] + TRUNCATION_MARK
            self.issue(FIELD_INVALID_CODE, "NARRATION", row.page, row.line)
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
                ref=row.ref,
            )
        )

    def issue(self, code: str, kind: str, page: int, line: int) -> None:
        self.issues.append(ParseIssue(code, kind, page, line))  # type: ignore[arg-type]

    def start_row(self, cells: dict[str, str], page: int, line: int) -> None:
        self.flush()
        self.open_row = None
        self.open_row_dropped = False
        profile = self.profile
        txn_date = parse_date(cells["date"], profile.date_format)
        if txn_date.value is None:
            self.issue(txn_date.error_code or FIELD_INVALID_CODE, "DATE", page, line)
            self.open_row_dropped = True
            return
        if cells.get("narration") == profile.opening_label:
            balance = parse_amount(cells.get("balance", ""))
            if balance.value is None:
                self.issue(balance.error_code or FIELD_INVALID_CODE, "BALANCE", page, line)
            else:
                self.opening = balance_paise(balance.value)
            self.open_row_dropped = (
                True  # the opening row is not a transaction, and takes no continuation
            )
            return
        debit, credit = cells.get("debit"), cells.get("credit")
        if (debit is None) == (credit is None):
            self.issue(
                FIELD_INVALID_CODE, "AMOUNT", page, line
            )  # none or both: no single direction
            self.open_row_dropped = True
            return
        direction: Literal["CR", "DR"] = "DR" if debit is not None else "CR"
        amount = parse_amount(debit if debit is not None else credit or "")
        balance = parse_amount(cells.get("balance", ""))
        value_date = None
        if "value_date" in cells:
            parsed = parse_date(cells["value_date"], profile.date_format)
            if parsed.value is None:
                self.issue(parsed.error_code or FIELD_INVALID_CODE, "DATE", page, line)
                self.open_row_dropped = True
                return
            value_date = parsed.value
        bad = next((r for r in (amount, balance) if r.value is None), None)
        if bad is not None:
            kind = "AMOUNT" if amount.value is None else "BALANCE"
            self.issue(bad.error_code or FIELD_INVALID_CODE, kind, page, line)
            self.open_row_dropped = True
            return
        assert amount.value is not None and balance.value is not None
        if amount.value.magnitude_paise == 0:
            self.issue(FIELD_INVALID_CODE, "AMOUNT", page, line)  # a transaction has an amount
            self.open_row_dropped = True
            return
        self.per_page[page] = self.per_page.get(page, 0) + 1
        self.open_row = _OpenRow(
            page=page,
            line=line,
            ordinal=self.per_page[page],
            txn_date=txn_date.value,
            value_date=value_date,
            direction=direction,
            amount_paise=amount.value.magnitude_paise,
            balance_paise=balance_paise(balance.value),
            narration=cells.get("narration", ""),
            ref=cells.get("ref"),
        )

    def continuation(self, text: str) -> None:
        """Append a wrapped narration line to the open row (the caller checks there is one)."""
        assert self.open_row is not None
        self.open_row.narration = f"{self.open_row.narration} {text}".strip()

    # -- summary block ----------------------------------------------------------------------------
    def summary_line(self, text: str) -> None:
        match = _SUMMARY_LINE.match(text)
        field = next(
            (f for label, f in self.profile.summary_labels if match and match.group(1) == label),
            None,
        )
        if match is None or field is None:
            self.ignored += 1
            return
        amount = parse_amount(match.group(2))
        if amount.value is None:
            self.ignored += 1
            return
        self.stated[field] = balance_paise(amount.value)


def parse_bank_statement(
    data: bytes,
    profile: BankLayoutProfile = SYNTHETIC_BANK_ONE,
    *,
    max_pages: int = 300,
) -> BankParseResult:
    """Parse `data`. Returns a statement or a failure, never raises."""
    try:
        pages = extract_pages(data, max_pages=max_pages)
    except ExtractionError:
        return _failed(CRASH_CODE, DETAIL_UNREADABLE)
    except MemoryError:
        raise
    except Exception:  # pragma: no cover  (extract_pages converts everything it can)
        return _failed(CRASH_CODE, DETAIL_UNREADABLE)

    builder = _Builder(profile)
    saw_header = False
    in_summary = False
    for page in pages:
        anchors: dict[str, _Anchor] | None = None
        for index, line in enumerate(_lines(page.words), start=1):
            text = _text(line)
            if not in_summary and anchors is None:
                found = _header_anchors(line, profile)
                if found is not None:
                    anchors, saw_header = found, True
                elif not builder.header_info(text):
                    builder.ignored += 1
                continue
            if _FOOTER.match(text):
                continue
            if text == profile.summary_title:
                builder.flush()
                in_summary = True
                continue
            if in_summary:
                builder.summary_line(text)
                continue
            assert anchors is not None  # set above on this page, or we are in the summary
            cells = _cells(line, anchors, profile)
            if cells is None:
                builder.ignored += 1
                continue
            if "date" in cells:
                builder.start_row(cells, page.number, index)
            elif set(cells) == {"narration"} and (builder.open_row is not None):
                builder.continuation(cells["narration"])
            elif builder.open_row_dropped and set(cells) == {"narration"}:
                continue  # the continuation of a row that was dropped is dropped with it
            else:
                builder.ignored += 1
    builder.flush()

    if not saw_header:
        return _failed(UNSUPPORTED_LAYOUT_CODE, DETAIL_NO_HEADER)
    if not builder.currency_ok:
        return _failed(NON_INR_CODE, DETAIL_NOT_INR)

    rows = tuple(builder.rows)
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
    report = check_balances(
        builder.opening,
        [BalanceRow(r.direction, r.amount_paise, r.balance_paise) for r in rows],
        totals,
    )
    return BankParseResult(
        ParsedBankStatement(
            profile_id=profile.profile_id,
            account_masked=builder.account,
            period_start=builder.period[0] if builder.period else None,
            period_end=builder.period[1] if builder.period else None,
            opening_paise=builder.opening,
            stated=totals,
            rows=rows,
            issues=tuple(builder.issues),
            balance=report,
            ignored_lines=builder.ignored,
        ),
        None,
    )


__all__ = [
    "AmountValue",
    "BankParseResult",
    "ColumnSpec",
    "ParseFailure",
    "ParseIssue",
    "ParsedBankStatement",
    "ParsedRow",
    "parse_bank_statement",
]
