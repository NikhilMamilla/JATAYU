"""Round-trip and invalid-example tests for decision.py."""

from __future__ import annotations

import pytest

from saakshya.contracts.decision import Decision
from saakshya.contracts.enums import DecisionKind

pytestmark = pytest.mark.unit

_DECISION_ID = "ffffffff-ffff-ffff-ffff-ffffffffffff"
_CASE_ID = "11111111-1111-1111-1111-111111111111"
_HASH = "0" * 64


def _decision(**overrides: object) -> Decision:
    fields: dict[str, object] = {
        "decision_id": _DECISION_ID,
        "case_id": _CASE_ID,
        "kind": DecisionKind.APPROVE,
        "officer_id": "officer-1",
        "case_version": 1,
        "run_no": 1,
        "proposal_hash": _HASH,
        "cam_hash": _HASH,
        "idem_key": "idem-1",
        "decided_at": "2026-12-01T10:00:00Z",
    }
    fields.update(overrides)
    return Decision.model_validate(fields)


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
