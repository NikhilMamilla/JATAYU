"""Round-trip and hash-determinism/golden tests for audit.py (CCR-004 item 6)."""

from __future__ import annotations

import pytest

from saakshya.contracts.audit import ActorKind, AuditAction, AuditEvent, compute_audit_hash

pytestmark = pytest.mark.unit

_CASE_ID = "11111111-1111-1111-1111-111111111111"
_EVENT_FIELDS = {
    "seq": 1,
    "action": "CASE_CREATED",
    "actor_kind": "USER",
    "actor_user_id": "user-1",
    "case_id": _CASE_ID,
    "run_no": None,
    "subject_ref": None,
    "error_code": None,
    "request_id": "req-1",
    "client_ip": "127.0.0.1",
    "at": "2026-12-01T10:00:00+00:00",
}


def test_compute_audit_hash_golden_no_prev() -> None:
    """Freezes the exact algorithm documented in audit.py's module docstring, over the v0.2
    typed-field shape: any change to the canonical serialisation, field order, or separators
    breaks this test."""
    h = compute_audit_hash(None, _EVENT_FIELDS)
    assert h == "56ddda6cae19b7547b03bf1fa4cbafbb5c4265d5ce4c77e3123f500edaf3104a"


def test_compute_audit_hash_golden_with_prev() -> None:
    h = compute_audit_hash("deadbeef", _EVENT_FIELDS)
    assert h == "b0af5623819fd724456a08426059786397c6572b25177133b29d65ccd67a7019"


def test_compute_audit_hash_is_deterministic() -> None:
    a = compute_audit_hash("prev", _EVENT_FIELDS)
    b = compute_audit_hash("prev", dict(_EVENT_FIELDS))
    assert a == b
    assert len(a) == 64


def test_compute_audit_hash_order_independent_over_dict_key_order() -> None:
    reordered = dict(reversed(list(_EVENT_FIELDS.items())))
    assert compute_audit_hash("prev", _EVENT_FIELDS) == compute_audit_hash("prev", reordered)


def test_compute_audit_hash_changes_when_a_field_changes() -> None:
    a = compute_audit_hash("prev", _EVENT_FIELDS)
    b = compute_audit_hash("prev", {**_EVENT_FIELDS, "seq": 2})
    assert a != b


def test_compute_audit_hash_changes_when_prev_hash_changes() -> None:
    a = compute_audit_hash("prev-a", _EVENT_FIELDS)
    b = compute_audit_hash("prev-b", _EVENT_FIELDS)
    assert a != b


def test_audit_event_round_trip() -> None:
    original = AuditEvent(
        seq=1,
        action=AuditAction.CASE_CREATED,
        actor_kind=ActorKind.USER,
        actor_user_id="user-1",
        case_id=_CASE_ID,
        request_id="req-1",
        client_ip="127.0.0.1",
        prev_hash=None,
        hash=compute_audit_hash(None, _EVENT_FIELDS),
        at="2026-12-01T10:00:00+00:00",
    )
    restored = AuditEvent.model_validate_json(original.model_dump_json())
    assert restored == original


def test_audit_event_rejects_unknown_field() -> None:
    with pytest.raises(ValueError):
        AuditEvent.model_validate(
            {
                "seq": 1,
                "action": "CASE_CREATED",
                "actor_kind": "USER",
                "request_id": "req-1",
                "hash": "0" * 64,
                "at": "2026-12-01T10:00:00+00:00",
                "extra": 1,
            }
        )


def test_audit_event_rejects_action_outside_enum() -> None:
    with pytest.raises(ValueError):
        AuditEvent.model_validate(
            {
                "seq": 1,
                "action": "NOT_A_REAL_ACTION",
                "actor_kind": "USER",
                "request_id": "req-1",
                "hash": "0" * 64,
                "at": "2026-12-01T10:00:00+00:00",
            }
        )


def test_audit_event_has_no_free_actor_or_payload_fields() -> None:
    event = AuditEvent(
        seq=1,
        action=AuditAction.CASE_CREATED,
        actor_kind=ActorKind.USER,
        request_id="req-1",
        hash="0" * 64,
        at="2026-12-01T10:00:00+00:00",
    )
    dumped = event.model_dump()
    assert "actor" not in dumped
    assert "payload_json" not in dumped


def test_audit_action_has_contracts_0_2_3_members() -> None:
    """CCR-001 item 14 (DOCUMENT_REJECTED/DOCUMENT_UNLOCK_FAILED/DOCUMENT_INGESTED) and request
    5c (USER_CREATED). None of these carries or needs a password/hash field — `AuditEvent`
    itself has no such field, so the "password never recorded" rule holds by construction."""
    for action in (
        AuditAction.DOCUMENT_REJECTED,
        AuditAction.DOCUMENT_UNLOCK_FAILED,
        AuditAction.DOCUMENT_INGESTED,
        AuditAction.USER_CREATED,
    ):
        event = AuditEvent(
            seq=1,
            action=action,
            actor_kind=ActorKind.SYSTEM,
            request_id="req-1",
            hash="0" * 64,
            at="2026-12-01T10:00:00+00:00",
        )
        assert "password" not in event.model_dump() and "password_hash" not in event.model_dump()
