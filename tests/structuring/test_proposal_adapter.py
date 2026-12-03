"""T-PRA-01..: building a contract `LoanProposal`. Expected field values are written by hand."""

from __future__ import annotations

import re

import pytest
from pydantic import ValidationError

from saakshya.agents.structuring.contract_adapter import build_proposal, proposal_id
from saakshya.contracts.proposal import ProposalScenario, compute_proposal_hash

pytestmark = pytest.mark.unit

ID_RE = re.compile(r"^PROP-[0-9a-f]{16}$")


def _make(**over: object) -> object:
    args: dict[str, object] = {
        "case_id": "CASE-AAA001",
        "run_no": 1,
        "amount_paise": 200_000_000,
        "tenure_months": 36,
        "emi_paise": 6_700_000,
        "rate_bps": 1300,
        "binding_constraint": "REQUESTED",
        "risk_grade": "B",
        "sanctionable": True,
        "rounding_unit_paise": 1_000_000,
    }
    args.update(over)
    return build_proposal(**args)  # type: ignore[arg-type]


def test_t_pra_01_fields_are_copied_exactly() -> None:
    p = _make()
    assert p.amount_paise == 200_000_000  # type: ignore[attr-defined]
    assert p.tenure_months == 36  # type: ignore[attr-defined]
    assert p.emi_paise == 6_700_000  # type: ignore[attr-defined]
    assert p.rate_bps == 1300  # type: ignore[attr-defined]
    assert p.binding_constraint == "REQUESTED"  # type: ignore[attr-defined]
    assert p.risk_grade == "B"  # type: ignore[attr-defined]
    assert p.scenarios == ()  # type: ignore[attr-defined]


def test_t_pra_02_hash_is_the_contract_hash_and_stable() -> None:
    p = _make()
    assert p.proposal_hash == compute_proposal_hash(p)  # type: ignore[attr-defined, arg-type]
    assert p.proposal_hash == _make().proposal_hash  # type: ignore[attr-defined]
    assert p.proposal_hash != _make(amount_paise=100_000_000).proposal_hash  # type: ignore[attr-defined]


def test_t_pra_03_id_is_deterministic_and_per_case_and_run() -> None:
    assert ID_RE.match(proposal_id("CASE-AAA001", 1))
    assert proposal_id("CASE-AAA001", 1) == proposal_id("CASE-AAA001", 1)
    assert proposal_id("CASE-AAA001", 1) != proposal_id("CASE-AAA001", 2)
    assert proposal_id("CASE-AAA001", 1) != proposal_id("CASE-AAA002", 1)


def test_t_pra_04_up_to_three_scenarios_and_no_more() -> None:
    scenario = ProposalScenario(
        label="CONSERVATIVE",
        amount_paise=100_000_000,
        tenure_months=24,
        emi_paise=4_800_000,
        rate_bps=1300,
        binding_constraint="DSCR_CAPACITY",
    )
    assert len(_make(scenarios=(scenario,) * 3).scenarios) == 3  # type: ignore[attr-defined]
    with pytest.raises(ValidationError):
        _make(scenarios=(scenario,) * 4)


@pytest.mark.parametrize(
    "bad",
    [
        {"amount_paise": -1},
        {"tenure_months": 0},
        {"rate_bps": -5},
        {"binding_constraint": "NONE_FEASIBLE"},
        {"risk_grade": "Z"},
    ],
)
def test_t_pra_05_invalid_values_are_rejected(bad: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        _make(**bad)


def test_t_pra_06_none_feasible_with_amount_above_zero_is_refused() -> None:
    """CCR-002 item 6: NONE_FEASIBLE requires amount_paise == 0, emi_paise == 0 and
    sanctionable False."""
    with pytest.raises(ValidationError, match="NONE_FEASIBLE"):
        _make(binding_constraint="NONE_FEASIBLE", amount_paise=1)
