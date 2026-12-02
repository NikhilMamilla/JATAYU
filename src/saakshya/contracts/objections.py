"""Objection: one Challenger-raised blocker, hard or overridable.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

Master spec verbatim (NIKHIL_WEEK01_MASTER.md 7.2 #10). `OBJECTION_CODES` (codes.py) is used
here only to decide the ev_ids exemption, not as a blanket code validator — most Challenger
objection codes are open for CCR and would otherwise always fail (DECISIONS_LOG 2026-12-01).
`answered_by` is a plain identifier (`str`), not `Role`: the master names no type and `Role` is a
vocabulary of roles, not an identity — a design choice, not an architecture requirement.
"""

from __future__ import annotations

from datetime import datetime
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from saakshya.contracts.codes import OBJECTION_CODES
from saakshya.contracts.enums import AgentName, BlockerClass, ObjectionStatus, Severity
from saakshya.contracts.ids import EvidenceId, ObjectionId


class Objection(BaseModel):
    """One objection raised by the Challenger. Producer: Challenger. Consumer: owning agent
    (re-run), human review. An objection without `ev_ids` is invalid unless its code is in the
    small structural set (`OBJECTION_CODES`, e.g. `AGENT_FAILED`). A HARD objection can never be
    `CLEARED` (only `OPEN` or `SUPERSEDED` by a re-run that no longer raises it)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    objection_id: ObjectionId
    code: str = Field(min_length=1)
    severity: Severity
    blocker_class: BlockerClass
    owner_agent: AgentName
    status: ObjectionStatus
    ev_ids: tuple[EvidenceId, ...] = ()
    answer_text: str | None = None
    answered_by: str | None = None
    answered_at: datetime | None = None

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
