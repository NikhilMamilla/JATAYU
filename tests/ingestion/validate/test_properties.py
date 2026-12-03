"""T-VAL-12 (property tests) and T-VAL-13 (truncation fuzz) for check_pdf_bytes and
decrypt_in_memory: no input makes them raise, and every result is internally consistent."""

from __future__ import annotations

import hashlib

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from tests.ingestion.conftest import make_pdf

from saakshya.ingestion.validate.file_checks import (
    FileCheckOutcome,
    FileCheckResult,
    check_pdf_bytes,
)
from saakshya.ingestion.validate.limits import IngestLimits
from saakshya.ingestion.validate.password import decrypt_in_memory

pytestmark = pytest.mark.unit

LIMITS = IngestLimits()

# Written out by hand from CCR-001 item 10, not imported from the module under test.
EXPECTED_CODE = {
    FileCheckOutcome.OK: None,
    FileCheckOutcome.EMPTY: "E-UPL-002",
    FileCheckOutcome.TOO_LARGE: "E-UPL-005",
    FileCheckOutcome.NOT_PDF: "E-UPL-002",
    FileCheckOutcome.TRUNCATED_OR_CORRUPT: "E-UPL-004",
    FileCheckOutcome.ENCRYPTED: "E-UPL-003",
    FileCheckOutcome.TOO_MANY_PAGES: "E-UPL-005",
}

VALID_PDF = make_pdf(pages=2)
ENCRYPTED_PDF = make_pdf(pages=1, encrypt_password="synthetic-pw")

PROPERTY_SETTINGS = settings(
    max_examples=300, deadline=None, suppress_health_check=[HealthCheck.too_slow]
)


def assert_consistent(result: FileCheckResult, data: bytes) -> None:
    assert result.sha256 == hashlib.sha256(data).hexdigest()
    assert result.size_bytes == len(data)
    assert result.ok is (result.outcome is FileCheckOutcome.OK)
    assert result.error_code == EXPECTED_CODE[result.outcome]
    assert result.encrypted is (result.outcome is FileCheckOutcome.ENCRYPTED)
    if result.outcome in (FileCheckOutcome.OK, FileCheckOutcome.TOO_MANY_PAGES):
        assert result.page_count is not None
        assert result.page_count >= 1
    else:
        assert result.page_count is None


pdf_shaped = st.builds(
    lambda body, tail: b"%PDF-" + body + b"%%EOF" + tail,
    st.binary(max_size=2048),
    st.binary(max_size=16),
)


@st.composite
def mutated_valid_pdf(draw: st.DrawFn) -> bytes:
    data = bytearray(VALID_PDF)
    for _ in range(draw(st.integers(min_value=1, max_value=8))):
        index = draw(st.integers(min_value=0, max_value=len(data) - 1))
        data[index] = draw(st.integers(min_value=0, max_value=255))
    return bytes(data)


@PROPERTY_SETTINGS
@given(st.binary(max_size=4096))
def test_val_12_arbitrary_bytes_never_raise(data: bytes) -> None:
    assert_consistent(check_pdf_bytes(data, LIMITS), data)


@PROPERTY_SETTINGS
@given(pdf_shaped)
def test_val_12_pdf_shaped_bytes_never_raise(data: bytes) -> None:
    # These pass the magic and %%EOF checks, so they reach pypdf.
    assert_consistent(check_pdf_bytes(data, LIMITS), data)


@PROPERTY_SETTINGS
@given(mutated_valid_pdf())
def test_val_12_corrupted_valid_pdf_never_raises(data: bytes) -> None:
    assert_consistent(check_pdf_bytes(data, LIMITS), data)


@PROPERTY_SETTINGS
@given(st.binary(max_size=4096), st.integers(min_value=1, max_value=4096))
def test_val_12_size_limit_is_exact(data: bytes, max_file_bytes: int) -> None:
    result = check_pdf_bytes(data, IngestLimits(max_file_bytes=max_file_bytes))
    assert_consistent(result, data)
    assert (result.outcome is FileCheckOutcome.TOO_LARGE) is (len(data) > max_file_bytes)


@PROPERTY_SETTINGS
@given(st.one_of(st.binary(max_size=2048), pdf_shaped, mutated_valid_pdf()), st.text(max_size=40))
def test_val_12_decrypt_never_raises(data: bytes, password: str) -> None:
    result = decrypt_in_memory(data, password)
    assert result.ok is (result.error_code is None)
    assert result.error_code in (None, "E-UPL-003", "E-UPL-004")
    assert (result.decrypted_bytes is not None) is result.ok


def _complete_from(data: bytes) -> int:
    """Smallest prefix length that still contains the whole final `%%EOF` marker."""
    return data.rindex(b"%%EOF") + len(b"%%EOF")


@pytest.mark.parametrize(
    ("label", "data", "full_outcome"),
    [
        ("one page", make_pdf(pages=1), FileCheckOutcome.OK),
        ("three pages", make_pdf(pages=3), FileCheckOutcome.OK),
        ("uncompressed", make_pdf(pages=2, compress=False), FileCheckOutcome.OK),
        ("encrypted", ENCRYPTED_PDF, FileCheckOutcome.ENCRYPTED),
    ],
)
def test_val_13_every_prefix(label: str, data: bytes, full_outcome: FileCheckOutcome) -> None:
    """Every prefix, not a sample: these files are a few kB. Expected outcomes by hand:
    length 0 is EMPTY; lengths 1..4 cannot hold the 5-byte magic so are NOT_PDF; anything that
    cuts into or before the final `%%EOF` is TRUNCATED_OR_CORRUPT; only prefixes that keep the
    whole final marker (the file minus at most its trailing newline) reach the full outcome."""
    complete_from = _complete_from(data)
    assert len(data) - complete_from <= 2, label  # only a line ending follows the marker
    for n in range(len(data) + 1):
        prefix = data[:n]
        result = check_pdf_bytes(prefix, LIMITS)
        assert_consistent(result, prefix)
        if n == 0:
            expected = FileCheckOutcome.EMPTY
        elif n < 5:
            expected = FileCheckOutcome.NOT_PDF
        elif n < complete_from:
            expected = FileCheckOutcome.TRUNCATED_OR_CORRUPT
        else:
            expected = full_outcome
        assert result.outcome is expected, (label, n, len(data))
