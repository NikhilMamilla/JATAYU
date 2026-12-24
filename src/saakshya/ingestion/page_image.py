"""A picture of one page of a stored PDF, with one bank row marked when it can be found. Runs in the child only.

An officer opens documents that came from outside. The browser never gets the file: this draws the page in the same
locked process that parses files (time and memory limits, no network), and only a PNG leaves it. Scripts, links and
embedded files in the PDF do nothing here.

The mark. Evidence of kind T names a page, the transaction's position on it (from 1) and the narration that was read.
The rows of the page are its lines that start with a date and are not an opening or closing balance. The row is marked
only if the line at that position also starts with the narration's own words; otherwise nothing is marked. A wrong mark
would be worse than none.

Owner: Hansika. Allowed imports: contracts, ingestion, pypdfium2, pdfplumber, Pillow. Whole numbers only.
"""

from __future__ import annotations

import base64
import io
import re

import pdfplumber
import pypdfium2
from PIL import Image, ImageDraw

from saakshya.ingestion.child.results import PageImageReport

SCALE = 2  # 144 dpi: readable, and about 1200 x 1700 for A4
MARK = (232, 87, 42)
MARK_STRENGTH = 56  # of 255: the words under the mark stay readable
_DATE = re.compile(r"^[0-9]{1,2}(?:[/.-][0-9]{1,2}[/.-][0-9]{2,4}|-[A-Za-z]{3}-[0-9]{2,4}|$)")
_BALANCE_LINE = re.compile(r"(?:OPENING|CLOSING) BALANCE|BALANCE (?:B/F|C/F)", re.IGNORECASE)
_LINE_GAP = 3
_PAD = 2


def _key(text: str) -> str:
    return "".join(ch for ch in text.upper() if ch.isalnum())


def _find_row(data: bytes, page_no: int, row: int, words: str) -> tuple[int, int] | None:
    """(top, bottom) of the row in points from the top of the page, or None."""
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        page = pdf.pages[page_no - 1]
        lines: list[tuple[int, int, str]] = []
        for word in sorted(page.extract_words(), key=lambda w: (round(w["top"]), w["x0"])):
            top, bottom = round(word["top"]), round(word["bottom"])
            if lines and abs(lines[-1][0] - top) <= _LINE_GAP:
                first, low, text = lines[-1]
                lines[-1] = (first, max(low, bottom), f"{text} {word['text']}")
            else:
                lines.append((top, bottom, word["text"]))
    rows = [
        i
        for i, (_, _, text) in enumerate(lines)
        if _DATE.match(text.split(" ")[0]) and not _BALANCE_LINE.search(text)
    ]
    if not 1 <= row <= len(rows):
        return None
    at = rows[row - 1]
    top, bottom, text = lines[at]
    if _key(words)[:12] not in _key(text) or not _key(words):
        return None
    # The narration may go on in the lines below: they have no date and stand close to the row.
    for next_top, next_bottom, more in lines[at + 1 :]:
        if (
            _DATE.match(more.split(" ")[0])
            or next_top - bottom > _LINE_GAP + _PAD
            or _key(more) not in _key(words)
        ):
            break
        bottom = next_bottom
    return top, bottom


def draw_page(data: bytes, page_no: int, row: int, words: str) -> PageImageReport:
    """`row` 0 means that nothing is to be marked. A page that does not exist is an empty report."""
    document = pypdfium2.PdfDocument(data)
    try:
        pages = len(document)
        if not 1 <= page_no <= pages:
            return PageImageReport(pages=pages, png_base64=None, marked=False)
        picture = document[page_no - 1].render(scale=SCALE).to_pil().convert("RGB")
    finally:
        document.close()
    found = _find_row(data, page_no, row, words) if row else None
    if found is not None:
        top, bottom = (max(0, found[0] - _PAD) * SCALE, (found[1] + _PAD) * SCALE)
        box = (0, top, picture.width, bottom)
        picture.paste(MARK, box, Image.new("L", (picture.width, bottom - top), MARK_STRENGTH))
        ImageDraw.Draw(picture).rectangle(
            (SCALE, top, picture.width - SCALE, bottom), outline=MARK, width=SCALE
        )
    out = io.BytesIO()
    picture.save(out, "PNG")
    return PageImageReport(
        pages=pages,
        png_base64=base64.b64encode(out.getvalue()).decode("ascii"),
        marked=found is not None,
    )
