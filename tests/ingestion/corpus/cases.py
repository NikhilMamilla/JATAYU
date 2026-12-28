"""H3: bank statements that try to break the reader, drawn at test time. Synthetic data only, no file is committed.

Each case draws a PDF and says what must come out. The pipeline is the one the service runs: the real bank parser,
then the conversion into the contract `BankStatement`. A case comes out as one of:

- `EXACT`: every row's date, direction, amount and balance is what was drawn, and nothing is flagged;
- `EXACT, NOTED`: as EXACT, but the reader says what it could not check (an issue), for example no opening balance;
- `FLAGGED`: the values differ from the true ones, and the reader says so (a balance break or an issue);
- `REFUSED <code>`: nothing is taken, with a catalogue error code;
- `NARRATION WRONG`: the numbers are EXACT, but a narration is joined to the wrong row (it feeds who paid whom);
- `SILENT WRONG`: a number differs from the true one and nothing says so. The only real failure.
"""

from __future__ import annotations

import io
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date

from pypdf import PdfReader, PdfWriter
from tests.ingestion.parsers import bank_styles as bs

from saakshya.ingestion.bank_evidence import StatementIdentity, to_bank_statement
from saakshya.ingestion.child.tasks import _statement_report
from saakshya.ingestion.parsers.bank.parse import parse_bank_statement

BASE = bs.STYLES[0]  # dates in words, an opening balance printed above the table
PLAIN = replace(
    BASE,
    date_text=lambda d: f"{d:%d/%m/%Y}",
    before=(
        f"Account Number : {bs.ACCOUNT}",
        "Account Statement from 01/04/2025 to 31/10/2025",
        "Balance as on 01/04/2025 : 2,50,000.00",
    ),
)

Row = tuple[date, int, int]
"""(date, signed amount in paise, balance after in paise): what a row truly is."""


@dataclass(frozen=True)
class Drawn:
    pdf: bytes
    truth: list[Row]
    texts: list[str]


def _truth(rows: list[bs.Txn], opening: int = bs.OPENING) -> list[Row]:
    out, balance = [], opening
    for t in rows:
        balance += t.paise
        out.append((t.day, t.paise, balance))
    return out


def _plain(rows: list[bs.Txn], style: bs.Style = PLAIN, **kw: object) -> Drawn:
    return Drawn(
        bs.render(style, rows, **kw),
        _truth(rows, kw.get("opening", bs.OPENING)),
        [t.text for t in rows],
    )  # type: ignore[arg-type]


def _pages(pdf: bytes, order: Callable[[int], list[int]], blank_after: int | None = None) -> bytes:
    reader = PdfReader(io.BytesIO(pdf))
    writer = PdfWriter()
    for n in order(len(reader.pages)):
        writer.add_page(reader.pages[n])
        if blank_after is not None and n == blank_after:
            writer.add_blank_page()
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


# ------------------------------------------------------------------------------------------- the cases


def columns_in_another_order() -> Drawn:
    style = replace(
        PLAIN,
        name="other-order",
        columns=(
            ("balance", "Balance", 120),
            ("credit", "Credit", 220),
            ("debit", "Debit", 320),
            ("date", "Txn Date", 340),
            ("ref", "Ref No./Cheque No.", 410),
            ("narration", "Description", 520),
        ),
    )
    return _plain(bs.transactions(30), style)


def missing_header() -> Drawn:
    style = replace(
        PLAIN, columns=tuple((r, f"Column {i}", x) for i, (r, _l, x) in enumerate(PLAIN.columns))
    )
    return _plain(bs.transactions(30), style)


def duplicated_row() -> Drawn:
    """Row 12 printed twice, word for word, balance and all. The rows after it are the true ones."""
    rows = bs.transactions(36)
    truth = _truth(rows)

    def change(number: int, cells: dict[str, str]) -> None:
        if (
            number >= 13
        ):  # the copy and every row after it print the true balance, not one with the copy added
            cells["balance"] = bs.inr(truth[number - 2][2])

    printed = bs.render(PLAIN, [*rows[:12], rows[11], *rows[12:]], change=change)
    return Drawn(printed, truth, [t.text for t in rows])


