"""T-VAL-01..09: check_pdf_bytes. Error codes are written out here as literals rather than read
from `ERROR_CATALOGUE`, so a validator that picks the wrong catalogue entry fails the test."""

from __future__ import annotations

import hashlib
import io
from typing import Any

import pytest
from pypdf import PdfReader, PdfWriter
from tests.ingestion.conftest import make_pdf

from saakshya.ingestion.validate import file_checks
from saakshya.ingestion.validate.file_checks import (
    DETAIL_BY_OUTCOME,
    FileCheckOutcome,
    check_pdf_bytes,
)
from saakshya.ingestion.validate.limits import IngestLimits

pytestmark = pytest.mark.unit

LIMITS = IngestLimits()
EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


def test_val_01_valid_one_page_pdf() -> None:
    data = make_pdf(pages=1)
    result = check_pdf_bytes(data, LIMITS)
    assert result.ok is True
    assert result.outcome is FileCheckOutcome.OK
    assert result.error_code is None
    assert result.sha256 == hashlib.sha256(data).hexdigest()
    assert result.size_bytes == len(data)
    assert result.page_count == 1
    assert result.encrypted is False


def test_val_01b_valid_three_page_pdf_counts_pages() -> None:
    assert check_pdf_bytes(make_pdf(pages=3), LIMITS).page_count == 3


def test_val_02_empty_bytes() -> None:
    result = check_pdf_bytes(b"", LIMITS)
    assert result.outcome is FileCheckOutcome.EMPTY
    assert result.ok is False
    assert result.error_code == "E-UPL-007"  # dedicated empty-file code (CCR-001 decisions item 10)
    assert result.sha256 == EMPTY_SHA256
    assert result.size_bytes == 0
    assert result.page_count is None


def test_val_03_text_named_pdf_is_not_pdf() -> None:
    # The file name "x.pdf" is never passed in: check_pdf_bytes has no name parameter at all.
    result = check_pdf_bytes(b"hello", LIMITS)
    assert result.outcome is FileCheckOutcome.NOT_PDF
    assert result.error_code == "E-UPL-002"
    assert result.sha256 == "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
    assert result.size_bytes == 5


def test_val_04_truncated_to_60_percent() -> None:
    data = make_pdf(pages=2)
    truncated = data[: len(data) * 60 // 100]
    result = check_pdf_bytes(truncated, LIMITS)
    assert result.outcome is FileCheckOutcome.TRUNCATED_OR_CORRUPT
    assert result.error_code == "E-UPL-004"
    assert result.size_bytes == len(truncated)


def test_val_05_eof_marker_removed() -> None:
    data = make_pdf(pages=1)
    assert data.count(b"%%EOF") == 1
    result = check_pdf_bytes(data.replace(b"%%EOF", b""), LIMITS)
    assert result.outcome is FileCheckOutcome.TRUNCATED_OR_CORRUPT
    assert result.error_code == "E-UPL-004"


def test_val_05b_eof_present_but_structure_garbage() -> None:
    result = check_pdf_bytes(b"%PDF-1.7\n garbage \n%%EOF\n", LIMITS)
    assert result.outcome is FileCheckOutcome.TRUNCATED_OR_CORRUPT
    assert result.error_code == "E-UPL-004"


def test_val_06_encrypted_pdf_is_reported_not_read() -> None:
    data = make_pdf(pages=2, encrypt_password="synthetic-pw-1")
    result = check_pdf_bytes(data, LIMITS)
    assert result.outcome is FileCheckOutcome.ENCRYPTED
    assert result.error_code == "E-UPL-003"
    assert result.encrypted is True
    assert result.page_count is None  # pages are not read for an encrypted file
    assert result.sha256 == hashlib.sha256(data).hexdigest()


def test_val_07_too_large_is_rejected_before_parsing(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[object] = []

    def spy(*args: object, **kwargs: object) -> None:
        calls.append(args)
        raise AssertionError("pypdf must not be invoked for an oversized file")

    monkeypatch.setattr(file_checks, "PdfReader", spy)
    data = make_pdf(pages=1)
    result = check_pdf_bytes(data, IngestLimits(max_file_bytes=len(data) - 1))
    assert result.outcome is FileCheckOutcome.TOO_LARGE
    assert result.error_code == "E-UPL-005"
    assert result.size_bytes == len(data)
    assert calls == []


def test_val_07b_exactly_at_size_limit_is_allowed() -> None:
    data = make_pdf(pages=1)
    assert check_pdf_bytes(data, IngestLimits(max_file_bytes=len(data))).ok is True


def test_val_08_too_many_pages() -> None:
    result = check_pdf_bytes(make_pdf(pages=3), IngestLimits(max_pages=2))
    assert result.outcome is FileCheckOutcome.TOO_MANY_PAGES
    assert result.error_code == "E-UPL-005"
    assert result.page_count == 3


def test_val_08b_exactly_at_page_limit_is_allowed() -> None:
    assert check_pdf_bytes(make_pdf(pages=2), IngestLimits(max_pages=2)).ok is True


@pytest.mark.parametrize("prefix", [b" ", b"\x00", b"\xef\xbb\xbf", b"\n"])
def test_val_09_header_not_at_offset_zero(prefix: bytes) -> None:
    result = check_pdf_bytes(prefix + make_pdf(pages=1), LIMITS)
    assert result.outcome is FileCheckOutcome.NOT_PDF
    assert result.error_code == "E-UPL-002"


@pytest.mark.parametrize("header", [b"%pdf-1.7", b"%PDF", b"PDF-1.7", b"%PD"])
def test_val_09b_malformed_magic(header: bytes) -> None:
    assert check_pdf_bytes(header + b"\n%%EOF", LIMITS).outcome is FileCheckOutcome.NOT_PDF


def test_eof_outside_the_last_1024_bytes_is_truncated() -> None:
    data = make_pdf(pages=1) + b"\n" + b"0" * 1024
    assert check_pdf_bytes(data, LIMITS).outcome is FileCheckOutcome.TRUNCATED_OR_CORRUPT


def test_zero_page_pdf_is_corrupt() -> None:
    buffer = io.BytesIO()
    PdfWriter().write(buffer)  # a structurally valid PDF whose page tree is empty
    data = buffer.getvalue()
    assert len(PdfReader(io.BytesIO(data)).pages) == 0
    result = check_pdf_bytes(data, LIMITS)
    assert result.outcome is FileCheckOutcome.TRUNCATED_OR_CORRUPT
    assert result.error_code == "E-UPL-004"
    assert result.page_count is None


def test_unreadable_page_tree_is_corrupt(monkeypatch: pytest.MonkeyPatch) -> None:
    class BrokenPageTree(PdfReader):
        @property
        def pages(self) -> Any:
            raise RecursionError("synthetic: page tree loops")

    monkeypatch.setattr(file_checks, "PdfReader", BrokenPageTree)
    result = check_pdf_bytes(make_pdf(pages=1), LIMITS)
    assert result.outcome is FileCheckOutcome.TRUNCATED_OR_CORRUPT
    assert result.error_code == "E-UPL-004"


def test_details_are_fixed_generic_strings() -> None:
    for data in (b"", b"hello", make_pdf(pages=1), make_pdf(encrypt_password="pw")):
        result = check_pdf_bytes(data, LIMITS)
        assert result.detail == DETAIL_BY_OUTCOME[result.outcome]


def test_result_is_immutable() -> None:
    result = check_pdf_bytes(b"", LIMITS)
    with pytest.raises(AttributeError):
        result.ok = True  # type: ignore[misc]
