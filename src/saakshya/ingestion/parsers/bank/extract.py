"""Words with positions from a PDF, through pdfplumber. Runs only in the child process.

Coordinates are converted at once to whole hundredths of a point (`cpt`), the same unit as the
`ingestion.scan` thresholds in config, because `ingestion` allows no `float` (T-VAL-14). Each page is
closed as soon as its words are read, so a 300 page file never holds 300 parsed pages. Every parser
library logger is silenced by `validate._quiet_libraries` (imported here), so a corrupt file cannot put
document fragments in a log.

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


def _word(raw: dict[str, Any]) -> Word:
    return Word(
        text=str(raw["text"]),
        x0=round(raw["x0"] * CPT),
        x1=round(raw["x1"] * CPT),
        top=round(raw["top"] * CPT),
    )


def extract_pages(data: bytes, *, max_pages: int) -> tuple[PageWords, ...]:
    """Words of every page, at most `max_pages` pages (more is refused, not truncated)."""
    pages: list[PageWords] = []
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            if len(pdf.pages) > max_pages:
                raise ExtractionError
            for number, page in enumerate(pdf.pages, start=1):
                try:
                    pages.append(PageWords(number, tuple(_word(w) for w in page.extract_words())))
                finally:
                    page.close()
    except MemoryError:
        raise
    except ExtractionError:
        raise
    except Exception as error:
        raise ExtractionError from error
    return tuple(pages)
