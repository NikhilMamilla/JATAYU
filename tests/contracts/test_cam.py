"""Round-trip, invalid-example, and hash-determinism tests for cam.py (CCR-002 item 7)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from saakshya.contracts.cam import CamSentence, CamVersion, Claim, PlaceholderSpec, compute_cam_hash
from saakshya.contracts.enums import FactBasis

pytestmark = pytest.mark.unit

_CASE_ID = "11111111-1111-1111-1111-111111111111"
_CAM_ID = "cccccccc-cccc-cccc-cccc-cccccccccccc"
_CLAIM_ID = "dddddddd-dddd-dddd-dddd-dddddddddddd"
_SENTENCE_ID = "eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee"


def _claim(**overrides: object) -> Claim:
    fields: dict[str, object] = {
        "claim_id": _CLAIM_ID,
        "claim_code": "CLAIM_DSCR",
        "section": "FINANCIAL_ANALYSIS",
        "basis": FactBasis.CALCULATED,
        "confidence": 90,
    }
    fields.update(overrides)
    return Claim.model_validate(fields)


def _sentence(**overrides: object) -> CamSentence:
    fields: dict[str, object] = {
        "sentence_id": _SENTENCE_ID,
        "section": "FINANCIAL_ANALYSIS",
        "claim_ids": (_CLAIM_ID,),
        "template": "DSCR_SENTENCE",
        "rendered_text": "DSCR is adequate at 1.41.",
    }
    fields.update(overrides)
    return CamSentence.model_validate(fields)


def _cam_version(**overrides: object) -> CamVersion:
    fields: dict[str, object] = {
        "cam_id": _CAM_ID,
        "case_id": _CASE_ID,
        "run_no": 1,
        "version_no": 1,
        "sentences": (_sentence(),),
        "deleted_count": 0,
        "total_candidate_sentences": 1,
        "fallback_used": False,
        "insufficient_evidence": False,
        "limitations": ("thin-file bureau history",),
        "cam_hash": "0" * 64,
    }
    fields.update(overrides)
    return CamVersion.model_validate(fields)


def test_claim_round_trip() -> None:
    original = _claim()
    restored = Claim.model_validate_json(original.model_dump_json())
    assert restored == original


def test_claim_rejects_confidence_over_100() -> None:
    with pytest.raises(ValidationError):
        _claim(confidence=101)


def test_claim_rejects_unregistered_claim_code() -> None:
    with pytest.raises(ValidationError, match="unknown claim code"):
        _claim(claim_code="NOT_A_REAL_CLAIM")


def test_claim_with_placeholders_round_trip() -> None:
    claim = _claim(placeholders={"AMOUNT": PlaceholderSpec(kind="PAISE", value_text="5,00,000.00")})
    restored = Claim.model_validate_json(claim.model_dump_json())
    assert restored == claim


def test_claim_rejects_bad_placeholder_key() -> None:
    with pytest.raises(ValidationError, match="placeholders"):
        _claim(placeholders={"lower_case": PlaceholderSpec(kind="TEXT", value_text="x")})


def test_cam_sentence_requires_at_least_one_claim() -> None:
    with pytest.raises(ValidationError):
        _sentence(claim_ids=())


def test_cam_sentence_defaults_origin_to_template() -> None:
    assert _sentence().origin == "TEMPLATE"


def test_cam_sentence_accepts_llm_origin() -> None:
    assert _sentence(origin="LLM").origin == "LLM"


def test_cam_version_round_trip() -> None:
    original = _cam_version()
    restored = CamVersion.model_validate_json(original.model_dump_json())
    assert restored == original


def test_cam_version_deleted_count_within_total_candidates() -> None:
    with pytest.raises(ValidationError, match="total_candidate_sentences"):
        _cam_version(deleted_count=2, total_candidate_sentences=1)


def test_cam_version_deleted_count_equal_to_total_is_accepted() -> None:
    version = _cam_version(deleted_count=1, total_candidate_sentences=1, sentences=())
    assert version.deleted_count == 1


def test_compute_cam_hash_is_deterministic() -> None:
    a = compute_cam_hash(_cam_version())
    b = compute_cam_hash(_cam_version())
    assert a == b
    assert len(a) == 64


def test_compute_cam_hash_ignores_the_stored_hash_value() -> None:
    a = compute_cam_hash(_cam_version(cam_hash="0" * 64))
    b = compute_cam_hash(_cam_version(cam_hash="f" * 64))
    assert a == b


def test_compute_cam_hash_changes_when_a_field_changes() -> None:
    a = compute_cam_hash(_cam_version())
    b = compute_cam_hash(_cam_version(fallback_used=True))
    assert a != b


def test_compute_cam_hash_changes_when_limitations_change() -> None:
    a = compute_cam_hash(_cam_version(limitations=()))
    b = compute_cam_hash(_cam_version(limitations=("thin-file",)))
    assert a != b


def test_cam_sentence_has_no_status_field() -> None:
    assert "status" not in _sentence().model_dump()