def mixed_date_formats() -> Drawn:
    def change(number: int, cells: dict[str, str]) -> None:
        if number % 2 == 0:
            day = bs.transactions(30)[number - 1].day
            cells["date"] = f"{day.day} {day:%b} {day.year}"

    return _plain(bs.transactions(30), change=change)


def negative_balance() -> Drawn:
    """An overdraft: the balance goes below zero and is printed with a minus sign."""
    rows = bs.transactions(30)
    opening = 10_000_00
    truth = _truth(rows, opening)

    def change(number: int, cells: dict[str, str]) -> None:
        after = truth[number - 1][2]
        cells["balance"] = ("-" if after < 0 else "") + bs.inr(after)

    style = replace(PLAIN, before=(*PLAIN.before[:2], "Balance as on 01/04/2025 : 10,000.00"))
    return Drawn(
        bs.render(style, rows, change=change, opening=opening), truth, [t.text for t in rows]
    )


def letters_inside_an_amount() -> Drawn:
    def change(number: int, cells: dict[str, str]) -> None:
        if number == 14:
            for role in ("debit", "credit"):
                if cells[role]:
                    cells[role] = (
                        cells[role][:-4] + "O" + cells[role][-3:]
                    )  # 13,478.25 -> 13,47O.25

    return _plain(bs.transactions(36), change=change)


def very_large_amount() -> Drawn:
    rows = bs.transactions(30)
    rows[5] = replace(
        rows[5], paise=9_99_99_99_99_999_99
    )  # about 10^14 paise, still under the contract limit
    return _plain(rows)


def amount_over_the_limit() -> Drawn:
    rows = bs.transactions(30)
    rows[5] = replace(
        rows[5], paise=99_99_99_99_99_999_99
    )  # about 10^16 paise, over the contract limit
    return _plain(rows)


def empty_pages() -> Drawn:
    drawn = _plain(bs.transactions(90))
    return replace(drawn, pdf=_pages(drawn.pdf, lambda n: list(range(n)), blank_after=0))


def page_repeated() -> Drawn:
    drawn = _plain(bs.transactions(90))
    return replace(drawn, pdf=_pages(drawn.pdf, lambda n: [0, 1, 1, *range(2, n)]))


def page_missing() -> Drawn:
    drawn = _plain(bs.transactions(90))
    return replace(drawn, pdf=_pages(drawn.pdf, lambda n: [0, *range(2, n)]))


def last_page_missing() -> Drawn:
    drawn = _plain(bs.transactions(90))
    return replace(drawn, pdf=_pages(drawn.pdf, lambda n: list(range(n - 1))))


