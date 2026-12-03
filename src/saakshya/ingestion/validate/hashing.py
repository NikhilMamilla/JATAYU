"""SHA-256 helpers for uploaded files and chunks. Pure functions, no I/O."""

from __future__ import annotations

import hashlib
import hmac
import re

from saakshya.contracts.ids import make_ev_id, parse_ev_id

_SHA256_HEX_RE = re.compile(r"[0-9a-fA-F]{64}", re.ASCII)


def sha256_hex(data: bytes) -> str:
    """Lowercase hex SHA-256 of `data` (the form `Document.sha256` requires)."""
    return hashlib.sha256(data).hexdigest()


def is_sha256_hex(value: str) -> bool:
    """True if `value` is exactly 64 ASCII hex characters (either case, no whitespace)."""
    return _SHA256_HEX_RE.fullmatch(value) is not None


def verify_chunk(data: bytes, expected_sha256: str) -> bool:
    """True if `data` hashes to `expected_sha256`.

    Hex is case-insensitive, so upper- and lowercase forms of the right digest both match. Anything
    that is not exactly 64 ASCII hex characters (wrong length, surrounding whitespace, non-ASCII
    lookalike digits) returns False; it never raises. The comparison is constant-time.
    """
    if not is_sha256_hex(expected_sha256):
        return False
    return hmac.compare_digest(sha256_hex(data), expected_sha256.lower())


def doc_short(sha256: str) -> str:
    """The 6-character uppercase `doc_short` used inside evidence ids.

    Derived through `contracts.ids` (`make_ev_id` then `parse_ev_id`) so the rule has one owner.
    Raises `ValueError` if `sha256` is not a 64-character hex digest; callers pass a digest this
    module computed, never document data.
    """
    return parse_ev_id(make_ev_id(sha256, "P", 0, 0)).doc_short
