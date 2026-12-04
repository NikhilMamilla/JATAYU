"""Hard limits for file validation and parsing.

The defaults mirror the approved spec and the `ingestion:` block of `config/app.yaml`; will be loaded
from config/app.yaml in Week 2. Ingestion may not import a config loader from another layer, so the
caller (upload router or orchestrator) builds `IngestLimits` from config and passes it in (CCR-001
decisions item 13). The two structure caps below are in `config/app.yaml` with the values spike S1
proposed and Nikhil accepted (CCR-001 Addendum B.1 and B.2); config still marks them provisional until the
freeze.

No other module in ingestion may hard-code any of these numbers.
"""

from __future__ import annotations

from dataclasses import dataclass, fields


@dataclass(frozen=True, slots=True)
class IngestLimits:
    """All values are `int`. Construction raises `ValueError` for a non-int or out-of-range value:
    a bad limit is a configuration error, never something a document can cause."""

    max_file_bytes: int = 25 * 1024 * 1024
    max_pages: int = 300
    parse_timeout_s: int = 120
    ocr_page_timeout_s: int = 30
    """Per-page OCR child timeout (CCR-001 Addendum D.1). Not enforced by any code yet (Week 2 child wrapper)."""
    parse_memory_bytes: int = 2 * 1024**3
    ocr_dpi: int = 300
    ocr_min_confidence: int = 70
    """Integer percentage, 0 to 100."""
    max_password_attempts: int = 3
    # Spike S1 values, accepted in CCR-001 Addendum B.1/B.2. Not enforced by any code yet (Week 2:
    # the child-process parse wrapper enforces them).
    max_decompressed_stream_bytes: int = 128 * 1024 * 1024
    """Largest decoded size of any single stream: content, image, font or embedded file
    (decompression-bomb guard). 128 MiB: a legitimate A4 600 dpi RGB page image decodes to
    104,410,404 bytes (S1)."""
    max_pdf_objects: int = 200_000
    """Largest number of indirect objects in one file (pathological-structure guard)."""

    def __post_init__(self) -> None:
        for f in fields(self):
            value = getattr(self, f.name)
            # bool is a subclass of int; a True/False limit is always a configuration mistake.
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"IngestLimits.{f.name} must be an int")
            if value < 1:
                raise ValueError(f"IngestLimits.{f.name} must be >= 1")
        if self.ocr_min_confidence > 100:
            raise ValueError("IngestLimits.ocr_min_confidence must be in 1..100")
