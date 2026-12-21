"""Render a canonical `UdyamRecord` (Nikhil's generator) as a one-page synthetic Udyam certificate PDF.

Owner: Rishith (W3-RS-07, on Hansika's parser guide). Test tool, not production code: it makes the PDFs the
Udyam parser is tested against, with known ground truth. Claim, always: a layout we render ourselves; nothing
here says anything about the format of a real certificate.

The layout: a title line, a "synthetic" notice, then one line per field, `Label : value`, with the labels in
one column and the values in another. A field whose value is `None` is not printed at all (the certificate
says nothing about it), so the parser must return `None` for it.

Rules:
- Synthetic data only: the values printed are the generator's (registration numbers in district `00`,
  which is not a real district; PANs that are not real).
- Deterministic: the same record and variant give the same bytes (reportlab `invariant=1`, built-in fonts,
  no clock, no random). Whole-point sizes: `synthetic/` allows no `float`.
- Dates are written here with `strftime`, not with the parser's code (a shared formatter hides a shared bug).

Variants. CLEAN prints every field that has a value. DELETED leaves one field's line out. ALTERED prints
`text` instead of one field's value (a look-alike letter, a lower-case PAN, a wrong date). DUPLICATED prints
one field twice: first its value, then `text` (the same figure twice with two values). HIDDEN_TEXT is CLEAN
plus one line of white text (extractable, not visible).
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from enum import StrEnum

from reportlab.pdfgen import canvas

from saakshya.contracts.parsed import UdyamRecord

TITLE = "UDYAM REGISTRATION CERTIFICATE (SYNTHETIC)"
NOTICE = "Synthetic test document rendered by Saakshya. Not a real certificate."
DATE_FORMAT = "%d/%m/%Y"

PAGE_W, PAGE_H = 595, 842
FONT, BOLD, SIZE, PITCH = "Helvetica", "Helvetica-Bold", 10, 18
LABEL_X, COLON_X, VALUE_X = 48, 230, 240
FIRST_FIELD_Y = PAGE_H - 140
WHITE = (1, 1, 1)

# field name on `UdyamRecord`, label printed, in print order
FIELDS: tuple[tuple[str, str], ...] = (
    ("registration_number", "Udyam Registration Number"),
    ("name", "Name of Enterprise"),
    ("enterprise_class", "Type of Enterprise"),
    ("pan", "PAN"),
    ("date_of_incorporation", "Date of Incorporation"),
    ("nic_code", "NIC Code"),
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
    """One printed field line: the ground truth a parser is compared with."""

    field: str
    label: str
    text: str
    page: int
    """1-based physical page."""
    ordinal: int
    """1-based position among the field lines printed on that page."""


@dataclass(frozen=True, slots=True)
class Rendered:
    pdf: bytes
    variant: Variant
    printed: tuple[PrintedField, ...]
    """Every field line in print order (a DUPLICATED field appears twice)."""
    changed_field: str | None
    hidden_text: str | None


def printed_value(record: UdyamRecord, field: str) -> str | None:
    """The text this layout prints for `field`, or `None` when the record has no value."""
    value = getattr(record, field)
    if value is None:
        return None
    if field == "date_of_incorporation":
        return str(value.strftime(DATE_FORMAT))
    return str(value)


def render_udyam(
    record: UdyamRecord,
    variant: Variant = Variant.CLEAN,
    *,
    field: str | None = None,
    text: str | None = None,
    hidden_text: str | None = None,
    value_shift: int = 0,
) -> Rendered:
    """Render `record`. `field` names the victim of DELETED, ALTERED and DUPLICATED; `text` is the value
    ALTERED and DUPLICATED print; `hidden_text` is required for HIDDEN_TEXT and only then; `value_shift`
    moves the colon and value columns sideways by that many points (a shifted layout)."""
    needs_field = variant in (Variant.DELETED, Variant.ALTERED, Variant.DUPLICATED)
    if needs_field != (field is not None):
        raise ValueError("field is required for DELETED, ALTERED and DUPLICATED and only then")
    if field is not None and field not in FIELD_NAMES:
        raise ValueError("field is not a printed Udyam field")
    if (variant in (Variant.ALTERED, Variant.DUPLICATED)) != (text is not None):
        raise ValueError("text is required for ALTERED and DUPLICATED and only then")
    if (variant is Variant.HIDDEN_TEXT) != (hidden_text is not None):
        raise ValueError("hidden_text is required for HIDDEN_TEXT and only then")

    lines: list[tuple[str, str, str]] = []  # field, label, text
    for name, label in FIELDS:
        value = printed_value(record, name)
        if name == field and variant is Variant.DELETED:
            continue
        if name == field and variant is Variant.ALTERED and text is not None:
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
        pdf=_draw(lines, hidden_text if variant is Variant.HIDDEN_TEXT else None, value_shift),
        variant=variant,
        printed=printed,
        changed_field=field,
        hidden_text=hidden_text,
    )


def _draw(lines: list[tuple[str, str, str]], hidden_text: str | None, shift: int) -> bytes:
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
        pdf.drawString(COLON_X + shift, y, ":")
        pdf.drawString(VALUE_X + shift, y, value)
        y -= PITCH
    if hidden_text is not None:
        pdf.setFillColorRGB(*WHITE)
        pdf.drawString(LABEL_X, 60, hidden_text)  # white on white: extractable, not visible
        pdf.setFillColorRGB(0, 0, 0)
    pdf.setLineWidth(1)
    pdf.line(LABEL_X, PAGE_H - 100, PAGE_W - LABEL_X, PAGE_H - 100)
    pdf.drawCentredString(PAGE_W // 2, 24, "Page 1 of 1")
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()
