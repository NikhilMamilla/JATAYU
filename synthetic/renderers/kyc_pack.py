"""Render a canonical `KycPack` (Nikhil's generator) as a one-page synthetic KYC record PDF.

Owner: Rishith (W3-RS-07, on Hansika's parser guide). Test tool, not production code: it makes the PDFs the
KYC parser is tested against, with known ground truth. Claim, always: a layout we render ourselves.

The layout: a title, a "synthetic" notice, then one `Label : value` line per identity field. A field that is
`None` is not printed. `subject` is never printed as a field the parser reads: it comes from the officer's
upload slot (CCR-001 A4), so the page carries no line a parser could take it from. Related persons are not
printed (PLANNED: their `party_key` needs Intake's party resolution, not page text).

Rules: synthetic data only; deterministic (reportlab `invariant=1`, built-in fonts, no clock, no random);
whole-point sizes (`synthetic/` allows no `float`); dates written here with `strftime`, not with parser code.

Variants. CLEAN, DELETED (one field's line left out), ALTERED (`text` printed instead of one field's value),
DUPLICATED (one field printed twice: its value, then `text`).
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from enum import StrEnum

from reportlab.pdfgen import canvas

from saakshya.contracts.parsed import KycPack

TITLE = "KNOW YOUR CUSTOMER (KYC) RECORD (SYNTHETIC)"
NOTICE = "Synthetic test document rendered by Saakshya. Not a real KYC record."
DATE_FORMAT = "%d/%m/%Y"

PAGE_W, PAGE_H = 595, 842
FONT, BOLD, SIZE, PITCH = "Helvetica", "Helvetica-Bold", 10, 18
LABEL_X, COLON_X, VALUE_X = 48, 250, 260
FIRST_FIELD_Y = PAGE_H - 140

FIELDS: tuple[tuple[str, str], ...] = (
    ("name", "Name"),
    ("pan", "PAN"),
    ("gstin", "GSTIN"),
    ("date_of_birth_or_incorporation", "Date of Birth / Incorporation"),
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


@dataclass(frozen=True, slots=True)
class Rendered:
    pdf: bytes
    variant: Variant
    printed: tuple[PrintedField, ...]
    changed_field: str | None


def printed_value(pack: KycPack, field: str) -> str | None:
    value = getattr(pack, field)
    if value is None:
        return None
    if field == "date_of_birth_or_incorporation":
        return str(value.strftime(DATE_FORMAT))
    return str(value)


def render_kyc_pack(
    pack: KycPack,
    variant: Variant = Variant.CLEAN,
    *,
    field: str | None = None,
    text: str | None = None,
) -> Rendered:
    if (variant is not Variant.CLEAN) != (field is not None):
        raise ValueError("field is required for DELETED, ALTERED and DUPLICATED and only then")
    if field is not None and field not in FIELD_NAMES:
        raise ValueError("field is not a printed KYC field")
    if (variant in (Variant.ALTERED, Variant.DUPLICATED)) != (text is not None):
        raise ValueError("text is required for ALTERED and DUPLICATED and only then")
    lines: list[tuple[str, str, str]] = []
    for name, label in FIELDS:
        value = printed_value(pack, name)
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
    return Rendered(pdf=_draw(lines), variant=variant, printed=printed, changed_field=field)


def _draw(lines: list[tuple[str, str, str]]) -> bytes:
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
    pdf.drawCentredString(PAGE_W // 2, 24, "Page 1 of 1")
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()
