"""LoanProposal and its canonical hash. master.md 7.2 #14.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

`binding_constraint`'s original three values are named explicitly in architecture.md 7
(Structuring: "amount=min(requested, cap, DSCR capacity)") — not invented; CCR-002 item 6 adds
`MIN_TICKET`, `TENURE_LIMIT`, `NONE_FEASIBLE` (contracts 0.2.4; `REQUESTED` is NOT renamed).
`ProposalScenario` has no field list anywhere; it carries the same comparable numeric outputs as
`LoanProposal` itself (minus `proposal_id`/`scenarios`/`proposal_hash`, to avoid unbounded
recursion), logged in DECISIONS_LOG 2026-12-01 as a minimal, PROVISIONAL design.
`ProposalScenario.label` and `LoanProposal.risk_grade` complete CCR-004 item 4 (decisions E5);
CCR-002 item 6 turns `label` into a closed enum and adds `sanctionable`, `rounding_unit_paise`,
`rationale_claim_ids` to `LoanProposal`; all are included in `compute_proposal_hash`'s golden
test (the golden value changes — see CHANGELOG v0.2.4).
"""

from __future__ import annotations

import hashlib
import json
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from saakshya.contracts.ids import CaseId, ClaimId, ProposalId
from saakshya.contracts.money import Paise
from saakshya.contracts.risk import RiskGrade

BindingConstraint = Literal[
    "REQUESTED", "POLICY_CAP", "DSCR_CAPACITY", "MIN_TICKET", "TENURE_LIMIT", "NONE_FEASIBLE"
]
ScenarioLabel = Literal["REQUESTED", "RECOMMENDED", "CONSERVATIVE"]


class ProposalScenario(BaseModel):
    """One alternative structuring considered alongside the chosen `LoanProposal`. PROVISIONAL:
    no field list is specified anywhere beyond "scenarios (max 3)" (DECISIONS_LOG 2026-12-01).
    `label` is a closed enum as of CCR-002 item 6 (contracts 0.2.4; was free text)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    label: ScenarioLabel
    amount_paise: Paise
    tenure_months: int = Field(ge=1, strict=True)
    emi_paise: Paise
    rate_bps: int = Field(ge=0, strict=True)
    binding_constraint: BindingConstraint


class LoanProposal(BaseModel):
    """Structuring's output: the chosen loan terms plus up to 2 alternative scenarios. Producer:
    Structuring agent. Consumer: Challenger, CAM, decision. `proposal_hash` is computed by
    `compute_proposal_hash`, never set independently of it. `sanctionable`/`rounding_unit_paise`/
    `rationale_claim_ids` added by CCR-002 item 6."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    proposal_id: ProposalId
    case_id: CaseId
    run_no: int = Field(ge=1)
    amount_paise: Paise
    tenure_months: int = Field(ge=1, strict=True)
    emi_paise: Paise
    rate_bps: int = Field(ge=0, strict=True)
    binding_constraint: BindingConstraint
    risk_grade: RiskGrade
    sanctionable: bool
    rounding_unit_paise: Paise
    rationale_claim_ids: tuple[ClaimId, ...] = ()
    scenarios: tuple[ProposalScenario, ...] = Field(default=(), max_length=3)
    proposal_hash: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def _none_feasible_shape(self) -> Self:
        if self.binding_constraint == "NONE_FEASIBLE" and (
            self.amount_paise != 0 or self.emi_paise != 0 or self.sanctionable
        ):
            raise ValueError(
                "NONE_FEASIBLE requires amount_paise == 0, emi_paise == 0 and sanctionable False"
            )
        return self

    @model_validator(mode="after")
    def _sanctionable_shape(self) -> Self:
        if self.sanctionable:
            if self.binding_constraint == "NONE_FEASIBLE":
                raise ValueError("sanctionable True requires binding_constraint != NONE_FEASIBLE")
            if self.amount_paise <= 0:
                raise ValueError("sanctionable True requires amount_paise > 0")
        return self


def compute_proposal_hash(proposal: LoanProposal) -> str:
    """Canonical sha256 of `proposal`'s fields, excluding `proposal_hash` itself, as sorted-key
    JSON with Decimals (none currently present) serialised as strings. Deterministic and
    order-independent: dict key order never affects the result. Callers verify a proposal by
    comparing this to `proposal.proposal_hash`; the value of `proposal_hash` at call time is
    irrelevant, since it is always excluded."""

    data = proposal.model_dump(mode="json", exclude={"proposal_hash"})
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
