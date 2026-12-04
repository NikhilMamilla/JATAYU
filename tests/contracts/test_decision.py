"""Round-trip and invalid-example tests for decision.py (CCR-004 item 4b)."""

from __future__ import annotations

import pytest

from saakshya.contracts.decision import Decision, DecisionRequest
from saakshya.contracts.enums import DecisionKind, Role

pytestmark = pytest.mark.unit

_DECISION_ID = "ffffffff-ffff-ffff-ffff-ffffffffffff"
_CASE_ID = "11111111-1111-1111-1111-111111111111"
_HASH = "0" * 64
_IDEM_KEY = "idem-key-1234567"


def _decision(**overrides: object) -> Decision:
    fields: dict[str, object] = {
        "decision_id": _DECISION_ID,
        "case_id": _CASE_ID,
        "kind": DecisionKind.APPROVE,
        "case_version": 1,
        "run_no": 1,
        "proposal_hash": _HASH,
        "cam_hash": _HASH,
        "idempotency_key": _IDEM_KEY,
        "decided_by": "user-1",
        "decided_by_role": Role.OFFICER,
        "decided_at": "2026-12-01T10:00:00Z",
    }
    fields.update(overrides)
    return Decision.model_validate(fields)


def _decision_request(**overrides: object) -> DecisionRequest:
    fields: dict[str, object] = {
        "case_id": _CASE_ID,
        "kind": DecisionKind.APPROVE,
        "case_version": 1,
        "run_no": 1,
        "proposal_hash": _HASH,
        "cam_hash": _HASH,
        "idempotency_key": _IDEM_KEY,
    }
    fields.update(overrides)
    return DecisionRequest.model_validate(fields)


def test_decision_round_trip() -> None:
    original = _decision()
    restored = Decision.model_validate_json(original.model_dump_json())
    assert restored == original


def test_decision_approve_does_not_require_reason_text() -> None:
    d = _decision(kind=DecisionKind.APPROVE)
    assert d.reason_text is None


def test_decision_reject_requires_reason_text() -> None:
    with pytest.raises(ValueError):
        _decision(kind=DecisionKind.REJECT, reason_text=None)


def test_decision_send_back_requires_reason_text() -> None:
    with pytest.raises(ValueError):
        _decision(kind=DecisionKind.SEND_BACK, reason_text=None)


def test_decision_reject_with_reason_text_accepted() -> None:
    d = _decision(kind=DecisionKind.REJECT, reason_text="insufficient DSCR")
    assert d.reason_text == "insufficient DSCR"


def test_decision_rejects_idempotency_key_too_short() -> None:
    with pytest.raises(ValueError):
        _decision(idempotency_key="short")


def test_decision_has_no_officer_field() -> None:
    assert "officer_id" not in _decision().model_dump()


def test_decision_request_round_trip() -> None:
    original = _decision_request()
    restored = DecisionRequest.model_validate_json(original.model_dump_json())
    assert restored == original


def test_decision_request_has_no_officer_or_user_field() -> None:
    dumped = _decision_request().model_dump()
    assert "officer_id" not in dumped
    assert "decided_by" not in dumped
    assert "user_id" not in dumped


def test_decision_request_reject_requires_reason_text() -> None:
    with pytest.raises(ValueError):
        _decision_request(kind=DecisionKind.REJECT, reason_text=None)
