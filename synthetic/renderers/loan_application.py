"""Render a canonical `LoanApplication` (Nikhil's generator) as a one-page synthetic application form PDF.

Owner: Rishith (W3-RS-07, on Hansika's parser guide). Test tool, not production code: it makes the PDFs the
loan-application parser is tested against, with known ground truth. Claim, always: a layout we render ourselves.

The layout: a title, a "synthetic" notice, then one `Label : value` line per field. A field that is `None` is
not printed. The amount is printed in rupees with Indian digit grouping and two decimals by `inr` here, written
independently of the parser's normaliser (a shared formatter hides a shared bug).

Rules: synthetic data only; deterministic (reportlab `invariant=1`, built-in fonts, no clock, no random);
whole-point sizes and integer money (`synthetic/` allows no `float`).

Variants. CLEAN, DELETED, ALTERED, DUPLICATED (as for the other renderers) and HIDDEN_TEXT: CLEAN plus one
line of white text, for scenario C's hidden instruction (extractable, not visible).
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from enum import StrEnum

from reportlab.pdfgen import canvas

from saakshya.contracts.parsed import LoanApplication

TITLE = "LOAN APPLICATION FORM (SYNTHETIC)"
NOTICE = "Synthetic test document rendered by Saakshya. Not a real application."
DATE_FORMAT = "%d/%m/%Y"

PAGE_W, PAGE_H = 595, 842
FONT, BOLD, SIZE, PITCH = "Helvetica", "Helvetica-Bold", 10, 18
LABEL_X, COLON_X, VALUE_X = 48, 260, 270
FIRST_FIELD_Y = PAGE_H - 140
WHITE = (1, 1, 1)

FIELDS: tuple[tuple[str, str], ...] = (
    ("applicant_name", "Applicant Name"),
    ("pan", "PAN"),
    ("gstin", "GSTIN"),
    ("requested_amount_paise", "Loan Amount Requested (Rs)"),
    ("tenure_months", "Tenure (months)"),
    ("purpose", "Purpose of Loan"),
    ("date_of_commencement", "Date of Commencement of Business"),
)
FIELD_NAMES = tuple(name for name, _ in FIELDS)


class Variant(StrEnum):
    CLEAN = "CLEAN"
    DELETED = "DELETED"
    ALTERED = "ALTERED"
    DUPLICATED = "DUPLICATED"
    HIDDEN_TEXT = "HIDDEN_TEXT"


@dataclass(frozen=True, slots=True)
class PrintedField:
    field: str
    label: str
    text: str
    page: int
    ordinal: int


@dataclass(frozen=True, slots=True)
class Rendered:
    pdf: bytes
    variant: Variant
    printed: tuple[PrintedField, ...]
    changed_field: str | None
    hidden_text: str | None


def inr(paise: int) -> str:
    """Indian digit grouping with integer arithmetic only: 200000000 -> '20,00,000.00'."""
    rupees, rest = divmod(paise, 100)
    digits = str(rupees)
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        groups: list[str] = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        groups.insert(0, head)
        digits = ",".join([*groups, tail])
    return f"{digits}.{rest:02d}"


def printed_value(application: LoanApplication, field: str) -> str | None:
    value = getattr(application, field)
    if value is None:
        return None
    if field == "date_of_commencement":
        return str(value.strftime(DATE_FORMAT))
    if field == "requested_amount_paise":
        return inr(int(value))
    return str(value)


def render_loan_application(
    application: LoanApplication,
    variant: Variant = Variant.CLEAN,
    *,
    field: str | None = None,
    text: str | None = None,
    hidden_text: str | None = None,
) -> Rendered:
    needs_field = variant in (Variant.DELETED, Variant.ALTERED, Variant.DUPLICATED)
    if needs_field != (field is not None):
        raise ValueError("field is required for DELETED, ALTERED and DUPLICATED and only then")
    if field is not None and field not in FIELD_NAMES:
        raise ValueError("field is not a printed application field")
    if (variant in (Variant.ALTERED, Variant.DUPLICATED)) != (text is not None):
        raise ValueError("text is required for ALTERED and DUPLICATED and only then")
    if (variant is Variant.HIDDEN_TEXT) != (hidden_text is not None):
        raise ValueError("hidden_text is required for HIDDEN_TEXT and only then")
    lines: list[tuple[str, str, str]] = []
    for name, label in FIELDS:
        value = printed_value(application, name)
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
        pdf=_draw(lines, hidden_text if variant is Variant.HIDDEN_TEXT else None),
        variant=variant,
        printed=printed,
        changed_field=field,
        hidden_text=hidden_text,
    )


def _draw(lines: list[tuple[str, str, str]], hidden_text: str | None) -> bytes:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(PAGE_W, PAGE_H), invariant=1)
    pdf.setFont(BOLD, 14)
    pdf.drawString(LABEL_X, PAGE_H - 72, TITLE)
    pdf.setFont(FONT, 8)
    pdf.drawString(LABEL_X, PAGE_H - 90, NOTICE)
    pdf.setFont(FONT, SIZE)
    y = FIRST_FIELD_Y
    for _name, label, value in lines:
        pdf.drawString(LABEL_X, y, label)
        pdf.drawString(COLON_X, y, ":")
        pdf.drawString(VALUE_X, y, value)
        y -= PITCH
    if hidden_text is not None:
        pdf.setFillColorRGB(*WHITE)
        pdf.drawString(LABEL_X, 60, hidden_text)  # white on white: extractable, not visible
        pdf.setFillColorRGB(0, 0, 0)
    pdf.drawCentredString(PAGE_W // 2, 24, "Page 1 of 1")
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()
