"""Render a canonical `FinancialStatements` (Nikhil's generator) as a PDF in one synthetic layout.

Owner: Sathwik (Week 3 row 3, W3-SW-01). Test tool, not production code: it makes the PDFs that the
financial-statements parser is tested against, with known ground truth. Claim, always: this is a layout
we render ourselves ("SYNTHETIC FINANCIAL STATEMENTS ONE"); nothing here says anything about the format
of real audited accounts.

The one layout, F1: a title, three header lines (financial period, months in the period, audit status),
a ruled statement of profit and loss (particulars and amount), and a ruled borrowings block. Indian digit
grouping, dd/mm/yyyy dates, whole-point sizes (`synthetic/` allows no `float`).

The profit and loss lines are: revenue from operations, operating expenses, depreciation and
amortisation, finance costs, and profit after tax, so that revenue minus the three expense lines is the
profit after tax. The contract has no operating-expenses field, so the renderer DERIVES it as
`revenue - depreciation - finance cost - profit after tax`: ground truth for the PDF, never a contract
value (it is in `Rendered.derived`). A loss prints in parentheses. The borrowings block prints the
current maturities of long-term debt and total borrowings when the model has them.

Rules:
- Synthetic data only; no entity name or identifier is printed.
- Deterministic: the same statements and variant give the same bytes (reportlab `invariant=1`, built-in
  fonts, no clock, no random).
- Money text comes from the bank renderer's `inr` (a renderer-side formatter), never from the parser.
- Variants: CLEAN prints every value as it is. TAMPERED prints one value changed by
  `tamper_delta_paise` while the others stay, so the profit and loss no longer adds up (or, for a
  borrowings line, the value differs from the fixture). DELETED leaves one value's cell empty.
  HIDDEN_TEXT is CLEAN plus one line of white text.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from reportlab.pdfgen import canvas

from saakshya.contracts.parsed import FinancialStatements
from synthetic.renderers.bank_statement import inr

LABEL = "SYNTHETIC FINANCIAL STATEMENTS ONE"
TITLE = f"{LABEL} - PROFIT AND LOSS AND BORROWINGS (SYNTHETIC)"
LAYOUT_NAME = "F1 ruled, profit and loss and borrowings"
DATE_FORMAT = "%d/%m/%Y"

PAGE_W, PAGE_H = 595, 842
FONT, BOLD, SIZE, PITCH = "Helvetica", "Helvetica-Bold", 8, 14
LEFT, RIGHT = 24, 571
WHITE = (1, 1, 1)
DEFAULT_TAMPER_DELTA_PAISE = 1_000_000  # Rs 10,000

# role, header label, x0, x1
COLUMNS: tuple[tuple[str, str, int, int], ...] = (
    ("particulars", "Particulars", 24, 420),
    ("amount", "Amount", 420, 571),
)

OPEX = "operating_expenses_paise"
"""The derived line: not a contract field."""
PL_ROWS: tuple[tuple[str, str], ...] = (
    ("Revenue from operations", "revenue_from_operations_paise"),
    ("Operating expenses", OPEX),
    ("Depreciation and amortisation", "depreciation_paise"),
    ("Finance costs", "finance_cost_paise"),
    ("Profit after tax", "profit_after_tax_paise"),
)
BORROWING_ROWS: tuple[tuple[str, str], ...] = (
    ("Current maturities of long-term debt", "current_maturities_ltd_paise"),
    ("Total borrowings", "total_borrowings_paise"),
)
PL_TITLE = "STATEMENT OF PROFIT AND LOSS (AMOUNTS IN INR)"
BORROWINGS_TITLE = "BORROWINGS (AMOUNTS IN INR)"
CONTRACT_FIELDS: tuple[str, ...] = (
    "revenue_from_operations_paise",
    "depreciation_paise",
    "finance_cost_paise",
    "profit_after_tax_paise",
    "current_maturities_ltd_paise",
    "total_borrowings_paise",
)
PRINTABLE_FIELDS: tuple[str, ...] = (*CONTRACT_FIELDS, OPEX)


class Variant(StrEnum):
    CLEAN = "CLEAN"
    TAMPERED = "TAMPERED"
    DELETED = "DELETED"
    HIDDEN_TEXT = "HIDDEN_TEXT"


@dataclass(frozen=True, slots=True)
class Rendered:
    pdf: bytes
    variant: Variant
    printed: dict[str, str]
    """Field (a contract field or `operating_expenses_paise`) -> the printed text; absent: empty cell."""
    derived: dict[str, int]
    """`operating_expenses_paise` as derived (before any variant), the one non-contract value."""
    header: dict[str, str]
    """`period_start`, `period_end`, `months`, `audit`: the printed text."""
    changed_field: str | None
    hidden_text: str | None
    pages: int


def signed(paise: int) -> str:
    """A loss in parentheses: (1,234.00). The digits come from `inr`."""
    return f"({inr(-paise)})" if paise < 0 else inr(paise)


def operating_expenses(fs: FinancialStatements) -> int:
    return (
        fs.revenue_from_operations_paise
        - fs.depreciation_paise
        - fs.finance_cost_paise
        - fs.profit_after_tax_paise
    )


def _values(
    fs: FinancialStatements, variant: Variant, field: str | None, delta: int
) -> tuple[dict[str, int], str | None]:
    values = {name: getattr(fs, name) for name in CONTRACT_FIELDS if getattr(fs, name) is not None}
    values[OPEX] = operating_expenses(fs)
    if variant not in (Variant.TAMPERED, Variant.DELETED):
        if field is not None:
            raise ValueError("field is only for TAMPERED and DELETED")
        return values, None
    if field not in values:
        raise ValueError("field must name a value the statements print")
    if variant is Variant.TAMPERED:
        values[field] += delta
    else:
        del values[field]
    return values, field


def render_financial_statements(
    fs: FinancialStatements,
    variant: Variant = Variant.CLEAN,
    *,
    field: str | None = None,
    tamper_delta_paise: int = DEFAULT_TAMPER_DELTA_PAISE,
    hidden_text: str | None = None,
    column_shift: int = 0,
) -> Rendered:
    """Render `fs`. `field` picks the victim of TAMPERED or DELETED (a contract field it prints, or
    `operating_expenses_paise`); `hidden_text` is required for HIDDEN_TEXT and refused for the others."""
    if (variant is Variant.HIDDEN_TEXT) != (hidden_text is not None):
        raise ValueError("hidden_text is required for HIDDEN_TEXT and only then")
    if operating_expenses(fs) < 0:
        raise ValueError("the derived operating expenses would be negative")
    values, changed = _values(fs, variant, field, tamper_delta_paise)
    if any(v < 0 for k, v in values.items() if k != "profit_after_tax_paise"):
        raise ValueError("only the profit after tax may be negative")
    printed = {name: signed(paise) for name, paise in values.items()}
    header = {
        "period_start": _d(fs.period.start),
        "period_end": _d(fs.period.end),
        "months": str(fs.months_in_period),
        **({"entity": fs.entity_name} if fs.entity_name else {}),
    }
    if fs.audited is not None:
        header["audit"] = "AUDITED" if fs.audited else "UNAUDITED"
    pdf = _draw(header, printed, hidden_text, column_shift)
    return Rendered(
        pdf=pdf,
        variant=variant,
        printed=printed,
        derived={OPEX: operating_expenses(fs)},
        header=header,
        changed_field=changed,
        hidden_text=hidden_text,
        pages=1,
    )


def _header_lines(header: dict[str, str]) -> list[str]:
    lines = [
        *([f"Name of the Entity : {header['entity']}"] if "entity" in header else []),
        f"Financial Period : {header['period_start']} to {header['period_end']}",
        f"Months in Period : {header['months']}",
    ]
    if "audit" in header:
        lines.append(f"Audit Status : {header['audit']}")
    return lines


def _draw(
    header: dict[str, str], printed: dict[str, str], hidden_text: str | None, shift: int
) -> bytes:
    columns = tuple((role, label, x0 + shift, x1 + shift) for role, label, x0, x1 in COLUMNS)
    left, right = LEFT + shift, RIGHT + shift
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(PAGE_W, PAGE_H), invariant=1)
    pdf.setFont(BOLD, 11)
    pdf.drawString(LEFT, PAGE_H - 30, TITLE)
    pdf.setFont(FONT, SIZE)
    y = PAGE_H - 48
    for line in _header_lines(header):
        pdf.drawString(LEFT, y, line)
        y -= PITCH
    if hidden_text is not None:
        pdf.setFillColorRGB(*WHITE)
        pdf.drawString(LEFT, 36, hidden_text)  # white on white: extractable, not visible
        pdf.setFillColorRGB(0, 0, 0)
    for title, rows in ((PL_TITLE, PL_ROWS), (BORROWINGS_TITLE, BORROWING_ROWS)):
        y -= PITCH
        pdf.setFont(BOLD, SIZE)
        pdf.drawString(LEFT, y, title)
        y -= PITCH + 4
        for role, label, x0, x1 in columns:
            if role == "particulars":
                pdf.drawString(x0 + 3, y, label)
            else:
                pdf.drawRightString(x1 - 3, y, label)
        rules = [y + PITCH - 2, y - 5]
        pdf.setFont(FONT, SIZE)
        for label, name in rows:
            y -= PITCH
            pdf.drawString(columns[0][2] + 3, y, label)
            if name in printed:
                pdf.drawRightString(columns[1][3] - 3, y, printed[name])
            rules.append(y - 5)
        pdf.setLineWidth(1)
        for rule_y in rules:
            pdf.line(left, rule_y, right, rule_y)
        for x in [c[2] for c in columns] + [right]:
            pdf.line(x, rules[0], x, rules[-1])
        y -= PITCH
    pdf.drawCentredString(PAGE_W // 2, 24, "Page 1 of 1")
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def _d(value: date) -> str:
    return value.strftime(DATE_FORMAT)
