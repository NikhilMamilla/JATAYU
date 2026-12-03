"""Round-trip, invalid-example, and hash-determinism tests for proposal.py (CCR-002 item 6)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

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
        "sanctionable": True,
        "rounding_unit_paise": 1_00_000,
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
        label="REQUESTED",
        amount_paise=1,
        tenure_months=12,
        emi_paise=1,
        rate_bps=100,
        binding_constraint="REQUESTED",
    )
    with pytest.raises(ValidationError):
        _proposal(scenarios=(scenario, scenario, scenario, scenario))


def test_loan_proposal_rejects_unknown_binding_constraint() -> None:
    with pytest.raises(ValidationError):
        _proposal(binding_constraint="SOMETHING_ELSE")


def test_loan_proposal_accepts_new_binding_constraints() -> None:
    for value in ("MIN_TICKET", "TENURE_LIMIT"):
        assert _proposal(binding_constraint=value).binding_constraint == value


def test_proposal_scenario_rejects_free_text_label() -> None:
    with pytest.raises(ValidationError):
        ProposalScenario(
            label="SOMETHING_ELSE",
            amount_paise=1,
            tenure_months=12,
            emi_paise=1,
            rate_bps=100,
            binding_constraint="REQUESTED",
        )


def test_proposal_scenario_accepts_enum_labels() -> None:
    for label in ("REQUESTED", "RECOMMENDED", "CONSERVATIVE"):
        scenario = ProposalScenario(
            label=label,
            amount_paise=1,
            tenure_months=12,
            emi_paise=1,
            rate_bps=100,
            binding_constraint="REQUESTED",
        )
        assert scenario.label == label


def test_none_feasible_requires_zero_amount_and_emi_and_not_sanctionable() -> None:
    proposal = _proposal(
        binding_constraint="NONE_FEASIBLE",
        amount_paise=0,
        emi_paise=0,
        sanctionable=False,
    )
    assert proposal.sanctionable is False


def test_none_feasible_with_nonzero_amount_rejected() -> None:
    with pytest.raises(ValidationError, match="NONE_FEASIBLE"):
        _proposal(
            binding_constraint="NONE_FEASIBLE",
            amount_paise=100,
            emi_paise=0,
            sanctionable=False,
        )


def test_none_feasible_sanctionable_rejected() -> None:
    with pytest.raises(ValidationError, match="NONE_FEASIBLE"):
        _proposal(
            binding_constraint="NONE_FEASIBLE",
            amount_paise=0,
            emi_paise=0,
            sanctionable=True,
        )


def test_sanctionable_requires_amount_above_zero() -> None:
    with pytest.raises(ValidationError, match="amount_paise > 0"):
        _proposal(binding_constraint="DSCR_CAPACITY", amount_paise=0, sanctionable=True)


def test_sanctionable_requires_not_none_feasible() -> None:
    with pytest.raises(ValidationError):
        _proposal(
            binding_constraint="NONE_FEASIBLE",
            amount_paise=100,
            emi_paise=0,
            sanctionable=True,
        )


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


def test_compute_proposal_hash_changes_when_rounding_unit_changes() -> None:
    """CCR-002 item 6: rounding_unit_paise is part of the hashed shape."""
    a = compute_proposal_hash(_proposal(rounding_unit_paise=1_00_000))
    b = compute_proposal_hash(_proposal(rounding_unit_paise=5_00_000))
    assert a != b
