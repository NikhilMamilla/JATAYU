"""Conformance tests for the ports.py Protocols: a minimal fake must satisfy the shape."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from saakshya.contracts.evidence import Evidence
from saakshya.contracts.ids import make_ev_id
from saakshya.contracts.ports import Clock, EvidenceResolver

pytestmark = pytest.mark.unit

_SHA = "d" * 64
_EV_ID = make_ev_id(_SHA, "T", 0, 0)
_CASE_ID = "11111111-1111-1111-1111-111111111111"


class _FakeClock:
    def now(self) -> datetime:
        return datetime(2026, 12, 1, tzinfo=UTC)


class _FakeResolver:
    def __init__(self) -> None:
        self._evidence = Evidence(
            ev_id=_EV_ID,
            case_id=_CASE_ID,
            doc_id="22222222-2222-2222-2222-222222222222",
            page=0,
            row=0,
            kind="T",
            extraction_source="pdf_text",
            text_excerpt="x",
            created_run_no=1,
        )

    def exists(self, ev_id: str, case_id: str) -> bool:
        return ev_id == self._evidence.ev_id and case_id == self._evidence.case_id

    def get(self, ev_id: str, case_id: str) -> Evidence:
        if not self.exists(ev_id, case_id):
            raise KeyError(ev_id)
        return self._evidence


def test_fake_clock_satisfies_clock_protocol() -> None:
    clock: Clock = _FakeClock()
    assert clock.now().year == 2026


def test_fake_resolver_satisfies_evidence_resolver_protocol() -> None:
    resolver: EvidenceResolver = _FakeResolver()
    assert resolver.exists(_EV_ID, _CASE_ID) is True
    assert resolver.get(_EV_ID, _CASE_ID).ev_id == _EV_ID
    assert resolver.exists("ev:FFFFFF:T:p000:r000", _CASE_ID) is False
