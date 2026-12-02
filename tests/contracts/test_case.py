"""Round-trip and invalid-example tests for case.py (decisions E1)."""

from __future__ import annotations

import pytest

from saakshya.contracts.case import CaseRecord
from saakshya.contracts.enums import CaseStatus

pytestmark = pytest.mark.unit

_CASE_ID = "11111111-1111-1111-1111-111111111111"


def _record(**overrides: object) -> CaseRecord:
    fields: dict[str, object] = {
        "case_id": _CASE_ID,
        "status": CaseStatus.RUNNING,
        "case_version": 1,
        "current_run_no": 1,
        "created_at": "2026-12-01T10:00:00+00:00",
        "updated_at": "2026-12-02T10:00:00+00:00",
        "synthetic": True,
    }
    fields.update(overrides)
    return CaseRecord.model_validate(fields)


def test_case_record_round_trip() -> None:
    original = _record()
    restored = CaseRecord.model_validate_json(original.model_dump_json())
    assert restored == original


def test_case_record_allows_no_run_yet() -> None:
    record = _record(current_run_no=None)
    assert record.current_run_no is None


def test_case_record_rejects_unknown_field() -> None:
    with pytest.raises(ValueError):
        _record(extra=1)


def test_case_record_rejects_case_version_below_1() -> None:
    with pytest.raises(ValueError):
        _record(case_version=0)
