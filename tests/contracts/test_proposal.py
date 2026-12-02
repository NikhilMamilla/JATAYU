"""Round-trip, invalid-example, and hash-determinism tests for proposal.py."""

from __future__ import annotations

import pytest

from saakshya.contracts.proposal import LoanProposal, ProposalScenario, compute_proposal_hash
from saakshya.contracts.risk import RiskGrade

pytestmark = pytest.mark.unit

_PROPOSAL_ID = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
_CASE_ID = "11111111-1111-1111-1111-111111111111"


def _proposal(**overrides: object) -> LoanProposal:
    fields: dict[str, object] = {
        "proposal_id": _PROPOSAL_ID,
        "case_id": _CASE_ID,
        "run_no": 1,
        "amount_paise": 50_00_000_00,
        "tenure_months": 36,
        "emi_paise": 1_50_000_00,
        "rate_bps": 1250,
        "binding_constraint": "DSCR_CAPACITY",
        "risk_grade": RiskGrade.B,
        "scenarios": (),
        "proposal_hash": "0" * 64,
    }
    fields.update(overrides)
    return LoanProposal.model_validate(fields)


def test_loan_proposal_round_trip() -> None:
    original = _proposal()
    restored = LoanProposal.model_validate_json(original.model_dump_json())
    assert restored == original


def test_loan_proposal_rejects_more_than_3_scenarios() -> None:
    scenario = ProposalScenario(
        label="A",
        amount_paise=1,
        tenure_months=12,
        emi_paise=1,
        rate_bps=100,
        binding_constraint="REQUESTED",
    )
    with pytest.raises(ValueError):
        _proposal(scenarios=(scenario, scenario, scenario, scenario))


def test_loan_proposal_rejects_unknown_binding_constraint() -> None:
    with pytest.raises(ValueError):
        _proposal(binding_constraint="SOMETHING_ELSE")


def test_compute_proposal_hash_is_deterministic() -> None:
    a = compute_proposal_hash(_proposal())
    b = compute_proposal_hash(_proposal())
    assert a == b
    assert len(a) == 64


def test_compute_proposal_hash_ignores_the_stored_hash_value() -> None:
    a = compute_proposal_hash(_proposal(proposal_hash="0" * 64))
    b = compute_proposal_hash(_proposal(proposal_hash="f" * 64))
    assert a == b


def test_compute_proposal_hash_changes_when_a_field_changes() -> None:
    a = compute_proposal_hash(_proposal())
    b = compute_proposal_hash(_proposal(amount_paise=50_00_000_01))
    assert a != b


def test_compute_proposal_hash_changes_when_risk_grade_changes() -> None:
    a = compute_proposal_hash(_proposal(risk_grade=RiskGrade.B))
    b = compute_proposal_hash(_proposal(risk_grade=RiskGrade.C))
    assert a != b
