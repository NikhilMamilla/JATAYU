"""T-VAL-11: sanitize_display_name. Expected outputs are written by hand from the rules in the
module docstring."""

from __future__ import annotations

import pytest

from saakshya.ingestion.validate.filename import sanitize_display_name

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("statement.pdf", "statement.pdf"),
        ("../../etc/passwd", "passwd"),
        ("C:\\Windows\\evil.pdf", "evil.pdf"),
        ("a/b\\c/d.pdf", "d.pdf"),
        ("folder/", "document.pdf"),  # nothing after the last separator
        ("invoice\u202egnp.pdf", "invoicegnp.pdf"),  # right-to-left override removed
        ("in\u2066voice\u2069.pdf", "invoice.pdf"),  # bidi isolates removed
        ("bad\x00name.pdf", "badname.pdf"),  # NUL removed
        ("tab\there\nnew.pdf", "tab here new.pdf"),  # control whitespace collapses to a space
        ("zero\u200bwidth.pdf", "zerowidth.pdf"),  # zero-width space removed
        ("\ufeffbom.pdf", "bom.pdf"),  # byte-order mark removed
        ("  many    spaces  .pdf ", "many spaces .pdf"),
        ("...", "document.pdf"),  # only dots
        (".hidden.pdf", "hidden.pdf"),  # leading dot stripped
        (". . .x.pdf", "x.pdf"),  # leading dots and spaces stripped
        ("", "document.pdf"),
        ("   ", "document.pdf"),
        ("\x00\x01\x02", "document.pdf"),
        ("बैंक विवरण.pdf", "बैंक विवरण.pdf"),  # Devanagari name kept
        # Cyrillic VE, A, EN, KA (look like Latin "BAHK"): visible letters, kept for display
        ("\u0412\u0410\u041d\u041a.pdf", "\u0412\u0410\u041d\u041a.pdf"),
        # fullwidth A, B, C: kept (NFC, not NFKC)
        ("\uff21\uff22\uff23.pdf", "\uff21\uff22\uff23.pdf"),
        ("cafe\u0301.pdf", "caf\u00e9.pdf"),  # NFC composes e + combining acute
    ],
)
def test_sanitize_display_name(raw: str, expected: str) -> None:
    assert sanitize_display_name(raw) == expected


def test_long_name_is_truncated_to_100_keeping_extension() -> None:
    result = sanitize_display_name("x" * 500 + ".pdf")
    assert result == "x" * 96 + ".pdf"
    assert len(result) == 100


def test_long_name_without_extension_is_cut_at_100() -> None:
    assert sanitize_display_name("y" * 500) == "y" * 100


def test_long_extension_is_not_treated_as_extension() -> None:
    raw = "a" * 95 + "." + "b" * 20  # 116 characters; "extension" is 20 > 10 characters
    assert sanitize_display_name(raw) == raw[:100]


def test_name_of_exactly_100_characters_is_unchanged() -> None:
    raw = "z" * 96 + ".pdf"
    assert sanitize_display_name(raw) == raw


def test_lone_surrogate_is_removed() -> None:
    assert sanitize_display_name("a\ud800b.pdf") == "ab.pdf"


@pytest.mark.parametrize(
    "raw", ["../../etc/passwd", "C:\\x\\y.pdf", "a\x00/b", "\u202e/..", "x" * 1000]
)
def test_result_never_contains_separators_or_controls(raw: str) -> None:
    result = sanitize_display_name(raw)
    assert "/" not in result
    assert "\\" not in result
    assert all(ch.isprintable() for ch in result)
    assert 0 < len(result) <= 100
