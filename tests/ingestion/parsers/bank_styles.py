"""Bank statement PDFs in the column styles Indian banks commonly print. TEST INPUT, synthetic data only.

The styles follow what is publicly known about how statements look: which columns, in which order, how a date and a
balance are written. They are drawn here by us. No real statement was used or seen, so passing these tests means the
reader copes with the STYLE, not that it was checked on a real bank's file.
"""

from __future__ import annotations

import io
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta

from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen.canvas import Canvas

OPENING = 2_50_000_00
ACCOUNT = "000000004321"


@dataclass(frozen=True)
class Txn:
    day: date
    text: str
    ref: str
    paise: int  # + in, - out


def transactions(n: int = 40) -> list[Txn]:
    """`n` rows over several months, money in and out, with narrations like the ones banks print."""
    out: list[Txn] = []
    day = date(2025, 4, 3)
    names = ["MERIDIAN STORES", "KAVYA AGENCIES", "NORTHLINE TRADERS", "SUNRISE MILLS"]
    for i in range(n):
        name = names[i % 4]
        if i % 3 == 0:
            text, paise = f"NEFT CR-SYNB0000{i:03d}-{name}-INV {1000 + i}", 48_000_00 + i * 1_37_50
        elif i % 3 == 1:
            text, paise = f"UPI/DR/5123{i:08d}/{name}/PAYMENT", -(12_500_00 + i * 75_25)
        else:
            text, paise = f"IMPS-{name}-RENT AND SUPPLIES", -(9_999_00 + i * 10)
        out.append(Txn(day, text, f"{700000 + i}", paise))
        day += timedelta(days=5)
    return out


def inr(paise: int) -> str:
    rupees, rest = divmod(abs(paise), 100)
    text = str(rupees)
    head, tail = text[:-3], text[-3:]
    parts: list[str] = []
    while head:
        parts.insert(0, head[-2:])
        head = head[:-2]
    return ",".join([*parts, tail]) + f".{rest:02d}"


@dataclass(frozen=True)
class Style:
    name: str
    columns: tuple[tuple[str, str, int], ...]
    """(role, label, x): the left edge of a left-aligned column, the right edge of a right-aligned one."""
    date_text: Callable[[date], str]
    before: tuple[str, ...] = ()
    opening_row: bool = False
    after: tuple[str, ...] = ()
    empty: str = ""
    balance_suffix: str = ""
    second_header: tuple[tuple[int, str], ...] = ()
    header_below: tuple[tuple[str, str], ...] = ()
    """(role, text): the second line of a header printed on two lines, under that column's own label."""
    newest_first: bool = False
    wrap: int = 34
    right: frozenset[str] = field(default=frozenset({"debit", "credit", "amount", "balance"}))


def render(
    style: Style,
    rows: list[Txn],
    *,
    change: Callable[[int, dict[str, str]], None] | None = None,
    opening: int = OPENING,
    font: str = "Helvetica",
) -> bytes:
    """Draw `rows`. `change(row number, cells)` may alter what is printed, to test a tampered file."""
    buffer = io.BytesIO()
    page = landscape(A4)
    pdf = Canvas(buffer, pagesize=page, invariant=1)
    size = 7.5
    y = page[1] - 40

    def put(x: float, text: str, right: bool = False) -> None:
        pdf.setFont(font, size)
        (pdf.drawRightString if right else pdf.drawString)(x, y, text)

    def header() -> None:
        nonlocal y
        for role, label, x in style.columns:
            put(x, label, role in style.right)
        y -= 11
        if style.header_below:
            for role, label in style.header_below:
                x = next(x for r, _l, x in style.columns if r == role)
                put(x, label, role in style.right)
            y -= 11
        if style.second_header:
            for x, label in style.second_header:
                put(x, label, True)
            y -= 11

    for line in style.before:
        put(40, line)
        y -= 12
    y -= 6
    header()
    if style.opening_row:
        for role, _label, x in style.columns:
            if role == "narration":
                put(x, "OPENING BALANCE")
            elif role == "balance":
                put(x, inr(opening) + style.balance_suffix, True)
        y -= 11
    balance = opening
    lines: list[tuple[Txn, int]] = []
    for row in rows:
        balance += row.paise
        lines.append((row, balance))
    if style.newest_first:
        lines.reverse()
    for number, (row, after) in enumerate(lines, start=1):
        chunks = [row.text[i : i + style.wrap] for i in range(0, len(row.text), style.wrap)]
        if y - 11 * len(chunks) < 40:
            pdf.showPage()
            y = page[1] - 40
            header()
        cells = {
            "sno": str(number),
            "date": style.date_text(row.day),
            "value_date": style.date_text(row.day),
            "narration": chunks[0],
            "ref": row.ref,
            "debit": inr(row.paise) if row.paise < 0 else style.empty,
            "credit": inr(row.paise) if row.paise > 0 else style.empty,
            "amount": inr(row.paise),
            "drcr": "CR" if row.paise > 0 else "DR",
            "balance": inr(after) + style.balance_suffix,
            "branch": "4021",
        }
        if change is not None:
            change(number, cells)
        for role, _label, x in style.columns:
            if cells[role]:
                put(x, cells[role], role in style.right)
        y -= 11
        x_text = next(x for role, _l, x in style.columns if role == "narration")
        for chunk in chunks[1:]:
            put(x_text, chunk)
            y -= 11
    y -= 8
    for line in style.after:
        put(40, line)
        y -= 12
    pdf.save()
    return buffer.getvalue()


