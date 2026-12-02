"""T-VAL-06 (decryption half): decrypt_in_memory, and the password never leaking anywhere."""

from __future__ import annotations

import logging

import pytest
from pypdf import PasswordType, PdfReader
from tests.ingestion.conftest import make_pdf

from saakshya.ingestion.validate import password as password_module
from saakshya.ingestion.validate.file_checks import FileCheckOutcome, check_pdf_bytes
from saakshya.ingestion.validate.limits import IngestLimits
from saakshya.ingestion.validate.password import decrypt_in_memory

pytestmark = pytest.mark.unit

SECRET = "Synthetic-Secret-7Q9"


def test_right_password_gives_parseable_unencrypted_bytes() -> None:
    encrypted = make_pdf(pages=2, encrypt_password=SECRET)
    result = decrypt_in_memory(encrypted, SECRET)
    assert result.ok is True
    assert result.error_code is None
    assert result.decrypted_bytes is not None
    check = check_pdf_bytes(result.decrypted_bytes, IngestLimits())
    assert check.outcome is FileCheckOutcome.OK
    assert check.page_count == 2


def test_wrong_password_is_e_upl_003() -> None:
    result = decrypt_in_memory(make_pdf(encrypt_password=SECRET), "wrong-password")
    assert result.ok is False
    assert result.decrypted_bytes is None
    assert result.error_code == "E-UPL-003"


@pytest.mark.parametrize(
    "attempt",
    ["", " " + SECRET, SECRET.lower(), SECRET + "\n", SECRET[:-1]],
)
def test_near_miss_passwords_are_wrong(attempt: str) -> None:
    result = decrypt_in_memory(make_pdf(encrypt_password=SECRET), attempt)
    assert result.ok is False
    assert result.error_code == "E-UPL-003"


def test_aes256_password_is_saslprep_normalised_per_pdf_2_0() -> None:
    # AES-256 (security handler revision 6, ISO 32000-2) runs passwords through SASLprep, which
    # applies NFKC: a fullwidth digit U+FF19 is the same password as ASCII "9". This is the PDF
    # standard's behaviour, not ours; the test pins it so nobody mistakes it for a bypass.
    lookalike = SECRET[:-1] + "\uff19"
    assert SECRET.endswith("9")
    result = decrypt_in_memory(make_pdf(encrypt_password=SECRET), lookalike)
    assert result.ok is True


def test_non_latin_password_attempt_does_not_raise() -> None:
    result = decrypt_in_memory(make_pdf(encrypt_password=SECRET), "पासवर्ड\U0001f512")
    assert result.ok is False
    assert result.error_code == "E-UPL-003"


def test_decrypt_raising_is_a_wrong_password(monkeypatch: pytest.MonkeyPatch) -> None:
    class RaisingReader(PdfReader):
        def decrypt(self, password: str | bytes) -> PasswordType:
            raise UnicodeEncodeError("latin-1", "x", 0, 1, f"synthetic {SECRET}")

    monkeypatch.setattr(password_module, "PdfReader", RaisingReader)
    result = decrypt_in_memory(make_pdf(encrypt_password=SECRET), SECRET)
    assert result.ok is False
    assert result.error_code == "E-UPL-003"
    assert SECRET not in repr(result)


def test_unencrypted_file_is_returned_unchanged() -> None:
    data = make_pdf(pages=1)
    result = decrypt_in_memory(data, "anything")
    assert result.ok is True
    assert result.decrypted_bytes == data


@pytest.mark.parametrize("data", [b"", b"hello", b"%PDF-1.7\n%%EOF"])
def test_garbage_is_e_upl_004_not_an_exception(data: bytes) -> None:
    result = decrypt_in_memory(data, SECRET)
    assert result.ok is False
    assert result.error_code == "E-UPL-004"


def test_password_never_appears_in_results_reprs_or_logs(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    encrypted = make_pdf(encrypt_password=SECRET)
    results = [
        decrypt_in_memory(encrypted, SECRET),
        decrypt_in_memory(encrypted, SECRET + "x"),
        decrypt_in_memory(b"%PDF-broken", SECRET),
    ]
    for result in results:
        assert SECRET not in repr(result)
        assert SECRET not in str(result)
        assert SECRET.encode() not in (result.decrypted_bytes or b"")
    assert SECRET not in caplog.text
    for record in caplog.records:
        assert SECRET not in record.getMessage()


def test_decrypted_bytes_are_not_in_repr() -> None:
    result = decrypt_in_memory(make_pdf(encrypt_password=SECRET), SECRET)
    assert "decrypted_bytes" not in repr(result)


def test_internal_failure_message_is_not_surfaced(monkeypatch: pytest.MonkeyPatch) -> None:
    class Boom(Exception):
        pass

    def exploding_writer(*args: object, **kwargs: object) -> None:
        raise Boom(f"leak {SECRET}")

    monkeypatch.setattr(password_module, "PdfWriter", exploding_writer)
    result = decrypt_in_memory(make_pdf(encrypt_password=SECRET), SECRET)
    assert result.ok is False
    assert result.error_code == "E-UPL-004"
    assert SECRET not in repr(result)
