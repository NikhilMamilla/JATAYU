"""What the Settings page shows and no other page does. For the admin, and read only."""

from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import Field

from saakshya.api.auth import AdminDep
from saakshya.api.deps import ServicesDep
from saakshya.api.errors import error_responses
from saakshya.api.limits_view import LimitsView, limits_view
from saakshya.api.schemas import ApiModel

router = APIRouter(prefix="/api/v1/settings", tags=["settings"])
_ERRORS = error_responses(401, 403, 503)


class MailStatusView(ApiModel):
    set_up: bool = Field(description="A mail server is set up. No address and no reason is sent.")


@router.get("/mail", response_model=MailStatusView, responses=_ERRORS)
def get_mail_status(request: Request, user: AdminDep) -> MailStatusView:
    return MailStatusView(set_up=request.app.state.mailer.problem() is None)


@router.get("/limits", response_model=LimitsView, responses=_ERRORS)
def get_limits(user: AdminDep, services: ServicesDep) -> LimitsView:
    """Which cases would newly fail if one limit were stricter. Nothing is saved."""
    return limits_view(services)
