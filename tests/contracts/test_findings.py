"""Round-trip and invalid-example tests for findings.py."""

from __future__ import annotations

import pytest

from saakshya.contracts.enums import AgentName, FactBasis, ObjectionStatus, Severity
from saakshya.contracts.findings import Finding
from saakshya.contracts.ids import make_ev_id

pytestmark = pytest.mark.unit

_FINDING_ID = "66666666-6666-6666-6666-666666666666"
_TXN_EV_ID = make_ev_id("f" * 64, "T", 0, 0)
_FIELD_EV_ID = make_ev_id("f" * 64, "F", 0, 0)


def _finding(**overrides: object) -> Finding:
    fields: dict[str, object] = {
        "finding_id": _FINDING_ID,
        "code": "CIRCULAR_TRADING",
        "severity": Severity.HIGH,
        "basis": FactBasis.RISK_INDICATOR,
        "agent": AgentName.FRAUD,
        "run_no": 1,
        "summary": "possible circular trading",
        "ev_ids": (_TXN_EV_ID,),
    }
    fields.update(overrides)
    return Finding.model_validate(fields)


def test_finding_round_trip() -> None:
    original = _finding()
    restored = Finding.model_validate_json(original.model_dump_json())
    assert restored == original
    assert original.status == ObjectionStatus.OPEN


def test_finding_rejects_unknown_code() -> None:
    with pytest.raises(ValueError):
        _finding(code="NOT_A_REAL_FINDING")


def test_fraud_finding_without_txn_evidence_rejected() -> None:
    with pytest.raises(ValueError):
        _finding(ev_ids=(_FIELD_EV_ID,))


def test_fraud_finding_missing_basis_with_reason_allowed() -> None:
    f = _finding(
        code="MISSING_FILING",
        basis=FactBasis.MISSING,
        ev_ids=(),
        params={"no_txn_reason": "MISSING_DOCUMENT"},
    )
    assert f.ev_ids == ()


def test_non_fraud_finding_does_not_require_txn_evidence() -> None:
    f = _finding(agent=AgentName.CASH_FLOW, code="BALANCE_BREAK", ev_ids=())
    assert f.ev_ids == ()
