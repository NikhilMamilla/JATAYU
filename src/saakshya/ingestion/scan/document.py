"""Scan one PDF: hidden text, injection phrases, zero-width and mixed-script text, and the file's structure.

Child process only (it imports pypdfium2 and pypdf through `objects` and `structure_signals`).

`scan_pdf` never raises (except `MemoryError`, which the child reports as E-ING-002) and always returns a
`ScanReport`. What it could not look at is named in `incomplete`: an unreadable page tree is `PAGES`, a file
pypdf cannot open is `OPEN`, a section that failed is named, and a page with more signals than the cap is
`TRUNCATED`. A report with anything in `incomplete` is not a clean scan.

Every `detail` is one of the fixed sentences below, never text from the document. Severities follow the accepted
table (CCR-001 Addendum C.3): the visible-page hiding tricks MEDIUM, invisible text over an image LOW (a scan's
text layer), zero-width / mixed-script and injection phrases LOW, JavaScript MEDIUM, everything about metadata LOW.
"""

from __future__ import annotations

from typing import Final

from saakshya.contracts.enums import Severity
from saakshya.contracts.ports import ScanSignalKind
from saakshya.ingestion.scan import text_rules
from saakshya.ingestion.scan.config import ScanConfig
from saakshya.ingestion.scan.hidden import hidden_hits
from saakshya.ingestion.scan.objects import ScanError, read_pages
from saakshya.ingestion.scan.report import (
    MAX_SIGNALS_PER_PAGE,
    ScanReport,
    ScanSignalDraft,
    Section,
)
from saakshya.ingestion.scan.structure_signals import structure_signals

DETAIL_BY_RULE: Final = {
    "invisible": "text is drawn in an invisible render mode",
    "offpage": "text lies outside the visible page area",
    "clipped": "text is clipped away entirely",
    "tiny": "text is smaller than a reader can see",
    "squeezed": "text is squeezed too narrow to read",
    "contrast": "text has almost no contrast against its background",
    "covered": "text lies under a later opaque shape",
}
DETAIL_PHRASE: Final = "an instruction-like phrase is present in the page text"
DETAIL_FORMAT: Final = "text contains zero-width or other invisible format characters"
DETAIL_MIXED: Final = "a word mixes Latin letters with Cyrillic, Greek or Devanagari letters"
_TEXT_DETAIL: Final = {"zero_width": DETAIL_FORMAT, "mixed_script": DETAIL_MIXED}


def scan_pdf(data: bytes, *, config: ScanConfig | None = None, max_pages: int = 300) -> ScanReport:
    """Run every scan rule on `data`. See the module docstring for what `incomplete` means."""
    config = config or ScanConfig()
    by_page: dict[int, list[ScanSignalDraft]] = {}
    incomplete: list[Section] = []

    try:
        for page in read_pages(data, max_pages=max_pages):
            found = by_page.setdefault(page.number, [])
            for text in page.texts:
                for hit in hidden_hits(text, page.shapes, page.crop, config):
                    found.append(
                        ScanSignalDraft(
                            kind=hit.kind,
                            detector_id=hit.detector_id,
                            severity=hit.severity,
                            page=page.number,
                            bbox_cpt=text.bbox,
                            detail=DETAIL_BY_RULE[hit.rule],
                        )
                    )
                for rule in text_rules.phrase_hits(text.text):
                    found.append(
                        ScanSignalDraft(
                            kind=ScanSignalKind.INJECTION_PHRASE,
                            detector_id=text_rules.phrase_detector_id(rule),
                            severity=Severity.LOW,
                            page=page.number,
                            bbox_cpt=text.bbox,
                            detail=DETAIL_PHRASE,
                        )
                    )
                for finding in text_rules.format_or_mixed_script(text.text):
                    found.append(
                        ScanSignalDraft(
                            kind=ScanSignalKind.ZERO_WIDTH_OR_HOMOGLYPH,
                            detector_id=text_rules.DETECTOR_BY_FINDING[finding],
                            severity=Severity.LOW,
                            page=page.number,
                            bbox_cpt=text.bbox,
                            detail=_TEXT_DETAIL[finding],
                        )
                    )
    except ScanError:
        incomplete.append("PAGES")  # the pages could not be read: the rules above did not run

    structure = structure_signals(data)
    for raw in structure.signals:
        by_page.setdefault(raw.page, []).append(
            ScanSignalDraft(
                kind=raw.kind,
                detector_id=raw.detector_id,
                severity=raw.severity,
                page=raw.page,
                bbox_cpt=None,
                detail=raw.detail,
            )
        )
    incomplete += structure.incomplete

    signals: list[ScanSignalDraft] = []
    truncated = False
    for page_number in sorted(by_page):
        page_signals = by_page[page_number]
        if len(page_signals) > MAX_SIGNALS_PER_PAGE:
            truncated = True
        signals += page_signals[:MAX_SIGNALS_PER_PAGE]
    if truncated:
        incomplete.append("TRUNCATED")
    return ScanReport(signals=tuple(signals), incomplete=tuple(incomplete))
