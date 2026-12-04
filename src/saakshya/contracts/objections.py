"""Objection: one Challenger-raised blocker, hard or overridable.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

Master spec verbatim (NIKHIL_WEEK01_MASTER.md 7.2 #10). `OBJECTION_CODES` (codes.py) is used
here only to decide the ev_ids exemption, not as a blanket code validator — most Challenger
objection codes are open for CCR and would otherwise always fail (DECISIONS_LOG 2026-12-01).
`answered_by` is a plain identifier (`str`), not `Role`: the master names no type and `Role` is a
vocabulary of roles, not an identity — a design choice, not an architecture requirement.

`summary` and the CLEARED-requires-an-answer validator complete CCR-004 item 4 (decisions
B4/E3): the UI must show what the objection says, and routing still never reads it.

`raised_by` (v0.2.1): the agent that produced this objection, distinct from `owner_agent` (who
must act on it). Added so `store.agent_writer.StoreAgentWriter.write_objection` can enforce the
same "writer's bound agent must match the record's own producer field" rule `write_finding`/
`write_metric`/`write_message` already enforce — `Objection` previously carried no such field
(flagged as a gap in `store/agent_writer.py`'s v0.2 module docstring; this closes it).

`origin`/`phase`/`checklist_item_id` (CCR-002 item 5, contracts 0.2.4): an LLM-origin objection
is advisory, never a blocker (`review.objection_blocks_approval`) — a hallucinating model must
not block or silently clear a case. `basis` (added here, not explicitly listed in CCR-002 item
5's own field list, but required by the validator it does ask for: "basis INFERRED" for an
LLM-origin objection presupposes the field exists) defaults to `OBSERVED` for an ordinary
deterministic (RULE-origin) objection — the checklist directly observed a rule outcome.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from saakshya.contracts.codes import OBJECTION_CODES
from saakshya.contracts.enums import AgentName, BlockerClass, FactBasis, ObjectionStatus, Severity
from saakshya.contracts.ids import EvidenceId, ObjectionId
from saakshya.contracts.text import UntrustedText

ObjectionOrigin = Literal["RULE", "LLM"]
ObjectionPhase = Literal["PRE_CAM", "POST_CAM"]


class Objection(BaseModel):
    """One objection raised by the Challenger. Producer: Challenger. Consumer: owning agent
    (re-run), human review. An objection without `ev_ids` is invalid unless its code is in the
    small structural set (`OBJECTION_CODES`, e.g. `AGENT_FAILED`). A HARD objection can never be
    `CLEARED` (only `OPEN` or `SUPERSEDED` by a re-run that no longer raises it). `CLEARED`
    requires `answer_text`, `answered_by` and `answered_at` (decisions E3)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    objection_id: ObjectionId
    code: str = Field(min_length=1)
    severity: Severity
    blocker_class: BlockerClass
    owner_agent: AgentName
    raised_by: AgentName
    basis: FactBasis = FactBasis.OBSERVED
    origin: ObjectionOrigin = "RULE"
    phase: ObjectionPhase = "PRE_CAM"
    checklist_item_id: str | None = None
    summary: UntrustedText = Field(min_length=1, max_length=500)
    status: ObjectionStatus
    ev_ids: tuple[EvidenceId, ...] = ()
    answer_text: str | None = None
    answered_by: str | None = None
    answered_at: datetime | None = None

    @model_validator(mode="after")
    def _llm_origin_is_advisory_shaped(self) -> Self:
        if self.origin == "LLM":
            medium_or_below = (Severity.INFO, Severity.LOW, Severity.MEDIUM)
            if self.severity not in medium_or_below:
                raise ValueError("an LLM-origin objection must have severity <= MEDIUM")
            if self.blocker_class != BlockerClass.OVERRIDABLE:
                raise ValueError("an LLM-origin objection must have blocker_class OVERRIDABLE")
            if self.basis != FactBasis.INFERRED:
                raise ValueError("an LLM-origin objection must have basis INFERRED")
        return self

    @model_validator(mode="after")
    def _ev_ids_required_unless_structural(self) -> Self:
        if not self.ev_ids and self.code not in OBJECTION_CODES:
            raise ValueError(
                f"objection code {self.code!r} requires ev_ids (not in the structural set "
                f"{sorted(OBJECTION_CODES)!r})"
            )
        return self

    @model_validator(mode="after")
    def _hard_objection_never_cleared(self) -> Self:
        if self.blocker_class == BlockerClass.HARD and self.status == ObjectionStatus.CLEARED:
            raise ValueError("a HARD objection can never reach status CLEARED")
        return self

    @model_validator(mode="after")
    def _cleared_requires_an_answer(self) -> Self:
        if self.status == ObjectionStatus.CLEARED and (
            not self.answer_text or not self.answered_by or self.answered_at is None
        ):
            raise ValueError(
                "a CLEARED objection requires answer_text, answered_by and answered_at"
            )
        return self
