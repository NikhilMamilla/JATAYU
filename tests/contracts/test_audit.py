"""Round-trip and hash-determinism/golden tests for audit.py."""

from __future__ import annotations

import pytest

from saakshya.contracts.audit import AuditEvent, compute_audit_hash

pytestmark = pytest.mark.unit

_CASE_ID = "11111111-1111-1111-1111-111111111111"
_EVENT_FIELDS = {
    "seq": 1,
    "case_id": _CASE_ID,
    "actor": "system",
    "action": "CASE_CREATED",
    "payload_json": "{}",
    "at": "2026-12-01T10:00:00+00:00",
}


def test_compute_audit_hash_golden_no_prev() -> None:
    """Freezes the exact algorithm documented in audit.py's module docstring: any change to the
    canonical serialisation, field order, or separators breaks this test."""
    h = compute_audit_hash(None, _EVENT_FIELDS)
    assert h == "3ceef13c48f7ac91ba06165f65678e61a59f6961c418d5a58b14949a3f8c0085"


def test_compute_audit_hash_golden_with_prev() -> None:
    h = compute_audit_hash("deadbeef", _EVENT_FIELDS)
    assert h == "25a8e1bfc859052547614a1260f3989e6a43b41d8131bc8f5c060a7de00c99c9"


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
        case_id=_CASE_ID,
        actor="system",
        action="CASE_CREATED",
        payload_json="{}",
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
                "actor": "system",
                "action": "X",
                "payload_json": "{}",
                "hash": "0" * 64,
                "at": "2026-12-01T10:00:00+00:00",
                "extra": 1,
            }
        )