STYLES: tuple[Style, ...] = (
    Style(  # like SBI: two dates in words, reference and cheque number in one column
        name="dates-in-words",
        columns=(
            ("date", "Txn Date", 40),
            ("value_date", "Value Date", 105),
            ("narration", "Description", 170),
            ("ref", "Ref No./Cheque No.", 360),
            ("debit", "Debit", 560),
            ("credit", "Credit", 660),
            ("balance", "Balance", 780),
        ),
        date_text=lambda d: f"{d.day} {d:%b} {d.year}",
        before=(
            f"Account Number : {ACCOUNT}",
            "Account Statement from 1 Apr 2025 to 31 Oct 2025",
            "Balance as on 1 Apr 2025 : 2,50,000.00",
        ),
    ),
    Style(  # like HDFC Bank: two-digit years, value date after the reference, totals only at the end
        name="short-years",
        columns=(
            ("date", "Date", 40),
            ("narration", "Narration", 90),
            ("ref", "Chq./Ref.No.", 300),
            ("value_date", "Value Dt", 400),
            ("debit", "Withdrawal Amt.", 560),
            ("credit", "Deposit Amt.", 660),
            ("balance", "Closing Balance", 780),
        ),
        date_text=lambda d: f"{d:%d/%m/%y}",
        before=(f"Account No : {ACCOUNT} OTHER", "Statement From : 01/04/2025 To : 31/10/2025"),
    ),
    Style(  # like ICICI Bank: a serial number, long labels, a unit under the label, 0.00 in the empty column
        name="serial-and-units",
        columns=(
            ("sno", "S No.", 40),
            ("value_date", "Value Date", 75),
            ("date", "Transaction Date", 140),
            ("ref", "Cheque Number", 230),
            ("narration", "Transaction Remarks", 310),
            ("debit", "Withdrawal Amount", 590),
            ("credit", "Deposit Amount", 685),
            ("balance", "Balance", 780),
        ),
        second_header=((590, "(INR )"), (685, "(INR )"), (780, "(INR )")),
        date_text=lambda d: f"{d:%d/%m/%Y}",
        empty="0.00",
        before=(
            f"Account Number {ACCOUNT} ( INR )",
            "Transaction Date from 01/04/2025 to 31/10/2025",
        ),
    ),
    Style(  # like Axis Bank: an opening row and a branch column at the end
        name="branch-column",
        columns=(
            ("date", "Tran Date", 40),
            ("ref", "Chq No", 105),
            ("narration", "Particulars", 170),
            ("debit", "Debit", 520),
            ("credit", "Credit", 610),
            ("balance", "Balance", 710),
            ("branch", "Init. Br", 740),
        ),
        date_text=lambda d: f"{d:%d-%m-%Y}",
        opening_row=True,
        before=(
            f"Statement of Account No - {ACCOUNT} for the period (From : 01-04-2025 To : 31-10-2025)",
        ),
    ),
    Style(  # like Kotak Mahindra Bank: the balance says (Cr), the labels say (Dr) and (Cr)
        name="balance-with-marker",
        columns=(
            ("date", "Date", 40),
            ("narration", "Narration", 110),
            ("ref", "Chq/Ref No", 330),
            ("debit", "Withdrawal (Dr)", 560),
            ("credit", "Deposit (Cr)", 660),
            ("balance", "Balance", 780),
        ),
        date_text=lambda d: f"{d:%d-%m-%Y}",
        balance_suffix="(Cr)",
        before=("Period : 01-04-2025 To 31-10-2025", f"Account No. {ACCOUNT}"),
    ),
    Style(  # like many net-banking downloads: one amount column with CR or DR, newest transaction first
        name="newest-first",
        columns=(
            ("date", "Transaction Date", 40),
            ("narration", "Transaction Details", 140),
            ("ref", "Reference No", 380),
            ("amount", "Amount (INR)", 580),
            ("drcr", "DR/CR", 620),
            ("balance", "Balance (INR)", 780),
        ),
        date_text=lambda d: f"{d:%d-%b-%Y}",
        newest_first=True,
        before=("Account activity", "A/c No XXXXXXXX4321"),
    ),
    Style(  # a header printed on two lines: each label is split, the second half under the first
        name="two-line-header",
        columns=(
            ("date", "Txn", 40),
            ("value_date", "Value", 95),
            ("narration", "Description", 160),
            ("ref", "Cheque /", 380),
            ("debit", "Withdrawal", 560),
            ("credit", "Deposit", 660),
            ("balance", "Running", 780),
        ),
        header_below=(
            ("date", "Date"),
            ("value_date", "Date"),
            ("ref", "Ref No."),
            ("debit", "Amount"),
            ("credit", "Amount"),
            ("balance", "Balance"),
        ),
        date_text=lambda d: f"{d:%d/%m/%Y}",
        before=(
            f"Account Number : {ACCOUNT}",
            "Statement for the period 01/04/2025 to 31/10/2025",
        ),
    ),
)
