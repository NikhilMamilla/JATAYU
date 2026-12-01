"""Decision: the officer's final call, bound to the exact versions reviewed. master.md 7.2 #16.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

`officer_id` is a plain `str` (same reasoning as `Objection.answered_by`): the master names no
type, and `Role` is a vocabulary, not an identity. This model enforces only the
self-contained half of the master's rule — `reason_text` required for REJECT/SEND_BACK — because
the other half ("APPROVE with any cleared OVERRIDABLE objection") needs the case's objections,
which this model does not carry; that half must be enforced by the writer/store layer (W1-07),
not invented here. Logged in DECISIONS_LOG 2026-12-01.
"""

from __future__ import annotations

from datetime import datetime
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from saakshya.contracts.enums import DecisionKind
from saakshya.contracts.ids import CaseId, DecisionId

_SHA256_HEX = r"^[0-9a-f]{64}$"


class Decision(BaseModel):
    """The officer's recorded decision, bound to the exact case/proposal/CAM version reviewed
    (PROJECT_BRAIN.md: "approval must be tied to the exact case/run/proposal/CAM/version that
    the officer reviewed"). Producer: the decision API. Consumer: audit, ledger."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    decision_id: DecisionId
    case_id: CaseId
    kind: DecisionKind
    officer_id: str = Field(min_length=1)
    case_version: int = Field(ge=1)
    run_no: int = Field(ge=1)
    proposal_hash: str = Field(pattern=_SHA256_HEX)
    cam_hash: str = Field(pattern=_SHA256_HEX)
    reason_text: str | None = None
    idem_key: str = Field(min_length=1)
    decided_at: datetime

    @model_validator(mode="after")
    def _reason_required_for_reject_or_send_back(self) -> Self:
        if self.kind in (DecisionKind.REJECT, DecisionKind.SEND_BACK) and not self.reason_text:
            raise ValueError(f"reason_text is required for {self.kind.value}")
        return self
