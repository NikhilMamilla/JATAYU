"""Finding: one detector output, severity-rated and evidence-traced.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

Master spec verbatim (NIKHIL_WEEK01_MASTER.md 7.2 #9). `status` reuses `ObjectionStatus`
(OPEN/CLEARED/SUPERSEDED): the master lists a `status` field but names no dedicated enum for it,
and a finding can be superseded by a re-run the same way an objection can — logged in
DECISIONS_LOG 2026-12-01. CCR-003 item 8's `ev_ids` cap (60) and `params.no_txn_reason` plumbing
are not pre-applied; this module's evidence rule reflects the master's own hard rule only.
"""

from __future__ import annotations

from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from saakshya.contracts.codes import validate_code
from saakshya.contracts.enums import AgentName, FactBasis, ObjectionStatus, Severity
from saakshya.contracts.ids import EvidenceId, FindingId, TxnId, parse_ev_id

FindingParamValue = str | int


class Finding(BaseModel):
    """One finding. Producer: any detecting agent. Consumer: Challenger, CAM, decision.
    A Fraud-agent finding must cite at least one kind-T evidence id, or state
    `params["no_txn_reason"]` (allowed only when `basis == MISSING`)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    finding_id: FindingId
    code: str = Field(min_length=1)
    severity: Severity
    basis: FactBasis
    agent: AgentName
    run_no: int = Field(ge=1)
    summary: str
    params: dict[str, FindingParamValue] = Field(default_factory=dict)
    ev_ids: tuple[EvidenceId, ...] = ()
    txn_ids: tuple[TxnId, ...] = ()
    status: ObjectionStatus = ObjectionStatus.OPEN

    @model_validator(mode="after")
    def _code_is_registered(self) -> Self:
        if not validate_code("finding", self.code):
            raise ValueError(f"unknown finding code: {self.code!r}")
        return self

    @model_validator(mode="after")
    def _fraud_finding_cites_a_transaction(self) -> Self:
        if self.agent != AgentName.FRAUD:
            return self
        has_txn_evidence = any(parse_ev_id(ev).kind == "T" for ev in self.ev_ids)
        if has_txn_evidence:
            return self
        if self.basis == FactBasis.MISSING and "no_txn_reason" in self.params:
            return self
        raise ValueError(
            "a Fraud finding must cite at least one kind-T evidence id, or state "
            "params['no_txn_reason'] with basis MISSING"
        )
