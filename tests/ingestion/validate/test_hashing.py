"""hashing: expected digests are the published SHA-256 test vectors, written out by hand."""

from __future__ import annotations

import pytest

from saakshya.ingestion.validate.hashing import doc_short, is_sha256_hex, sha256_hex, verify_chunk

pytestmark = pytest.mark.unit

# FIPS 180-2 / well-known vectors.
EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
ABC_SHA256 = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_sha256_hex_known_vectors() -> None:
    assert sha256_hex(b"") == EMPTY_SHA256
    assert sha256_hex(b"abc") == ABC_SHA256


def test_sha256_hex_is_lowercase() -> None:
    assert sha256_hex(b"abc") == sha256_hex(b"abc").lower()


# T-VAL-10
@pytest.mark.parametrize(
    ("data", "expected", "result"),
    [
        (b"abc", ABC_SHA256, True),
        (b"abc", ABC_SHA256.upper(), True),  # hex is case-insensitive
        (b"", EMPTY_SHA256, True),  # an empty chunk has a well-defined digest
        (b"abd", ABC_SHA256, False),  # wrong data
        (b"abc", EMPTY_SHA256, False),  # wrong hash
        (b"abc", ABC_SHA256[:-1], False),  # 63 characters
        (b"abc", ABC_SHA256 + "0", False),  # 65 characters
        (b"abc", "", False),
        (b"abc", " " + ABC_SHA256, False),  # surrounding whitespace is not a digest
        (b"abc", ABC_SHA256 + "\n", False),
        (b"abc", "g" + ABC_SHA256[1:], False),  # non-hex letter
        # fullwidth digit U+FF10 instead of the first "b": a lookalike, not ASCII hex
        (b"abc", "\uff10" + ABC_SHA256[1:], False),
    ],
)
def test_verify_chunk(data: bytes, expected: str, result: bool) -> None:
    assert verify_chunk(data, expected) is result


def test_is_sha256_hex_rejects_arabic_indic_digits() -> None:
    # U+0660..U+0669 are Unicode digits (str.isdigit() is True) but not hex.
    assert is_sha256_hex("\u0660" * 64) is False
    assert is_sha256_hex("a" * 64) is True


def test_doc_short_is_first_six_hex_uppercase() -> None:
    assert doc_short(ABC_SHA256) == "BA7816"
    assert doc_short(ABC_SHA256.upper()) == "BA7816"
    assert doc_short(EMPTY_SHA256) == "E3B0C4"


@pytest.mark.parametrize("bad", ["", "abc", ABC_SHA256[:-1], "z" * 64])
def test_doc_short_rejects_non_digests(bad: str) -> None:
    with pytest.raises(ValueError):
        doc_short(bad)
