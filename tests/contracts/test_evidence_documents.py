"""Round-trip and invalid-example tests for evidence.py and documents.py."""

from __future__ import annotations

import pytest

from saakshya.contracts.documents import Document, DocumentProfile
from saakshya.contracts.enums import DocType, ExtractionSource
from saakshya.contracts.evidence import Evidence
from saakshya.contracts.ids import make_ev_id

pytestmark = pytest.mark.unit

_CASE_ID = "11111111-1111-1111-1111-111111111111"
_DOC_ID = "22222222-2222-2222-2222-222222222222"
_SHA = "b" * 64
_EV_ID = make_ev_id(_SHA, "T", 4, 17)


def _evidence(**overrides: object) -> Evidence:
    fields: dict[str, object] = {
        "ev_id": _EV_ID,
        "case_id": _CASE_ID,
        "doc_id": _DOC_ID,
        "page": 4,
        "row": 17,
        "kind": "T",
        "extraction_source": ExtractionSource.PDF_TEXT,
        "confidence_pct": None,
        "text_excerpt": "12/01/2026 NEFT CR 50,000.00",
        "created_run_no": 1,
    }
    fields.update(overrides)
    return Evidence.model_validate(fields)


def test_evidence_round_trip() -> None:
    original = _evidence()
    restored = Evidence.model_validate_json(original.model_dump_json())
    assert restored == original


def test_evidence_rejects_missing_confidence_for_ocr() -> None:
    with pytest.raises(ValueError):
        _evidence(extraction_source=ExtractionSource.OCR, confidence_pct=None)


def test_evidence_accepts_confidence_for_ocr() -> None:
    e = _evidence(extraction_source=ExtractionSource.OCR, confidence_pct=92)
    assert e.confidence_pct == 92


def test_evidence_rejects_unknown_field() -> None:
    with pytest.raises(ValueError):
        _evidence(extra_field="nope")


def test_evidence_rejects_text_excerpt_over_200_chars() -> None:
    with pytest.raises(ValueError):
        _evidence(text_excerpt="x" * 201)


def test_document_round_trip() -> None:
    original = Document(
        doc_id=_DOC_ID,
        case_id=_CASE_ID,
        sha256=_SHA,
        doc_type=DocType.BANK_STATEMENT,
        page_count=12,
        size_bytes=204800,
    )
    restored = Document.model_validate_json(original.model_dump_json())
    assert restored == original


def test_document_rejects_bad_sha256() -> None:
    with pytest.raises(ValueError):
        Document(
            doc_id=_DOC_ID,
            case_id=_CASE_ID,
            sha256="not-a-hash",
            doc_type=DocType.BANK_STATEMENT,
            page_count=1,
            size_bytes=1,
        )


def test_document_rejects_zero_page_count() -> None:
    with pytest.raises(ValueError):
        Document(
            doc_id=_DOC_ID,
            case_id=_CASE_ID,
            sha256=_SHA,
            doc_type=DocType.BANK_STATEMENT,
            page_count=0,
            size_bytes=1,
        )


def _document_profile(**overrides: object) -> DocumentProfile:
    fields: dict[str, object] = {
        "doc_id": _DOC_ID,
        "case_id": _CASE_ID,
        "run_no": 1,
        "parse_status": "PARSED",
        "error_code": None,
        "encrypted": False,
        "revision_count": 1,
        "pages_text": 3,
        "pages_ocr": 0,
        "classifier_confidence_pct": 96,
        "classified_by": "RULE",
    }
    fields.update(overrides)
    return DocumentProfile.model_validate(fields)


def test_document_profile_round_trip() -> None:
    original = _document_profile(display_name="Bank Statement #1")
    restored = DocumentProfile.model_validate_json(original.model_dump_json())
    assert restored == original


def test_document_profile_error_code_required_when_failed() -> None:
    with pytest.raises(ValueError, match="error_code is required"):
        _document_profile(parse_status="FAILED", error_code=None)


def test_document_profile_error_code_must_be_in_catalogue() -> None:
    with pytest.raises(ValueError, match="ERROR_CATALOGUE"):
        _document_profile(parse_status="FAILED", error_code="E-NOT-REAL")


def test_document_profile_accepts_registered_error_code() -> None:
    dp = _document_profile(parse_status="FAILED", error_code="E-ING-004")
    assert dp.error_code == "E-ING-004"
