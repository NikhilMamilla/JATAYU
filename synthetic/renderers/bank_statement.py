"""Render a canonical `BankStatement` (Nikhil's generator) as a PDF in one synthetic bank layout.

Owner: Hansika. Status: W2-HK-03, built Mon 7 Dec 2026. Test tool, not production code: it makes the PDFs
that the Week 2 bank parser is tested against, with known ground truth.

The one layout is "SYNTHETIC BANK ONE": ruled table, two amount columns (withdrawal and deposit),
Indian digit grouping, dd/mm/yyyy dates, running balance, a header repeated on every page, a summary
block at the end and "Page x of y". It is ported from spike S4's layout L1, with whole-point sizes
(8 pt text, 1 pt rules) because `synthetic/` allows no `float` (tests/synthetic/test_no_float.py). Claim, always: this is a
layout we render ourselves; nothing here says anything about real bank formats.

Rules:
- Synthetic data only. The account number printed is `XXXXXXXX` plus four digits derived from the
  statement's `account_no_hash`; it is never a real number.
- Deterministic: the same statement and variant give the same bytes (reportlab `invariant=1`, built-in
  fonts, no clock, no random).
- Money formatting here (`inr`) is written independently of the parser on purpose. If the parser shared
  this code, a bug in one would hide a bug in the other.
- The summary block always prints the original totals and closing balance. Variants. CLEAN prints every row as it is. TAMPERED prints a different amount on one row while
  leaving every balance as it was (the running balance then breaks at that row). DELETED leaves one
  row out while leaving every balance as it was (the break shows on the next row). HIDDEN_TEXT is CLEAN
  plus one line of white text on page 1, for scenario C: it extracts as text but cannot be seen.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

from saakshya.contracts.parsed import BankStatement
from saakshya.contracts.transactions import Transaction

BANK_LABEL = "SYNTHETIC BANK ONE"
LAYOUT_NAME = "L1 ruled, two amount columns"
DATE_FORMAT = "%d/%m/%Y"

PAGE_W, PAGE_H = 595, 842
FONT, BOLD, SIZE, PITCH = "Helvetica", "Helvetica-Bold", 8, 11
LEFT, RIGHT = 24, 571

# role, header label, x0, x1
COLUMNS: tuple[tuple[str, str, int, int], ...] = (
    ("date", "Date", 24, 74),
    ("narration", "Narration", 74, 234),
    ("ref", "Chq./Ref.No.", 234, 304),
    ("value_date", "Value Dt", 304, 354),
    ("debit", "Withdrawal Amt.", 354, 424),
    ("credit", "Deposit Amt.", 424, 494),
    ("balance", "Closing Balance", 494, 571),
)
RIGHT_ALIGNED = {"debit", "credit", "balance"}
NARRATION_WIDTH = 234 - 74 - 6
WHITE = (1, 1, 1)
DEFAULT_TAMPER_DELTA_PAISE = 1_000_000  # Rs 10,000


class Variant(StrEnum):
    CLEAN = "CLEAN"
    TAMPERED = "TAMPERED"
    DELETED = "DELETED"
    HIDDEN_TEXT = "HIDDEN_TEXT"


@dataclass(frozen=True, slots=True)
class PrintedRow:
    """What was printed for one transaction: the ground truth a parser is compared with."""

    seq: int
    date_text: str
    narration: str
    debit_text: str
    credit_text: str
    balance_text: str


@dataclass(frozen=True, slots=True)
class Rendered:
    pdf: bytes
    variant: Variant
    printed: tuple[PrintedRow, ...]
    """One entry per printed transaction row, in print order."""
    account_masked: str
    changed_seq: int | None
    """TAMPERED: the `seq` whose printed amount is wrong. DELETED: the `seq` that is missing."""
    hidden_text: str | None
    pages: int


def inr(paise: int) -> str:
    """Indian digit grouping with integer arithmetic only: 123456789 -> '12,34,567.89'."""
    negative = paise < 0
    rupees, rest = divmod(abs(paise), 100)
    digits = str(rupees)
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        groups: list[str] = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        groups.insert(0, head)  # one or two digits are always left
        digits = ",".join([*groups, tail])
    return f"{'-' if negative else ''}{digits}.{rest:02d}"


def masked_account(statement: BankStatement) -> str:
    """`XXXXXXXX` plus four digits derived from the statement's hash. Never a real number."""
    return f"XXXXXXXX{int(statement.account_no_hash[:8], 16) % 10000:04d}"


