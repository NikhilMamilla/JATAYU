"""Words with positions from a PDF, through pdfplumber. Runs only in the child process.

Coordinates are converted at once to whole hundredths of a point (`cpt`), the same unit as the
`ingestion.scan` thresholds in config, because `ingestion` allows no `float` (T-VAL-14). Each page is
closed as soon as its words are read, so a 300 page file never holds 300 parsed pages. Every parser
library logger is silenced by `validate._quiet_libraries` (imported here), so a corrupt file cannot put
document fragments in a log.

A page is a `picture` when it has no words and one image covers more than half of it (design D8): a scan or
a photo. Nothing reads it (no OCR); the parser decides what that means for the document.

`extract_pages` raises `ExtractionError` (no message, nothing from the file) for any failure it can
tell is the file's fault. `MemoryError` is never converted: the child reports it as E-ING-002.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from itertools import pairwise
from typing import Any

import pdfplumber

from saakshya.ingestion.validate import _quiet_libraries  # noqa: F401  (silences parser logs)

CPT = 100  # hundredths of a point


class ExtractionError(Exception):
    """The file could not be read as a PDF with a text layer. Carries no detail on purpose."""


@dataclass(frozen=True, slots=True)
class Word:
    text: str
    x0: int
    x1: int
    top: int
    """Position of the word's top edge, measured down from the top of the page."""


@dataclass(frozen=True, slots=True)
class PageWords:
    number: int
    """1-based physical page number."""
    words: tuple[Word, ...]
    picture: bool = False
    """No words, and one image over more than half the page: a scan or a photo, never read."""


def _word(raw: dict[str, Any]) -> Word:
    return Word(
        text=str(raw["text"]),
        x0=round(raw["x0"] * CPT),
        x1=round(raw["x1"] * CPT),
        top=round(raw["top"] * CPT),
    )


def _cpt(value: Any) -> int:
    scaled: int = round(value * CPT)
    return scaled


_MAX_IMAGES = 200
"""More images than this on a page with no words: a picture, without measuring each one."""


def _is_picture(page: Any, words: tuple[Word, ...]) -> bool:
    """No words, and images that together cover more than half the page: one scan, or a scan stored as strips. Measured
    inside the page's own box (its corner need not be at 0, 0), overlaps counted once, in whole hundredths of a point."""
    if words or not page.images:
        return False
    if len(page.images) > _MAX_IMAGES:
        return True
    x0, top0, x1, bottom0 = (_cpt(v) for v in page.bbox)
    boxes = [
        (max(x0, _cpt(i["x0"])), max(top0, _cpt(i["top"])), min(x1, _cpt(i["x1"])), min(bottom0, _cpt(i["bottom"])))
        for i in page.images
    ]  # fmt: skip
    boxes = [b for b in boxes if b[2] > b[0] and b[3] > b[1]]
    xs = sorted({x for b in boxes for x in (b[0], b[2])})
    covered = 0
    for left, right in pairwise(xs):
        spans = sorted((b[1], b[3]) for b in boxes if b[0] <= left and b[2] >= right)
        tall, reach = 0, None
        for start, end in spans:
            if reach is None or start > reach:
                tall, reach = tall + end - start, end
            elif end > reach:
                tall, reach = tall + end - reach, end
        covered += (right - left) * tall
    return 2 * covered > (x1 - x0) * (bottom0 - top0)


def has_picture_page(data: bytes, *, first: int) -> bool:
    """Whether one of the first `first` pages is a picture. For the classifier, on a file whose first pages show no
    text: a scan or a photo is then named as such. Raises `ExtractionError` like `extract_pages`."""
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for page in pdf.pages[:first]:
                try:
                    words = tuple(_word(w) for w in page.extract_words())
                    if _is_picture(page, words):
                        return True
                finally:
                    page.close()
    except MemoryError:
        raise
    except Exception as error:
        raise ExtractionError from error
    return False


def extract_pages(data: bytes, *, max_pages: int) -> tuple[PageWords, ...]:
    """Words of every page, at most `max_pages` pages (more is refused, not truncated)."""
    pages: list[PageWords] = []
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            if len(pdf.pages) > max_pages:
                raise ExtractionError
            for number, page in enumerate(pdf.pages, start=1):
                try:
                    words = tuple(_word(w) for w in page.extract_words())
                    pages.append(PageWords(number, words, _is_picture(page, words)))
                finally:
                    page.close()
    except MemoryError:
        raise
    except ExtractionError:
        raise
    except Exception as error:
        raise ExtractionError from error
    return tuple(pages)
