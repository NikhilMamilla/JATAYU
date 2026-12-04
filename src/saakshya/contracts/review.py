"""ReviewPacket: everything the officer sees before deciding. CCR-004 item 4 (decisions B4).

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

Built by the store function `get_review_packet`, so the four binding values (`case_version`,
`run_no`, `proposal_hash`, `cam_hash`) always come from the same code that checks them at
decision time — the API cannot assemble a wrong binding. `BlockingSummary` is this module's own
minimal, PROVISIONAL design for "a blocking summary" (no field list given anywhere beyond that
phrase): whether the case is currently blocked, and which open objections are the reason.
"""

from __future__ import annotations

from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from saakshya.contracts.cam import CamVersion
from saakshya.contracts.case import CaseRecord
from saakshya.contracts.enums import ObjectionStatus
from saakshya.contracts.findings import Finding
from saakshya.contracts.ids import ObjectionId
from saakshya.contracts.metrics import Metric
from saakshya.contracts.objections import Objection
from saakshya.contracts.policy import PolicyResult
from saakshya.contracts.proposal import LoanProposal
from saakshya.contracts.risk import RiskAssessment

_SHA256_HEX = r"^[0-9a-f]{64}$"


def objection_blocks_approval(objection: Objection) -> bool:
    """The one definition of "blocks approval" (CCR-002 item 5, decided): `True` only for an
    `OPEN` objection with `origin == "RULE"`. An LLM-origin objection is advisory — shown to the
    officer, answerable, included in the CAM — but never blocks, whatever its status. Every
    site that decides whether a case can be approved must call this, not re-derive it:
    `store.decisions` (the approval invariant), `store.lifecycle.get_review_packet`
    (`ReviewPacket.blocking`), `api.lifecycle_services._blocking_view`, `api.dev_services
    ._blocking`."""
    return objection.status == ObjectionStatus.OPEN and objection.origin == "RULE"


class BlockingSummary(BaseModel):
    """Whether the case is currently blocked from a decision, and why."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    blocked: bool
    blocking_objection_ids: tuple[ObjectionId, ...] = ()

    @model_validator(mode="after")
    def _blocked_matches_objection_ids(self) -> Self:
        if self.blocked != bool(self.blocking_objection_ids):
            raise ValueError("blocked must be true iff blocking_objection_ids is non-empty")
        return self


class ReviewPacket(BaseModel):
    """Everything the officer needs to review one case before deciding. Producer: the store's
    `get_review_packet`. Consumer: the decision API, the review UI."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    case: CaseRecord
    proposal: LoanProposal
    cam_version: CamVersion
    objections: tuple[Objection, ...] = ()
    policy_results: tuple[PolicyResult, ...] = ()
    metrics: tuple[Metric, ...] = ()
    findings: tuple[Finding, ...] = ()
    risk_assessment: RiskAssessment | None = None
    blocking: BlockingSummary
    case_version: int = Field(ge=1)
    run_no: int = Field(ge=1)
    proposal_hash: str = Field(pattern=_SHA256_HEX)
    cam_hash: str = Field(pattern=_SHA256_HEX)

    @model_validator(mode="after")
    def _binding_values_match_embedded_records(self) -> Self:
        if self.case_version != self.case.case_version:
            raise ValueError("case_version must match case.case_version")
        if self.run_no != self.proposal.run_no:
            raise ValueError("run_no must match proposal.run_no")
        if self.run_no != self.cam_version.run_no:
            raise ValueError("run_no must match cam_version.run_no")
        if self.proposal_hash != self.proposal.proposal_hash:
            raise ValueError("proposal_hash must match proposal.proposal_hash")
        if self.cam_hash != self.cam_version.cam_hash:
            raise ValueError("cam_hash must match cam_version.cam_hash")
        return self

    @model_validator(mode="after")
    def _blocking_objection_ids_are_open(self) -> Self:
        blocking_ids = {o.objection_id for o in self.objections if objection_blocks_approval(o)}
        if set(self.blocking.blocking_objection_ids) != blocking_ids:
            raise ValueError(
                "blocking.blocking_objection_ids must be exactly the objections that "
                "objection_blocks_approval() says block (OPEN and origin RULE)"
            )
        return self
