"""What is this PDF? The first thing Intake asks of a file, for a file nobody has labelled yet.

The same two locked child processes the agents' ingestion uses: the classifier's text (hidden text left out) and the
scanner. Nothing is stored. The answer names the type only when the classifier is sure; a bank statement counts as
sure when nothing else fits it, the same rule `IngestionService` uses, because banks print no common title.

Owner: Hansika
Layer: L2 (ingestion)
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from saakshya.contracts.enums import DocType
from saakshya.ingestion.child.parent import run_in_child
from saakshya.ingestion.child.results import ClassifyReport
from saakshya.ingestion.classify.rules import ACCEPT_MARGIN, classify_text
from saakshya.ingestion.scan.report import ScanReport
from saakshya.ingestion.validate.limits import IngestLimits

CLASSIFY_TASK: Final = "saakshya.ingestion.child.tasks:classify_pdf"
SCAN_TASK: Final = "saakshya.ingestion.child.tasks:scan_document"
_NAME = re.compile(
    r"^\s*(?:applicant name|account name|account holder|name of enterprise|name of the entity|legal name|name)"
    r"\s*:\s*([A-Za-z0-9][\x20-\x7e]{1,99})$",
    re.I | re.M,
)
_PERIOD = re.compile(
    r"^\s*(?:return period|financial period|statement period|period)\s*:\s*([0-9][0-9/ -]{7,9}[0-9])\s+to\s+([0-9][0-9/ -]{7,9}[0-9])\s*$",
    re.I | re.M,
)
_IFSC = re.compile(r"^[^\n]*\bIFSC\b[^\n]*?\b([A-Z]{4}0[A-Z0-9]{6})\b", re.M)
"""Only where the word IFSC stands before it: a payment line may carry the IFSC of somebody else's bank."""


@dataclass(frozen=True, slots=True)
class Identified:
    doc_type: DocType
    """`UNKNOWN` when no rule fits."""
    sure: bool
    points: int
    next_best: DocType | None = None
    next_points: int = 0
    pages: int | None = None
    name: str | None = None
    period: tuple[str, str] | None = None
    ifsc: str | None = None
    warnings: tuple[str, ...] = ()
    """Kinds of scan signals, and `SCAN_INCOMPLETE` when the scan could not look at everything."""
    error_code: str | None = None


def printed(pages: Sequence[str]) -> tuple[str | None, tuple[str, str] | None, str | None]:
    """The name, the period and the IFSC the document itself prints on its first pages."""
    text = "\n".join(pages)
    name, period, ifsc = _NAME.search(text), _PERIOD.search(text), _IFSC.search(text)
    return (
        " ".join(name[1].split()) if name else None,
        (period[1].strip(), period[2].strip()) if period else None,
        ifsc[1] if ifsc else None,
    )


def identify(data: bytes, limits: IngestLimits) -> Identified:
    read = run_in_child(CLASSIFY_TASK, data, limits=limits, result_model=ClassifyReport)
    if read.result is None:
        return Identified(DocType.UNKNOWN, False, 0, error_code=read.error_code or "E-ING-003")
    check = read.result.check
    if not check.ok or read.result.pages is None:
        code = "E-UPL-003" if check.encrypted else check.error_code or "E-UPL-002"
        return Identified(DocType.UNKNOWN, False, 0, error_code=code)
    found = classify_text(read.result.pages)
    name, period, ifsc = printed(read.result.pages)
    scan = run_in_child(SCAN_TASK, data, limits=limits, result_model=ScanReport).result
    warnings = [] if scan is None else [str(s.kind.value) for s in scan.signals]
    if scan is None or scan.incomplete:
        warnings.append("SCAN_INCOMPLETE")
    return Identified(
        doc_type=found.best,
        sure=found.accepted
        or (
            found.best is DocType.BANK_STATEMENT
            and (found.margin >= ACCEPT_MARGIN or found.second is None)
        ),
        points=found.confidence_pct,
        next_best=found.second,
        next_points=found.confidence_pct - found.margin if found.second else 0,
        pages=check.page_count,
        name=name,
        period=period,
        ifsc=ifsc,
        warnings=tuple(dict.fromkeys(warnings)),
    )


__all__ = ["Identified", "identify", "printed"]
