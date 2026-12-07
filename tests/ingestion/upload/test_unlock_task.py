"""T-UPL-80..: the `unlock_pdf` child task and its report, directly."""

from __future__ import annotations

from dataclasses import asdict

import pytest
from pydantic import ValidationError
from tests.ingestion.conftest import make_pdf

from saakshya.ingestion.child import tasks
from saakshya.ingestion.upload.report import UnlockReport
from saakshya.ingestion.validate.limits import IngestLimits

pytestmark = pytest.mark.unit

KEY = "SYNTH-UNLOCK-KEY-5521"  # ggignore: a made-up value for a generated test PDF
ENC = make_pdf(pages=3, encrypt_password=KEY)


def run(data: bytes, password: object, limits: IngestLimits | None = None) -> UnlockReport:
    raw = tasks.unlock_pdf(data, {"limits": asdict(limits or IngestLimits()), "password": password})
    return UnlockReport.model_validate_json(raw)


def test_upl_80_the_right_password_gives_a_yes_and_the_page_count_and_nothing_else() -> None:
    report = run(ENC, KEY)
    assert report == UnlockReport(ok=True, error_code=None, page_count=3)
    assert KEY not in report.model_dump_json()


@pytest.mark.parametrize("password", ["wrong", "", KEY.lower(), KEY + " ", None, 123, ["x"]])
def test_upl_81_a_wrong_missing_or_unusable_password_is_a_no_with_e_upl_003(
    password: object,
) -> None:
    assert run(ENC, password) == UnlockReport(ok=False, error_code="E-UPL-003", page_count=None)


def test_upl_82_a_file_that_is_not_encrypted_is_a_yes_there_is_nothing_to_unlock() -> None:
    assert run(make_pdf(pages=2), "anything") == UnlockReport(
        ok=True, error_code=None, page_count=2
    )


def test_upl_83_bytes_that_are_not_a_pdf_are_a_no_with_e_upl_004() -> None:
    assert run(b"not a pdf at all", "x").error_code == "E-UPL-004"
    assert run(ENC[: len(ENC) // 2], KEY).error_code == "E-UPL-004"


def test_upl_84_a_file_that_unlocks_to_more_pages_than_allowed_is_e_upl_005() -> None:
    assert run(ENC, KEY, IngestLimits(max_pages=2)) == UnlockReport(
        ok=False, error_code="E-UPL-005", page_count=None
    )


@pytest.mark.parametrize(
    "bad",
    [
        {"ok": True, "error_code": None, "page_count": None},
        {"ok": True, "error_code": "E-UPL-003", "page_count": 1},
        {"ok": False, "error_code": None, "page_count": None},
        {"ok": False, "error_code": "E-UPL-003", "page_count": 2},
        {"ok": False, "error_code": "E-UPL-999", "page_count": None},
        {"ok": True, "error_code": None, "page_count": 0},
        {"ok": True, "error_code": None, "page_count": 1, "password": "x"},
    ],
)
def test_upl_85_an_inconsistent_report_is_refused(bad: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        UnlockReport.model_validate(bad)
