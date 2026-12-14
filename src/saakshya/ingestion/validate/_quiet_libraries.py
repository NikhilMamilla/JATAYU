"""Silence third-party parser loggers, once, at import time.

Why: on corrupt input pypdf logs fragments of the document itself, e.g.
`PdfReadError("Invalid Elementary Object starting with b'\\x9a' @222: b' obj\\n<<\\n/Contents ...")`,
through `pypdf.*` loggers that propagate to the root logger. Document content must never reach a log
(P6 / S-5). Every parse failure is already reported as a typed result with a fixed generic detail, so
these library messages carry nothing we need.

Rule (docs/architecture/ingestion/ingestion.md, section 6): every parser or OCR library logger that
ingestion uses is added to `SILENCED_LOGGERS`: no propagation, a NullHandler, level CRITICAL. This is
module-level configuration, not per call, so it cannot be forgotten on one code path.
"""

from __future__ import annotations

import logging

SILENCED_LOGGERS: tuple[str, ...] = ("pypdf", "pdfplumber", "pdfminer")


def _silence(name: str) -> None:
    logger = logging.getLogger(name)
    logger.propagate = False
    logger.setLevel(logging.CRITICAL)
    # Exact type, not isinstance: test runners attach their own NullHandler subclasses to
    # non-propagating loggers, and those must not stop ours from being added.
    if not any(type(h) is logging.NullHandler for h in logger.handlers):
        logger.addHandler(logging.NullHandler())


for _name in SILENCED_LOGGERS:
    _silence(_name)
