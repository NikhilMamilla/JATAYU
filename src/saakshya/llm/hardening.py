"""Prompt-injection hardening helpers (design: docs/architecture/llm/llm_layer_design.md 6.1).

Owner: Saket. Allowed imports: standard library only. Status: IMPLEMENTED (Week 1, helpers only).

Documents are DATA. Any text taken from a document enters a prompt only inside a delimited data
block. Inside the block every `<` and `>` is replaced by an HTML entity, so no text in a document
can ever contain the closing delimiter or fake a new block. Over-long data is cut with an explicit
marker, never silently. This reduces risk; it is not a guarantee (the red-team suite tests it).
"""

from __future__ import annotations

import re
from typing import Final

DATA_OPEN: Final = "<<<DOC_DATA"
DATA_CLOSE: Final = "<<<END_DOC_DATA>>>"
TRUNCATION_MARKER: Final = "[...TRUNCATED BY SYSTEM...]"
MAX_DATA_CHARS: Final = 2000
_EV_ID_RE: Final = re.compile(r"^ev:[0-9A-Fa-f]{6}:[A-Z]:p\d{3,}:r\d{3,}$")
_CONTROL_RE: Final = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class HardeningError(ValueError):
    """The input cannot be placed in a prompt safely (bad evidence id)."""


def escape_data(text: str) -> str:
    """Neutralise delimiters and control characters in untrusted text."""
    cleaned = _CONTROL_RE.sub(" ", text)
    return cleaned.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def wrap_doc_data(ev_id: str, text: str, max_chars: int = MAX_DATA_CHARS) -> str:
    """Return the delimited data block for one piece of document text.

    Raises `HardeningError` if `ev_id` is not a well-formed evidence id (an attacker-chosen id
    must not be able to break out of the opening tag).
    """
    if not _EV_ID_RE.fullmatch(ev_id):
        raise HardeningError("evidence id is not well formed")
    body = escape_data(text)
    if len(body) > max_chars:
        body = body[:max_chars] + " " + TRUNCATION_MARKER
    return f'{DATA_OPEN} id="{ev_id}">\n{body}\n{DATA_CLOSE}'
