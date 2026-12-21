"""Render a canonical `BureauReport` (Nikhil's generator) as a one-page synthetic credit bureau report PDF.

Owner: Rishith (W3-RS-07, on Hansika's parser guide). Test tool, not production code: it makes the PDFs the
bureau parser is tested against, with known ground truth. Claim, always: a layout we render ourselves; nothing
here says anything about the format of any real bureau's report.

The layout: a title, a "synthetic" notice, a SUMMARY block of `Label : value` lines, then (optionally) an
ACCOUNT DETAILS table with one line per account and no colon. R-HK-02 (answered Sun 6 Dec): history months and
the delinquency counts are read only from the printed summary, never by counting account rows; the table is
there so a test can print a number of rows that disagrees with the summary and show the parser ignores it.

Rules:
- Synthetic data only. Deterministic (reportlab `invariant=1`, built-in fonts, no clock, no random).
- Whole-point sizes and integer arithmetic only: `synthetic/` allows no `float`. Utilisation is printed as a
  percentage with two decimals from integer basis points (2000 bp -> `20.00`), written here independently of
  the parser.
- A field that is `None` (or `report_kind` `UNKNOWN`) is not printed at all.

Variants. CLEAN prints every field that has a value. DELETED leaves one field's line out. ALTERED prints `text`
instead of one field's value. DUPLICATED prints one field twice: first its value, then `text`.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from enum import StrEnum

from reportlab.pdfgen import canvas

from saakshya.contracts.parsed import BureauReport

TITLE = "CREDIT BUREAU REPORT (SYNTHETIC)"
NOTICE = "Synthetic test document rendered by Saakshya. Not a real bureau report."
DATE_FORMAT = "%d/%m/%Y"

PAGE_W, PAGE_H = 595, 842
FONT, BOLD, SIZE, PITCH = "Helvetica", "Helvetica-Bold", 10, 18
LABEL_X, COLON_X, VALUE_X = 48, 290, 300
FIRST_FIELD_Y = PAGE_H - 150

# field name on `BureauReport`, label printed, in print order
FIELDS: tuple[tuple[str, str], ...] = (
    ("report_kind", "Report Type"),
    ("name", "Name"),
    ("pan", "PAN"),
    ("report_date", "Report Date"),
    ("bureau_score", "Bureau Score"),
    ("history_months", "Credit History (months)"),
    ("account_count", "Number of Accounts"),
    ("dpd30_12m_count", "Accounts 30+ DPD (last 12 months)"),
    ("dpd90_24m_count", "Accounts 90+ DPD (last 24 months)"),
    ("utilisation_bp", "Credit Utilisation (%)"),
    ("enquiries_6m_count", "Enquiries (last 6 months)"),
)
FIELD_NAMES = tuple(name for name, _ in FIELDS)


class Variant(StrEnum):
    CLEAN = "CLEAN"
    DELETED = "DELETED"
    ALTERED = "ALTERED"
    DUPLICATED = "DUPLICATED"


@dataclass(frozen=True, slots=True)
class PrintedField:
    field: str
    label: str
    text: str
    page: int
    ordinal: int
    """1-based position among the field lines printed on that page."""


@dataclass(frozen=True, slots=True)
class Rendered:
    pdf: bytes
    variant: Variant
    printed: tuple[PrintedField, ...]
    changed_field: str | None
    account_rows: int


def percent(bp: int) -> str:
    """Basis points as a percentage with two decimals, integer arithmetic only: 2000 -> '20.00'."""
    return f"{bp // 100}.{bp % 100:02d}"


def printed_value(report: BureauReport, field: str) -> str | None:
    """The text this layout prints for `field`, or `None` when it prints nothing."""
    value = getattr(report, field)
    if value is None or (field == "report_kind" and value == "UNKNOWN"):
        return None
    if field == "report_date":
        return str(value.strftime(DATE_FORMAT))
    if field == "utilisation_bp":
        return percent(int(value))
    return str(value)


def render_bureau_report(
    report: BureauReport,
    variant: Variant = Variant.CLEAN,
    *,
    field: str | None = None,
    text: str | None = None,
    account_rows: int = 0,
) -> Rendered:
    """Render `report`. `field` names the victim of DELETED, ALTERED and DUPLICATED; `text` is the value
    ALTERED and DUPLICATED print; `account_rows` adds that many account lines after the summary."""
    if (variant is not Variant.CLEAN) != (field is not None):
        raise ValueError("field is required for DELETED, ALTERED and DUPLICATED and only then")
    if field is not None and field not in FIELD_NAMES:
        raise ValueError("field is not a printed bureau field")
    if (variant in (Variant.ALTERED, Variant.DUPLICATED)) != (text is not None):
        raise ValueError("text is required for ALTERED and DUPLICATED and only then")
    if account_rows < 0:
        raise ValueError("account_rows cannot be negative")

    lines: list[tuple[str, str, str]] = []
    for name, label in FIELDS:
        value = printed_value(report, name)
        if name == field and variant is Variant.DELETED:
            continue
        if name == field and variant is Variant.ALTERED:
            value = text
        if value is None:
            continue
        lines.append((name, label, value))
        if name == field and variant is Variant.DUPLICATED and text is not None:
            lines.append((name, label, text))

    printed = tuple(
        PrintedField(field=name, label=label, text=value, page=1, ordinal=index)
        for index, (name, label, value) in enumerate(lines, start=1)
    )
    return Rendered(
        pdf=_draw(lines, account_rows),
        variant=variant,
        printed=printed,
        changed_field=field,
        account_rows=account_rows,
    )


def _draw(lines: list[tuple[str, str, str]], account_rows: int) -> bytes:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(PAGE_W, PAGE_H), invariant=1)
    pdf.setFont(BOLD, 14)
    pdf.drawString(LABEL_X, PAGE_H - 72, TITLE)
    pdf.setFont(FONT, 8)
    pdf.drawString(LABEL_X, PAGE_H - 90, NOTICE)
    pdf.setFont(BOLD, SIZE)
    pdf.drawString(LABEL_X, PAGE_H - 120, "SUMMARY")
    pdf.setFont(FONT, SIZE)
    y = FIRST_FIELD_Y
    for _name, label, value in lines:
        pdf.drawString(LABEL_X, y, label)
        pdf.drawString(COLON_X, y, ":")
        pdf.drawString(VALUE_X, y, value)
        y -= PITCH
    if account_rows:
        y -= PITCH
        pdf.setFont(BOLD, SIZE)
        pdf.drawString(LABEL_X, y, "ACCOUNT DETAILS")
        pdf.setFont(FONT, SIZE)
        for index in range(1, account_rows + 1):
            y -= PITCH
            pdf.drawString(LABEL_X, y, f"Account {index}   Term loan   Opened 01/04/2019   DPD 0")
    pdf.drawCentredString(PAGE_W // 2, 24, "Page 1 of 1")
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()
