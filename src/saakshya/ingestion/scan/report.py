"""What the scan child sends back: strict models the parent re-validates (R-ING-01).

No PDF library here: the parent imports this module. The child fills a `ScanReport`; the parent validates it
and turns it into contract `ScanSignal`s with `to_scan_signals` (`signals.py`).

`incomplete` is how a scan says what it could not look at. A scan with a non-empty `incomplete` is NOT a clean
scan: nothing downstream may read "no signals" as "nothing hidden" unless `incomplete` is empty.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from saakshya.contracts.enums import Severity
from saakshya.contracts.ports import ScanSignalKind

Section = Literal[
    "PAGES",  # the page objects could not be read (hidden text and phrase rules did not run)
    "OPEN",  # pypdf could not open the file (the structure sections did not run)
    "JAVASCRIPT",
    "EMBEDDED",
    "REVISIONS",
    "METADATA",
    "TRUNCATED",  # a page had more signals than the cap, so some are missing
]

MAX_SIGNALS_PER_PAGE = 900
"""An evidence row ordinal is at most 999 on a page; the scan stops well below that and says so."""


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)


class ScanSignalDraft(_Model):
    """One signal as the child saw it, before it has an id or a document."""

    kind: ScanSignalKind
    detector_id: Annotated[str, Field(min_length=1, max_length=64, pattern=r"^[a-z0-9._]+$")]
    severity: Severity
    page: Annotated[int, Field(ge=0, le=999)]
    """1-based page, or 0 for the whole document."""
    bbox_cpt: tuple[int, int, int, int] | None
    detail: Annotated[str, Field(max_length=200)]
    """A fixed sentence, never document text."""


class ScanReport(_Model):
    signals: tuple[ScanSignalDraft, ...]
    incomplete: tuple[Section, ...]

    @property
    def complete(self) -> bool:
        return not self.incomplete
