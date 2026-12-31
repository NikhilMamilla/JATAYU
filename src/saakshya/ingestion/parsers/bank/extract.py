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


def _is_picture(page: Any, words: tuple[Word, ...]) -> bool:
    """No words and one image covering more than half the page, in whole hundredths of a point (no float kept)."""
    if words:
        return False
    width, height = _cpt(page.width), _cpt(page.height)
    for image in page.images:
        left, right = max(0, _cpt(image["x0"])), min(width, _cpt(image["x1"]))
        top, bottom = max(0, _cpt(image["top"])), min(height, _cpt(image["bottom"]))
        if right > left and bottom > top and 2 * (right - left) * (bottom - top) > width * height:
            return True
    return False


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
