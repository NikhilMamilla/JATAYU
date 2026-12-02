"""Answering objections and deciding on a case. Owner: Rishith.

Only officers and admins (checked here as a convenience; the store re-checks inside its transaction, HA-3).
The decider's identity always comes from the token: the request body has no user field (extra="forbid").
Binding values (case_version, run_no, proposal_hash, cam_hash) are passed through untouched; the services
layer rejects a mismatch with E-DEC-001. There is no endpoint that moves money: APPROVE means
"approve for sanction", which produces a DRAFT sanction record only.

The approval rules are NOT re-implemented here. The services layer (Week 2: `store.lifecycle.submit_decision`)
decides; this router only translates the store's typed refusals into catalogue codes (`STORE_DECISION_ERRORS`).
"""

from __future__ import annotations

from typing import Annotated, Final

from fastapi import APIRouter, Path

from saakshya.api.auth import DeciderDep
from saakshya.api.deps import (
    AuditEntry,
    IdempotencyKeyDep,
    IdempotencyStoreDep,
    RequestIdDep,
    ServicesDep,
)
from saakshya.api.errors import ApiError, error_responses
from saakshya.api.schemas import (
    AnswerObjectionRequest,
    AuditAction,
    DecisionRequestBody,
    DecisionView,
    ObjectionView,
)
from saakshya.store.decisions import (
    IdempotencyConflictError,
    OpenCriticalObjectionError,
    PolicyBlockedError,
    ReasonTextRequiredError,
    RoleNotAllowedError,
    StaleApprovalError,
)

STORE_DECISION_ERRORS: Final[dict[type[Exception], str]] = {
    StaleApprovalError: "E-DEC-001",
    OpenCriticalObjectionError: "E-DEC-002",
    RoleNotAllowedError: "E-DEC-003",
    IdempotencyConflictError: "E-DEC-004",
    PolicyBlockedError: "E-DEC-006",
    ReasonTextRequiredError: "E-DEC-007",
}
"""`store.decisions` refusal type -> catalogue code (same mapping as the store's own `_ERROR_TYPES`)."""

router = APIRouter(prefix="/api/v1/cases", tags=["decisions"])
IdPath = Annotated[str, Path(pattern=r"^[A-Za-z0-9-]{1,64}$")]
_ERRORS = error_responses(401, 403, 404, 409, 422, 428, 503)


@router.post(
    "/{case_id}/objections/{objection_id}/answer", response_model=ObjectionView, responses=_ERRORS
)
def answer_objection(
    case_id: IdPath,
    objection_id: IdPath,
    body: AnswerObjectionRequest,
    user: DeciderDep,
    services: ServicesDep,
    idem_key: IdempotencyKeyDep,
    idem: IdempotencyStoreDep,
    request_id: RequestIdDep,
) -> ObjectionView:
    """Written answer to an OVERRIDABLE objection. HARD objections cannot be answered (E-DEC-005)."""

    def action() -> ObjectionView:
        answered = services.answer_objection(user, case_id, objection_id, body.answer_text)
        services.record_audit(
            AuditEntry(
                AuditAction.OBJECTION_ANSWERED,
                request_id,
                user.user_id,
                case_id,
                subject_ref=objection_id,
            )
        )
        return answered

    fingerprint = idem.fingerprint("POST answer", case_id, objection_id, body.model_dump_json())
    return idem.run(f"{user.user_id}:answer:{case_id}", idem_key, fingerprint, "E-API-003", action)


@router.post("/{case_id}/decision", response_model=DecisionView, responses=_ERRORS)
def submit_decision(
    case_id: IdPath,
    body: DecisionRequestBody,
    user: DeciderDep,
    services: ServicesDep,
    idem_key: IdempotencyKeyDep,
    idem: IdempotencyStoreDep,
    request_id: RequestIdDep,
) -> DecisionView:
    """APPROVE (for sanction, draft only), REJECT or SEND_BACK. The services layer audits accept and refuse."""

    def action() -> DecisionView:
        try:
            return services.submit_decision(user, case_id, body, idem_key, request_id)
        except tuple(STORE_DECISION_ERRORS) as refusal:
            raise ApiError(STORE_DECISION_ERRORS[type(refusal)]) from refusal

    fingerprint = idem.fingerprint("POST decision", case_id, body.model_dump_json())
    return idem.run(
        f"{user.user_id}:decision:{case_id}", idem_key, fingerprint, "E-DEC-004", action
    )