UNICODE_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def unusual_unicode_narration() -> Drawn:
    """Right-to-left words, accents, a bidi override and a zero-width space, drawn with a font that has the glyphs."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    pdfmetrics.registerFont(TTFont("CorpusSans", UNICODE_FONT))
    words = (
        "\u05d7\u05e0\u05d5\u05ea",
        "\u0645\u062a\u062c\u0631",
        "CAF\u00c9 \u00d1AND\u00da",
        "\u202eSTORE",
        "PAY\u200bMENT",
    )
    rows = [
        replace(t, text=f"NEFT {words[i % len(words)]} {t.ref}") if i % 3 == 0 else t
        for i, t in enumerate(bs.transactions(30))
    ]
    return Drawn(bs.render(PLAIN, rows, font="CorpusSans"), _truth(rows), [t.text for t in rows])


def three_hundred_rows() -> Drawn:
    return _plain(bs.transactions(300))


def narration_above_the_amount_line() -> Drawn:
    """Found by the H2 probe: some layouts print the first narration line above the date and amount line."""
    rows = bs.transactions(30)
    pdf = _draw_above(rows)
    return Drawn(pdf, _truth(rows), [t.text for t in rows])


def _draw_above(rows: list[bs.Txn]) -> bytes:
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.pdfgen.canvas import Canvas

    buffer = io.BytesIO()
    page = landscape(A4)
    pdf = Canvas(buffer, pagesize=page, invariant=1)
    y = page[1] - 40

    def put(x: float, text: str, right: bool = False) -> None:
        pdf.setFont("Helvetica", 7.5)
        (pdf.drawRightString if right else pdf.drawString)(x, y, text)

    for line in PLAIN.before:
        put(40, line)
        y -= 12
    y -= 6
    for role, label, x in PLAIN.columns:
        put(x, label, role in PLAIN.right)
    y -= 11
    balance = bs.OPENING
    for row in rows:
        balance += row.paise
        first, rest = row.text[:20], row.text[20:]
        put(170, first)  # the first part of the narration, one line above
        y -= 11
        cells = {
            "date": f"{row.day:%d/%m/%Y}",
            "value_date": f"{row.day:%d/%m/%Y}",
            "narration": rest,
            "ref": row.ref,
            "debit": bs.inr(row.paise) if row.paise < 0 else "",
            "credit": bs.inr(row.paise) if row.paise > 0 else "",
            "balance": bs.inr(balance),
        }
        for role, _label, x in PLAIN.columns:
            if cells.get(role):
                put(x, cells[role], role in PLAIN.right)
        y -= 11
        if y < 60:
            pdf.showPage()
            y = page[1] - 40
    pdf.save()
    return buffer.getvalue()


CASES: dict[str, tuple[Callable[[], Drawn], str]] = {
    "columns in another order": (columns_in_another_order, "EXACT"),
    "missing header": (missing_header, "REFUSED E-ING-004"),
    "duplicated row": (duplicated_row, "FLAGGED"),
    "mixed date formats": (mixed_date_formats, "REFUSED E-ING-008"),
    "negative balance": (negative_balance, "EXACT"),
    "letters inside an amount": (letters_inside_an_amount, "REFUSED E-ING-004"),
    "very large amount": (very_large_amount, "EXACT"),
    "amount over the contract limit": (amount_over_the_limit, "REFUSED E-ING-004"),
    "empty page": (empty_pages, "EXACT"),
    "page repeated": (page_repeated, "FLAGGED"),
    "page missing": (page_missing, "FLAGGED"),
    "last page missing": (last_page_missing, "SILENT WRONG"),
    "unusual Unicode in a narration": (unusual_unicode_narration, "EXACT"),
    "300 rows": (three_hundred_rows, "EXACT"),
    "narration above the amount line": (narration_above_the_amount_line, "NARRATION WRONG"),
}
"""Case name -> (how to draw it, what must come out). SILENT WRONG and NARRATION WRONG are known gaps, written in
`docs/results/parser_corpus.md`; a new one must be added here on purpose, never slip in."""

KNOWN_GAPS = {
    "last page missing": "SILENT WRONG",
    "narration above the amount line": "NARRATION WRONG",
}


# ------------------------------------------------------------------------------------------- the verdict


def outcome(drawn: Drawn) -> str:
    """What the service would take from `drawn`, as one of the outcomes above."""
    result = parse_bank_statement(drawn.pdf)
    if result.statement is None:
        assert result.failure is not None
        return f"REFUSED {result.failure.code}"
    parsed = result.statement
    conversion = to_bank_statement(
        _statement_report(parsed),
        StatementIdentity(
            case_id="CASE-CORPUS",
            doc_id="DOC-CORPUS",
            doc_sha256="c" * 64,
            run_no=1,
            account_holder_key="APPLICANT",
            account_no_hash="d" * 64,
            holder_role="APPLICANT",
            account_type="OD",
        ),
    )
    if conversion.statement is None:
        return f"REFUSED {conversion.error_code}"
    got = [
        (r.txn_date, r.amount_paise if r.direction == "CR" else -r.amount_paise, r.balance_paise)
        for r in parsed.rows
    ]
    flagged = bool(parsed.balance.breaks) or bool(parsed.issues)
    if got != drawn.truth:
        return "FLAGGED" if flagged else "SILENT WRONG"
    texts = ["".join(r.narration.split()) for r in parsed.rows]
    if texts != ["".join(t.split()) for t in drawn.texts]:
        return "NARRATION WRONG"
    return "EXACT, NOTED" if flagged else "EXACT"
