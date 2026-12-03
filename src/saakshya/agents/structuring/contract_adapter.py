"""Build a contract `LoanProposal` from plain, already-computed values.

Owner: Saket. Allowed imports: standard library, contracts. Status: IMPLEMENTED (adapter only).

This module does no arithmetic. Amount, EMI and rate come from the caller (Week 2: from
`ctx.formulas.calc` and the policy pricing table). It only fixes the id, validates the shape and
stamps `proposal_hash` with the contract's own `compute_proposal_hash`.
"""

from __future__ import annotations

import hashlib

from saakshya.contracts.ids import CaseId
from saakshya.contracts.proposal import (
    BindingConstraint,
    LoanProposal,
    ProposalScenario,
    compute_proposal_hash,
)
from saakshya.contracts.risk import RiskGrade

_NO_HASH = "0" * 64


def proposal_id(case_id: CaseId, run_no: int) -> str:
    """Deterministic: the same case and run always give the same id."""
    digest = hashlib.sha256(f"{case_id}|{run_no}".encode()).hexdigest()
    return f"PROP-{digest[:16]}"


def build_proposal(
    *,
    case_id: CaseId,
    run_no: int,
    amount_paise: int,
    tenure_months: int,
    emi_paise: int,
    rate_bps: int,
    binding_constraint: BindingConstraint,
    risk_grade: RiskGrade,
    scenarios: tuple[ProposalScenario, ...] = (),
) -> LoanProposal:
    draft = LoanProposal(
        proposal_id=proposal_id(case_id, run_no),
        case_id=case_id,
        run_no=run_no,
        amount_paise=amount_paise,
        tenure_months=tenure_months,
        emi_paise=emi_paise,
        rate_bps=rate_bps,
        binding_constraint=binding_constraint,
        risk_grade=risk_grade,
        scenarios=scenarios,
        proposal_hash=_NO_HASH,
    )
    return draft.model_copy(update={"proposal_hash": compute_proposal_hash(draft)})
