"""A message to the customer: the address of the business, the drafts, and one mail for each sending.

Nothing is sent by itself: an officer reads the draft and presses Send, then says yes again."""

from __future__ import annotations

from dataclasses import replace

from fastapi import APIRouter, Request

from saakshya.api.auth import AnyRoleDep, DeciderDep
from saakshya.api.deps import ClockDep, IdempotencyKeyDep, RequestIdDep, ServicesDep
from saakshya.api.errors import ApiError, error_responses
from saakshya.api.mailer import Mailer
from saakshya.api.message_view import (
    SAYS,
    STATUS_OF,
    ContactBody,
    ContactView,
    MessageBoxView,
    SendBody,
    SendResult,
    message_box,
    result_view,
)
from saakshya.api.routers.cases import CaseIdPath

router = APIRouter(prefix="/api/v1/cases", tags=["messages"])
_ERRORS = error_responses(401, 403, 404, 409, 422, 428, 503)


def _mailer(request: Request) -> Mailer:
    mailer: Mailer = request.app.state.mailer
    return mailer


@router.get("/{case_id}/message", response_model=MessageBoxView, responses=_ERRORS)
def get_message_box(
    case_id: CaseIdPath, user: AnyRoleDep, services: ServicesDep, clock: ClockDep, request: Request
) -> MessageBoxView:
    """Drafts and the address for an officer; for an analyst only what was sent."""
    box = message_box(services, _mailer(request), clock, user, case_id)
    if box is None:
        raise ApiError("E-API-005")
    return box


@router.put("/{case_id}/contact", response_model=ContactView, responses=_ERRORS)
def set_contact(
    case_id: CaseIdPath,
    body: ContactBody,
    user: DeciderDep,
    services: ServicesDep,
    request: Request,
) -> ContactView:
    """Store, change or take away the e-mail address of the business."""
    services.set_email(user, case_id, body.email)
    line = _mailer(request).added_line(body.email) if body.email else None
    return ContactView(email=body.email, added_line=line)


@router.post("/{case_id}/message", response_model=SendResult, responses=_ERRORS)
def send_message(
    case_id: CaseIdPath,
    body: SendBody,
    user: DeciderDep,
    services: ServicesDep,
    clock: ClockDep,
    key: IdempotencyKeyDep,
    request_id: RequestIdDep,
    request: Request,
) -> SendResult:
    """Send one mail. The store keeps the message as "sending" first, so a second click, a reload or a crash can't
    send it twice. A refusal comes back as a sentence for the officer, never as a text of the mail server."""
    mailer = _mailer(request)
    problem = mailer.problem()
    if problem is not None:
        return SendResult(sent=False, note=SAYS[problem], message=None)
    if not mailer.may_send_to(body.to):
        return SendResult(sent=False, note=SAYS["NOT_ALLOWED"], message=None)
    text = mailer.full_text(body.to, body.text)  # what is kept is what goes out
    message, new = services.begin_message(
        user, case_id, key, language=body.language, to=body.to, subject=body.subject, text=text
    )
    if new:
        outcome = mailer.send(body.to, body.subject, body.text)
        status = STATUS_OF.get(outcome, "FAILED")
        why = None if status == "SENT" else outcome
        services.finish_message(message, status, why, request_id)
        message = replace(message, status=status, problem=why, finished_at=clock.now().isoformat())
    return result_view(message, services, clock)
