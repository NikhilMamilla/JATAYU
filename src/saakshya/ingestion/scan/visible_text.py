"""The visible text of the first pages of a PDF, for classification. Child process only (it uses pypdfium2).

It reads the page objects the scanner reads and leaves out every text object a hidden-text rule fires on (invisible
render mode, off page, clipped, tiny, squeezed, no contrast, covered), so a hidden "Statement of Account" cannot
steer the classifier. Text objects are put back into lines the way a person reads them: top to bottom, then left to
right, objects whose vertical centres are within `LINE_TOLERANCE_CPT` on one line.

A page that the reader cannot open raises `ScanError` (no message). The returned text goes to the classifier and
nowhere else: it is never logged, stored or put in an error. Whole centipoints only, no float.
"""

from __future__ import annotations

from typing import Final

from saakshya.ingestion.scan.config import ScanConfig
from saakshya.ingestion.scan.hidden import TextObj, hidden_hits
from saakshya.ingestion.scan.objects import read_pages

CLASSIFY_PAGES: Final = 3
"""How many pages the classifier reads (design note section 7: "first pages")."""
LINE_TOLERANCE_CPT: Final = 300
"""Two text objects whose vertical centres differ by at most 3 pt are on one line."""


def _centre(text: TextObj) -> int:
    return (text.bbox[1] + text.bbox[3]) // 2


def _lines(texts: list[TextObj]) -> list[str]:
    ordered = sorted(texts, key=lambda t: (-_centre(t), t.bbox[0], t.z))
    lines: list[list[TextObj]] = []
    for text in ordered:
        if lines and abs(_centre(lines[-1][0]) - _centre(text)) <= LINE_TOLERANCE_CPT:
            lines[-1].append(text)
        else:
            lines.append([text])
    return [
        " ".join(
            t.text.strip() for t in sorted(line, key=lambda t: (t.bbox[0], t.z)) if t.text.strip()
        )
        for line in lines
    ]


def visible_pages(
    data: bytes, *, max_pages: int, first: int = CLASSIFY_PAGES, config: ScanConfig | None = None
) -> tuple[str, ...]:
    """One string per page, for at most `first` pages: the visible lines, one per row of text."""
    config = config or ScanConfig()
    pages: list[str] = []
    for page in read_pages(data, max_pages=max_pages):
        if page.number > first:
            break
        visible = [t for t in page.texts if not hidden_hits(t, page.shapes, page.crop, config)]
        pages.append("\n".join(line for line in _lines(visible) if line))
    return tuple(pages)
