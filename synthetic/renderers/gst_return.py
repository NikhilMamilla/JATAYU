"""Render a canonical GSTR-3B `GstReturn` (Nikhil's generator) as a PDF in one synthetic layout.

Owner: Sathwik (Week 3 row 3, W3-SW-01). Test tool, not production code: it makes the PDFs that the
GST-3B parser is tested against, with known ground truth. Claim, always: this is a layout we render
ourselves ("SYNTHETIC GST RETURN ONE"); nothing here says anything about the format of a real return.

The one layout, G1: a title, five header lines (masked GSTIN, return period, filing frequency, filing
status, date of filing), one ruled table of outward supplies with a taxable value column and four tax
columns (IGST, CGST, SGST, Cess), a Total row, and a tax summary line. Indian digit grouping, dd/mm/yyyy
dates, whole-point sizes (`synthetic/` allows no `float`).

Rules:
- Synthetic data only. The GSTIN printed is eleven `X` plus four digits derived from the return's
  `gstin_hash`; it is never a real number and never the hash.
- Deterministic: the same return and variant give the same bytes (reportlab `invariant=1`, built-in
  fonts, no clock, no random).
- Money text comes from the bank renderer's `inr` (a renderer-side formatter), never from the parser.
- A field that is `None` prints an empty cell. A filing status of UNKNOWN prints no status line; no
  `filed_on` prints no date-of-filing line.
- The Total row and the tax summary always print the ORIGINAL sums, as a real summary would. Variants:
  CLEAN prints every value as it is. TAMPERED prints one value changed by `tamper_delta_paise` (the
  Total row then disagrees with its parts). DELETED leaves one value's cell empty (the same break).
  HIDDEN_TEXT is CLEAN plus one line of white text: it extracts as text but cannot be seen.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from reportlab.pdfgen import canvas

from saakshya.contracts.parsed import GstReturn
from synthetic.renderers.bank_statement import inr

LABEL = "SYNTHETIC GST RETURN ONE"
TITLE = f"{LABEL} - FORM GSTR-3B SUMMARY (SYNTHETIC)"
LAYOUT_NAME = "G1 ruled, outward supplies with four tax columns"
DATE_FORMAT = "%d/%m/%Y"

PAGE_W, PAGE_H = 595, 842
FONT, BOLD, SIZE, PITCH = "Helvetica", "Helvetica-Bold", 8, 14
LEFT, RIGHT = 24, 571
WHITE = (1, 1, 1)
DEFAULT_TAMPER_DELTA_PAISE = 1_000_000  # Rs 10,000

# role, header label, x0, x1
COLUMNS: tuple[tuple[str, str, int, int], ...] = (
    ("nature", "Nature of Supplies", 24, 214),
    ("taxable", "Taxable Value", 214, 314),
    ("igst", "IGST", 314, 384),
    ("cgst", "CGST", 384, 454),
    ("sgst", "SGST", 454, 524),
    ("cess", "Cess", 524, 571),
)
TAX_ROLES = ("igst", "cgst", "sgst", "cess")

# the table rows: printed label, the contract field in the taxable column, contract fields by tax role
OUTWARD_TAXABLE = "Outward taxable supplies"
TABLE_ROWS: tuple[tuple[str, str, dict[str, str]], ...] = (
    (
        OUTWARD_TAXABLE,
        "taxable_outward_paise",
        {"igst": "igst_paise", "cgst": "cgst_paise", "sgst": "sgst_paise", "cess": "cess_paise"},
    ),
    ("Zero rated supplies", "zero_rated_paise", {}),
    ("Nil rated and exempt supplies", "nil_exempt_paise", {}),
    ("Non-GST outward supplies", "non_gst_paise", {}),
)
TOTAL_LABEL = "Total"
SUMMARY_TITLE = "TAX SUMMARY"
LIABILITY_LABEL = "Total Tax Liability"
AMOUNT_FIELDS: tuple[str, ...] = (
    "taxable_outward_paise",
    "zero_rated_paise",
    "nil_exempt_paise",
    "non_gst_paise",
    "igst_paise",
    "cgst_paise",
    "sgst_paise",
    "cess_paise",
)
STATUS_TEXT = {"FILED": "FILED", "NOT_FILED": "NOT FILED"}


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
    """Contract amount field -> the text printed in its cell (absent: the cell is empty)."""
    totals: dict[str, str]
    """Total row by column role (`taxable` and the tax roles) plus `liability`: the printed text."""
    header: dict[str, str]
    """`gstin`, `period_start`, `period_end`, `frequency`, `status`, `filed_on`: the printed text."""
    changed_field: str | None
    """TAMPERED: the field whose printed value is wrong. DELETED: the field whose cell is empty."""
    hidden_text: str | None
    pages: int


def masked_gstin(gst: GstReturn) -> str:
    """Eleven `X` plus four digits derived from the hash: 15 characters, never a real GSTIN."""
    return f"{'X' * 11}{int(gst.gstin_hash[:8], 16) % 10000:04d}"


def _values(
    gst: GstReturn, variant: Variant, field: str | None, delta: int
) -> tuple[dict[str, int], str | None]:
    """Printed paise by contract field (fields left out print an empty cell), and the changed one."""
    values = {name: getattr(gst, name) for name in AMOUNT_FIELDS if getattr(gst, name) is not None}
    if variant not in (Variant.TAMPERED, Variant.DELETED):
        if field is not None:
            raise ValueError("field is only for TAMPERED and DELETED")
        return values, None
    if field not in values:
        raise ValueError("field must name an amount the return prints")
    if variant is Variant.TAMPERED:
        values[field] += delta
        if values[field] < 0:
            raise ValueError("the tampered value would be negative")
    else:
        del values[field]
    return values, field


def _totals(gst: GstReturn) -> dict[str, int]:
    """The ORIGINAL sums: the taxable column over the four rows, each tax column, the liability."""
    totals: dict[str, int] = {}
    parts = [getattr(gst, row[1]) for row in TABLE_ROWS]
    if any(p is not None for p in parts):
        totals["taxable"] = sum(p for p in parts if p is not None)
    taxes = {role: getattr(gst, f"{role}_paise") for role in TAX_ROLES}
    for role, value in taxes.items():
        if value is not None:
            totals[role] = value
    if any(v is not None for v in taxes.values()):
        totals["liability"] = sum(v for v in taxes.values() if v is not None)
    return totals


def render_gst_return(
    gst: GstReturn,
    variant: Variant = Variant.CLEAN,
    *,
    field: str | None = None,
    tamper_delta_paise: int = DEFAULT_TAMPER_DELTA_PAISE,
    hidden_text: str | None = None,
    column_shift: int = 0,
) -> Rendered:
    """Render `gst`. `field` (a contract amount field the return prints) picks the victim of TAMPERED
    or DELETED; `hidden_text` is required for HIDDEN_TEXT and refused for the others; `column_shift`
    moves the table sideways by that many points."""
    if gst.form != "GSTR3B":
        raise ValueError("this layout prints GSTR-3B returns only")
    if (variant is Variant.HIDDEN_TEXT) != (hidden_text is not None):
        raise ValueError("hidden_text is required for HIDDEN_TEXT and only then")
    values, changed = _values(gst, variant, field, tamper_delta_paise)
    printed = {name: inr(paise) for name, paise in values.items()}
    totals = {role: inr(paise) for role, paise in _totals(gst).items()}
    header = {
        "gstin": masked_gstin(gst),
        **({"legal_name": gst.legal_name} if gst.legal_name else {}),
        "period_start": gst.period.start.strftime(DATE_FORMAT),
        "period_end": gst.period.end.strftime(DATE_FORMAT),
        "frequency": gst.filing_frequency,
    }
    if gst.filing_status in STATUS_TEXT:
        header["status"] = STATUS_TEXT[gst.filing_status]
    if gst.filed_on is not None:
        header["filed_on"] = _d(gst.filed_on)
    pdf = _draw(header, printed, totals, hidden_text, column_shift)
    return Rendered(
        pdf=pdf,
        variant=variant,
        printed=printed,
        totals=totals,
        header=header,
        changed_field=changed,
        hidden_text=hidden_text,
        pages=1,
    )


def _header_lines(header: dict[str, str]) -> list[str]:
    lines = [
        f"GSTIN : {header['gstin']}",
        *([f"Legal Name : {header['legal_name']}"] if "legal_name" in header else []),
        f"Return Period : {header['period_start']} to {header['period_end']}",
        f"Filing Frequency : {header['frequency']}",
    ]
    if "status" in header:
        lines.append(f"Filing Status : {header['status']}")
    if "filed_on" in header:
        lines.append(f"Date of Filing : {header['filed_on']}")
    return lines


def _draw(
    header: dict[str, str],
    printed: dict[str, str],
    totals: dict[str, str],
    hidden_text: str | None,
    shift: int,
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

    y -= PITCH
    pdf.setFont(BOLD, SIZE)
    pdf.drawString(LEFT, y, "OUTWARD SUPPLIES (AMOUNTS IN INR)")
    y -= PITCH + 4
    for role, label, x0, x1 in columns:
        if role == "nature":
            pdf.drawString(x0 + 3, y, label)
        else:
            pdf.drawRightString(x1 - 3, y, label)
    rules = [y + PITCH - 2, y - 5]
    pdf.setFont(FONT, SIZE)
    for label, taxable_field, tax_fields in TABLE_ROWS:
        y -= PITCH
        cells = {"nature": label}
        if taxable_field in printed:
            cells["taxable"] = printed[taxable_field]
        for role, name in tax_fields.items():
            if name in printed:
                cells[role] = printed[name]
        _row(pdf, columns, y, cells)
        rules.append(y - 5)
    y -= PITCH
    pdf.setFont(BOLD, SIZE)
    _row(
        pdf,
        columns,
        y,
        {"nature": TOTAL_LABEL, **{k: v for k, v in totals.items() if k != "liability"}},
    )
    rules.append(y - 5)
    pdf.setLineWidth(1)
    for rule_y in rules:
        pdf.line(left, rule_y, right, rule_y)
    for x in [c[2] for c in columns] + [right]:
        pdf.line(x, rules[0], x, rules[-1])

    pdf.setFont(BOLD, SIZE)
    y -= 3 * PITCH
    pdf.drawString(LEFT, y, SUMMARY_TITLE)
    pdf.setFont(FONT, SIZE)
    if "liability" in totals:
        y -= PITCH
        pdf.drawString(LEFT, y, f"{LIABILITY_LABEL} : {totals['liability']}")
    pdf.drawCentredString(PAGE_W // 2, 24, "Page 1 of 1")
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def _row(
    pdf: canvas.Canvas,
    columns: tuple[tuple[str, str, int, int], ...],
    y: int,
    cells: dict[str, str],
) -> None:
    for role, _label, x0, x1 in columns:
        text = cells.get(role)
        if not text:
            continue
        if role == "nature":
            pdf.drawString(x0 + 3, y, text)
        else:
            pdf.drawRightString(x1 - 3, y, text)


def _d(value: date) -> str:
    return value.strftime(DATE_FORMAT)
