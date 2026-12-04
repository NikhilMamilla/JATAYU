"""Decision: the officer's final call, bound to the exact versions reviewed. master.md 7.2 #16.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

Supersedes the master-prompt-verbatim v0.1 shape per CCR-004 item 4b (decisions B4b, v0.2):
split into `DecisionRequest` (what the API passes to `submit_decision`, with **no officer
field** — the officer identity can never come from the request body) and `Decision` (the stored
record, with `decided_by`/`decided_by_role` set by the lifecycle function from the authenticated
user). `officer_id` -> `decided_by`; `idem_key` -> `idempotency_key`, now pattern-constrained.
`AuthenticatedUser` is deliberately NOT a contract type (Rishith's own recommendation, HA-3):
lifecycle functions take a plain `actor_user_id: str` and re-read role/`disabled` inside the DB
transaction. This model enforces only the self-contained half of the reason-text rule —
`reason_text` required for REJECT/SEND_BACK — because "APPROVE with any cleared OVERRIDABLE
objection also requires reason_text" needs the case's actual objections, which neither model
carries; that half is enforced by the writer/store layer (W1-07), not invented here.
"""

from __future__ import annotations

from datetime import datetime
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from saakshya.contracts.enums import DecisionKind, Role
from saakshya.contracts.ids import CaseId, DecisionId

_SHA256_HEX = r"^[0-9a-f]{64}$"
_IDEMPOTENCY_KEY_PATTERN = r"^[A-Za-z0-9-]{16,64}$"


def _reason_required_for_reject_or_send_back(kind: DecisionKind, reason_text: str | None) -> None:
    if kind in (DecisionKind.REJECT, DecisionKind.SEND_BACK) and not reason_text:
        raise ValueError(f"reason_text is required for {kind.value}")


class DecisionRequest(BaseModel):
    """What the API passes to `submit_decision`. Producer: the decision API router. Consumer:
    the `submit_decision` lifecycle function. No officer/user field."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    case_id: CaseId
    kind: DecisionKind
    case_version: int = Field(ge=1)
    run_no: int = Field(ge=1)
    proposal_hash: str = Field(pattern=_SHA256_HEX)
    cam_hash: str = Field(pattern=_SHA256_HEX)
    reason_text: str | None = Field(default=None, min_length=1, max_length=2000)
    idempotency_key: str = Field(pattern=_IDEMPOTENCY_KEY_PATTERN)

    @model_validator(mode="after")
    def _reason_required(self) -> Self:
        _reason_required_for_reject_or_send_back(self.kind, self.reason_text)
        return self


class Decision(BaseModel):
    """The officer's recorded decision, bound to the exact case/proposal/CAM version reviewed
    (PROJECT_BRAIN.md: "approval must be tied to the exact case/run/proposal/CAM/version that
    the officer reviewed"). Producer: `submit_decision` (sets `decided_by`/`decided_by_role`
    from the authenticated user, never from the request). Consumer: audit, ledger."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    decision_id: DecisionId
    case_id: CaseId
    kind: DecisionKind
    case_version: int = Field(ge=1)
    run_no: int = Field(ge=1)
    proposal_hash: str = Field(pattern=_SHA256_HEX)
    cam_hash: str = Field(pattern=_SHA256_HEX)
    reason_text: str | None = Field(default=None, min_length=1, max_length=2000)
    idempotency_key: str = Field(pattern=_IDEMPOTENCY_KEY_PATTERN)
    decided_by: str = Field(min_length=1)
    decided_by_role: Role
    decided_at: datetime

    @model_validator(mode="after")
    def _reason_required(self) -> Self:
        _reason_required_for_reject_or_send_back(self.kind, self.reason_text)
        return self
