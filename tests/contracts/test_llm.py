"""Round-trip and invalid-example tests for llm.py (CCR-002 item 1)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from saakshya.contracts.llm import (
    CachedResponse,
    LLMCallRecord,
    LLMRequest,
    LLMResult,
    LLMStatus,
    ModelTier,
)

pytestmark = pytest.mark.unit


def test_llm_request_round_trip() -> None:
    req = LLMRequest(
        prompt_id="cam_sentence_v1",
        prompt_version=1,
        variables={"a": "x", "b": 1},
        tier=ModelTier.SMALL,
        schema_name="CamSentenceSchema",
    )
    restored = LLMRequest.model_validate_json(req.model_dump_json())
    assert restored == req
    assert req.max_tokens == 800


def test_llm_request_rejects_bool_variable() -> None:
    with pytest.raises(ValidationError):
        LLMRequest(prompt_id="p", prompt_version=1, variables={"a": True}, tier=ModelTier.SMALL)


def test_llm_request_rejects_prompt_version_bool() -> None:
    with pytest.raises(ValidationError):
        LLMRequest(prompt_id="p", prompt_version=True, tier=ModelTier.SMALL)  # type: ignore[arg-type]


def test_llm_request_max_tokens_out_of_range_rejected() -> None:
    with pytest.raises(ValidationError):
        LLMRequest(prompt_id="p", prompt_version=1, tier=ModelTier.SMALL, max_tokens=5000)


def test_llm_result_ok_round_trip() -> None:
    original = LLMResult(
        status=LLMStatus.OK,
        text="hello",
        model_digest="d" * 10,
        prompt_hash="e" * 64,
        tokens_in=10,
        tokens_out=5,
        duration_ms=100,
    )
    restored = LLMResult.model_validate_json(original.model_dump_json())
    assert restored == original


def test_llm_result_ok_with_int_in_parsed_json_accepted() -> None:
    result = LLMResult(
        status=LLMStatus.OK,
        parsed_json={"amount": 100, "label": "x", "ok": True, "nested": {"n": 1}},
        model_digest="d",
    )
    assert result.parsed_json is not None and result.parsed_json["amount"] == 100


def test_llm_result_ok_with_float_in_parsed_json_rejected() -> None:
    with pytest.raises(ValidationError, match="float"):
        LLMResult(status=LLMStatus.OK, parsed_json={"ratio": 1.25}, model_digest="d")


def test_llm_result_ok_with_nested_float_in_parsed_json_rejected() -> None:
    with pytest.raises(ValidationError, match="float"):
        LLMResult(
            status=LLMStatus.OK,
            parsed_json={"items": [{"ratio": 1.25}]},
            model_digest="d",
        )


def test_llm_result_failed_with_empty_model_digest_accepted() -> None:
    result = LLMResult(status=LLMStatus.FAILED, model_digest="", error_code="E-LLM-001")
    assert result.model_digest == ""


def test_llm_result_ok_with_empty_model_digest_rejected() -> None:
    with pytest.raises(ValidationError, match="model_digest"):
        LLMResult(status=LLMStatus.OK, text="hi", model_digest="")


def test_llm_result_ok_requires_text_or_parsed_json() -> None:
    with pytest.raises(ValidationError, match="text or parsed_json"):
        LLMResult(status=LLMStatus.OK, model_digest="d")


def test_llm_result_fallback_and_failed_require_registered_error_code() -> None:
    with pytest.raises(ValidationError, match="ERROR_CATALOGUE"):
        LLMResult(status=LLMStatus.FAILED, model_digest="", error_code="E-NOT-REAL")
    with pytest.raises(ValidationError, match="ERROR_CATALOGUE"):
        LLMResult(status=LLMStatus.FALLBACK, model_digest="d", error_code=None)


def test_llm_result_ok_must_have_no_error_code() -> None:
    with pytest.raises(ValidationError, match="error_code"):
        LLMResult(status=LLMStatus.OK, text="hi", model_digest="d", error_code="E-LLM-001")


def test_cached_response_round_trip() -> None:
    cached = CachedResponse(
        text="hi", model_digest="d", prompt_hash="e" * 64, tokens_in=1, tokens_out=1
    )
    restored = CachedResponse.model_validate_json(cached.model_dump_json())
    assert restored == cached


def test_cached_response_rejects_float_in_parsed_json() -> None:
    with pytest.raises(ValidationError, match="float"):
        CachedResponse(
            parsed_json={"ratio": 1.1},
            model_digest="d",
            prompt_hash="e" * 64,
            tokens_in=0,
            tokens_out=0,
        )


def test_llm_call_record_round_trip() -> None:
    record = LLMCallRecord(
        prompt_id="p",
        prompt_version=1,
        model_digest="d",
        prompt_hash="e" * 64,
        status=LLMStatus.OK,
        cached=False,
        tokens_in=1,
        tokens_out=1,
        duration_ms=1,
    )
    restored = LLMCallRecord.model_validate_json(record.model_dump_json())
    assert restored == record


def test_llm_call_record_empty_model_digest_only_when_failed() -> None:
    with pytest.raises(ValidationError, match="model_digest"):
        LLMCallRecord(
            prompt_id="p",
            prompt_version=1,
            model_digest="",
            prompt_hash="",
            status=LLMStatus.OK,
            cached=False,
            tokens_in=0,
            tokens_out=0,
            duration_ms=0,
        )
