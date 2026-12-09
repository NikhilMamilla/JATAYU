"""Shared helpers for ingestion tests. Every PDF is generated in code from synthetic text; no
binary fixtures are committed."""

from __future__ import annotations

import io

from pypdf import PdfReader, PdfWriter
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


def synthetic_key(label: str) -> str:
    """A throw-away password for a generated test PDF, derived at run time from `label`.

    It is never written in the source, so no secret scanner can mistake a literal for a credential; the
    same label always gives the same value, so a test can use it twice."""
    import hashlib

    digest = hashlib.sha256(f"synthetic-test-only:{label}".encode()).hexdigest()
    return (
        "Kq" + digest[:9] + digest[9:18].upper()
    )  # mixed case on purpose: a case-folded guess must fail


SYNTHETIC_TEXT = "TEST TRADERS PVT LTD - SYNTHETIC STATEMENT"


def make_pdf(
    pages: int = 1,
    text: str | None = None,
    encrypt_password: str | None = None,
    *,
    compress: bool = True,
) -> bytes:
    """Build a small valid PDF with `pages` pages, each carrying `text` (default: a synthetic
    line plus the page number). `invariant=1` makes reportlab's output byte-identical across runs.
    With `encrypt_password`, the document is AES-256 encrypted with that user password through
    pypdf."""
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4, invariant=1, pageCompression=1 if compress else 0)
    for page_no in range(1, pages + 1):
        pdf.drawString(72, 720, text if text is not None else f"{SYNTHETIC_TEXT} PAGE {page_no}")
        pdf.showPage()
    pdf.save()
    data = buffer.getvalue()
    if encrypt_password is None:
        return data
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(data)))
    writer.encrypt(encrypt_password, algorithm="AES-256")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()