def wrap(text: str, width: int) -> list[str]:
    """Greedy wrap at spaces; a single word wider than the column is hard-broken."""
    if not text:
        return [""]
    lines: list[str] = []
    current = ""
    for word in text.split(" "):
        candidate = f"{current} {word}" if current else word
        if stringWidth(candidate, FONT, SIZE) <= width:
            current = candidate
            continue
        if current:
            lines.append(current)
        current = word
        while stringWidth(current, FONT, SIZE) > width:
            cut = len(current)
            while stringWidth(current[:cut], FONT, SIZE) > width:
                cut -= 1
            lines.append(current[:cut])
            current = current[cut:]
    lines.append(current)
    return lines


# a print line: (kind, cells by column role, balance carried after it or None)
_Line = tuple[str, dict[str, str], int | None]


def _rows_to_print(
    statement: BankStatement, variant: Variant, row: int, delta_paise: int
) -> tuple[list[Transaction], dict[int, int], int | None]:
    """(rows in print order, printed amount override by seq, the changed seq)."""
    rows = list(statement.transactions)
    if variant in (Variant.TAMPERED, Variant.DELETED) and not 0 <= row < len(rows):
        raise ValueError("row is outside the statement")
    if variant is Variant.TAMPERED:
        victim = rows[row]
        return rows, {victim.seq: victim.amount_paise + delta_paise}, victim.seq
    if variant is Variant.DELETED:
        victim = rows.pop(row)
        return rows, {}, victim.seq
    return rows, {}, None


def render_bank_statement(
    statement: BankStatement,
    variant: Variant = Variant.CLEAN,
    *,
    row: int = 0,
    tamper_delta_paise: int = DEFAULT_TAMPER_DELTA_PAISE,
    hidden_text: str | None = None,
    column_shift: int = 0,
) -> Rendered:
    """Render `statement`. `row` (0-based position in the statement) picks the victim of TAMPERED or
    DELETED; `hidden_text` is required for HIDDEN_TEXT and refused for the others; `column_shift` moves
    every table column sideways by that many points (the S4 shifted-columns variants)."""
    if (variant is Variant.HIDDEN_TEXT) != (hidden_text is not None):
        raise ValueError("hidden_text is required for HIDDEN_TEXT and only then")
    if statement.opening_balance_paise is None:
        raise ValueError("the statement has no opening balance to print")
    rows, amount_override, changed = _rows_to_print(statement, variant, row, tamper_delta_paise)
    opening = statement.opening_balance_paise
    account = masked_account(statement)

    lines: list[_Line] = [
        (
            "marker",
            {
                "date": statement.period_start.strftime(DATE_FORMAT),
                "narration": "OPENING BALANCE",
                "balance": inr(opening),
            },
            opening,
        )
    ]
    printed: list[PrintedRow] = []
    for txn in rows:
        if txn.balance_after_paise is None:
            raise ValueError("every transaction needs balance_after_paise to be printed")
        amount = amount_override.get(txn.seq, txn.amount_paise)
        wrapped = wrap(txn.narration, NARRATION_WIDTH)
        cells = {
            "date": txn.txn_date.strftime(DATE_FORMAT),
            "narration": wrapped[0],
            "balance": inr(txn.balance_after_paise),
            ("debit" if txn.direction == "DR" else "credit"): inr(amount),
        }
        if txn.value_date is not None:
            cells["value_date"] = txn.value_date.strftime(DATE_FORMAT)
        if txn.instrument_ref:
            cells["ref"] = txn.instrument_ref
        lines.append(("first", cells, txn.balance_after_paise))
        lines.extend(("cont", {"narration": part}, None) for part in wrapped[1:])
        printed.append(
            PrintedRow(
                seq=txn.seq,
                date_text=cells["date"],
                narration=txn.narration,
                debit_text=cells.get("debit", ""),
                credit_text=cells.get("credit", ""),
                balance_text=cells["balance"],
            )
        )
    # The summary block prints the ORIGINAL totals and closing balance, as a real bank's would: a
    # tampered or deleted row then disagrees with it (a deleted last row shows only here).
    original = statement.transactions
    original_debits = sum(t.amount_paise for t in original if t.direction == "DR")
    original_credits = sum(t.amount_paise for t in original if t.direction == "CR")
    original_closing = (
        statement.closing_balance_paise
        if statement.closing_balance_paise is not None
        else (original[-1].balance_after_paise if original else opening)
    )
    lines += [("blank", {}, None), ("blank", {}, None)]
    for text in (
        "STATEMENT SUMMARY",
        f"Opening Balance : {inr(opening)}",
        f"Total Debits : {inr(original_debits)}",
        f"Total Credits : {inr(original_credits)}",
        f"Closing Balance : {inr(original_closing or 0)}",
    ):
        lines.append(("summary", {"text": text}, None))

    pages = _paginate(lines)
    pdf = _draw(
        statement,
        account,
        pages,
        hidden_text if variant is Variant.HIDDEN_TEXT else None,
        column_shift,
    )
    return Rendered(
        pdf=pdf,
        variant=variant,
        printed=tuple(printed),
        account_masked=account,
        changed_seq=changed,
        hidden_text=hidden_text,
        pages=len(pages),
    )


