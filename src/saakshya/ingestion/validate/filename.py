"""Display-name sanitiser for uploaded files.

FOR DISPLAY ONLY. A client file name is never used for any filesystem path: originals are stored by
SHA-256. PENDING CCR-001 Q1: whether the sanitised name may be stored at all (today the contract
keeps only `original_name_hash_only`). The function below does not depend on that answer.
"""

from __future__ import annotations

import unicodedata

MAX_DISPLAY_NAME_CHARS = 100
DEFAULT_DISPLAY_NAME = "document.pdf"
_MAX_EXTENSION_CHARS = 10

# Unicode categories removed outright: Cc control characters (NUL, ESC, ...), Cf format characters
# (bidirectional overrides and isolates such as U+202E, zero-width spaces and joiners, the BOM),
# Cs lone surrogates. A name is display text, so losing an invisible joiner is acceptable; letting
# U+202E reorder "invoice<RLO>gnp.pdf" into "invoicefdp.png" on screen is not.
_REMOVED_CATEGORIES = frozenset({"Cc", "Cf", "Cs"})


def sanitize_display_name(name: str) -> str:
    """Return a safe display name for `name`. Never raises for any `str`.

    Steps, in order: NFC-normalise; keep only the last path component (both `/` and `\\` are
    separators); turn whitespace characters into spaces; remove Cc/Cf/Cs characters; collapse every run of Unicode whitespace to one space
    and trim; strip leading dots; truncate to 100 characters keeping a short extension; an empty
    result becomes "document.pdf". Visible non-ASCII letters (including lookalikes) are kept:
    this is a label for a human, not an identifier.
    """
    text = unicodedata.normalize("NFC", name)
    text = text.replace("\\", "/").rsplit("/", 1)[-1]
    # Whitespace controls (tab, newline, ...) become spaces first, so they separate words instead
    # of gluing them together when the remaining control characters are removed.
    text = "".join(" " if ch.isspace() else ch for ch in text)
    text = "".join(ch for ch in text if unicodedata.category(ch) not in _REMOVED_CATEGORIES)
    text = " ".join(text.split())
    text = text.lstrip(". ")
    text = _truncate_keeping_extension(text)
    return text or DEFAULT_DISPLAY_NAME


def _truncate_keeping_extension(text: str) -> str:
    if len(text) <= MAX_DISPLAY_NAME_CHARS:
        return text
    stem, dot, ext = text.rpartition(".")
    if dot and stem and 0 < len(ext) <= _MAX_EXTENSION_CHARS:
        keep = MAX_DISPLAY_NAME_CHARS - len(ext) - 1
        return stem[:keep].rstrip() + "." + ext
    return text[:MAX_DISPLAY_NAME_CHARS].rstrip()
