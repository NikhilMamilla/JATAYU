"""Round-trip and invalid-example tests for state.py."""

from __future__ import annotations

import pytest

from saakshya.contracts.enums import AgentName, CaseStatus
from saakshya.contracts.state import CaseState

pytestmark = pytest.mark.unit

_CASE_ID = "11111111-1111-1111-1111-111111111111"
_RUN_ID = "44444444-4444-4444-4444-444444444444"
_HASH = "0" * 64


def _state(**overrides: object) -> CaseState:
    fields: dict[str, object] = {
        "case_id": _CASE_ID,
        "run_id": _RUN_ID,
        "run_no": 1,
        "status": CaseStatus.RUNNING,
        "current_node": "cash_flow",
        "reroute_counts": {AgentName.FRAUD: 1},
        "challenger_rounds": 0,
        "policy_hash": _HASH,
    }
    fields.update(overrides)
    return CaseState.model_validate(fields)


def test_case_state_round_trip() -> None:
    original = _state()
    restored = CaseState.model_validate_json(original.model_dump_json())
    assert restored == original


def test_case_state_rejects_unknown_field() -> None:
    with pytest.raises(ValueError):
        _state(extra_field=1)


def test_case_state_rejects_bad_policy_hash() -> None:
    with pytest.raises(ValueError):
        _state(policy_hash="not-a-hash")


def test_case_state_defaults_are_empty() -> None:
    s = CaseState.model_validate(
        {
            "case_id": _CASE_ID,
            "run_id": _RUN_ID,
            "run_no": 1,
            "status": CaseStatus.DRAFT,
            "current_node": "intake",
            "challenger_rounds": 0,
            "policy_hash": _HASH,
        }
    )
    assert s.reroute_counts == {}
    assert s.errors == ()
    assert s.pending_messages == ()