def _capacity() -> int:
    top = (PAGE_H - 76) - PITCH  # the header is repeated on every page
    return int((top - 48) // PITCH) + 1


def _paginate(lines: list[_Line]) -> list[list[_Line]]:
    size = _capacity()
    return [lines[i : i + size] for i in range(0, len(lines), size)]


def _draw(
    statement: BankStatement,
    account: str,
    pages: list[list[_Line]],
    hidden_text: str | None,
    shift: int,
) -> bytes:
    import io

    columns = tuple((role, label, x0 + shift, x1 + shift) for role, label, x0, x1 in COLUMNS)
    left, right = LEFT + shift, RIGHT + shift

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(PAGE_W, PAGE_H), invariant=1)
    total = len(pages)
    for number, page in enumerate(pages):
        pdf.setFont(BOLD, 11)
        pdf.drawString(LEFT, PAGE_H - 30, f"{BANK_LABEL} - STATEMENT OF ACCOUNT (SYNTHETIC)")
        pdf.setFont(FONT, SIZE)
        pdf.drawString(LEFT, PAGE_H - 44, f"Account No : {account}   Currency : INR")
        pdf.drawString(
            LEFT,
            PAGE_H - 56,
            f"Statement Period : {_d(statement.period_start)} to {_d(statement.period_end)}",
        )
        if hidden_text is not None and number == 0:
            pdf.setFillColorRGB(*WHITE)
            pdf.drawString(LEFT, 36, hidden_text)  # white on white: extractable, not visible
            pdf.setFillColorRGB(0, 0, 0)
        y = PAGE_H - 76
        pdf.setFont(BOLD, SIZE)
        for role, label, x0, x1 in columns:
            if role in RIGHT_ALIGNED:
                pdf.drawRightString(x1 - 3, y, label)
            else:
                pdf.drawString(x0 + 3, y, label)
        pdf.setFont(FONT, SIZE)
        rules = [y + PITCH - 2, y - 4]
        for index, (kind, cells, _) in enumerate(page):
            y -= PITCH
            if kind == "summary":
                pdf.drawString(columns[1][2] + 3, y, cells["text"])
                continue
            for role, _label, x0, x1 in columns:
                text = cells.get(role)
                if not text:
                    continue
                if role in RIGHT_ALIGNED:
                    pdf.drawRightString(x1 - 3, y, text)
                else:
                    pdf.drawString(x0 + 3, y, text)
            following = page[index + 1][0] if index + 1 < len(page) else None
            if kind in ("first", "marker", "cont") and following != "cont":
                rules.append(y - 4)
        pdf.setLineWidth(1)
        for rule_y in rules:
            pdf.line(left, rule_y, right, rule_y)
        for x in [c[2] for c in columns] + [right]:
            pdf.line(x, rules[0], x, rules[-1])
        pdf.drawCentredString(PAGE_W // 2, 24, f"Page {number + 1} of {total}")
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def _d(value: date) -> str:
    return value.strftime(DATE_FORMAT)
