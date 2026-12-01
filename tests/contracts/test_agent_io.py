"""Round-trip and invalid-example tests for agent_io.py."""

from __future__ import annotations

import pytest

from saakshya.contracts.agent_io import (
    AgentError,
    AgentInput,
    AgentOutput,
    Budget,
    LLMCallRecord,
    LLMResult,
)
from saakshya.contracts.enums import AgentName, AgentStatus

pytestmark = pytest.mark.unit

_CASE_ID = "11111111-1111-1111-1111-111111111111"
_RUN_ID = "44444444-4444-4444-4444-444444444444"
_POLICY_HASH = "a" * 64


def _budget(**overrides: object) -> Budget:
    fields: dict[str, object] = {"max_tokens": 1000, "max_llm_calls": 5, "max_wall_s": 120}
    fields.update(overrides)
    return Budget.model_validate(fields)


def test_budget_round_trip() -> None:
    original = _budget()
    restored = Budget.model_validate_json(original.model_dump_json())
    assert restored == original


def test_budget_rejects_negative_wall_s() -> None:
    with pytest.raises(ValueError):
        _budget(max_wall_s=-1)


def test_agent_error_round_trip() -> None:
    original = AgentError(code="E-ORC-001", message="timeout", retryable=True)
    restored = AgentError.model_validate_json(original.model_dump_json())
    assert restored == original


def test_llm_call_record_round_trip() -> None:
    original = LLMCallRecord(
        prompt_id="cam_sentence_v1",
        model_digest="sha256:" + "b" * 64,
        tokens_in=120,
        tokens_out=40,
        duration_ms=850,
    )
    restored = LLMCallRecord.model_validate_json(original.model_dump_json())
    assert restored == original


def test_agent_input_round_trip() -> None:
    original = AgentInput(
        case_id=_CASE_ID,
        run_id=_RUN_ID,
        run_no=1,
        agent=AgentName.CASH_FLOW,
        correlation_id="corr-1",
        policy_hash=_POLICY_HASH,
        inputs_ref={"bank_statement_doc_id": "22222222-2222-2222-2222-222222222222"},
        budget=_budget(),
        attempt=1,
    )
    restored = AgentInput.model_validate_json(original.model_dump_json())
    assert restored == original


def test_agent_input_rejects_bad_policy_hash() -> None:
    with pytest.raises(ValueError):
        AgentInput(
            case_id=_CASE_ID,
            run_id=_RUN_ID,
            run_no=1,
            agent=AgentName.CASH_FLOW,
            correlation_id="corr-1",
            policy_hash="not-a-hash",
            budget=_budget(),
            attempt=1,
        )


def test_agent_input_rejects_unknown_field() -> None:
    with pytest.raises(ValueError):
        AgentInput.model_validate(
            {
                "case_id": _CASE_ID,
                "run_id": _RUN_ID,
                "run_no": 1,
                "agent": AgentName.CASH_FLOW,
                "correlation_id": "corr-1",
                "policy_hash": _POLICY_HASH,
                "budget": _budget().model_dump(),
                "attempt": 1,
                "extra": 1,
            }
        )


def test_llm_result_round_trip() -> None:
    call = LLMCallRecord(
        prompt_id="cam_sentence_v1",
        model_digest="sha256:" + "b" * 64,
        tokens_in=10,
        tokens_out=5,
        duration_ms=200,
    )
    original = LLMResult(text="hello", call=call)
    restored = LLMResult.model_validate_json(original.model_dump_json())
    assert restored == original


def test_agent_output_round_trip() -> None:
    original = AgentOutput(
        case_id=_CASE_ID,
        run_id=_RUN_ID,
        agent=AgentName.CASH_FLOW,
        status=AgentStatus.OK,
        duration_ms=120,
    )
    restored = AgentOutput.model_validate_json(original.model_dump_json())
    assert restored == original


def test_agent_output_rejects_unknown_field() -> None:
    with pytest.raises(ValueError):
        AgentOutput.model_validate(
            {
                "case_id": _CASE_ID,
                "run_id": _RUN_ID,
                "agent": AgentName.CASH_FLOW,
                "status": AgentStatus.OK,
                "duration_ms": 0,
                "extra": 1,
            }
        )
