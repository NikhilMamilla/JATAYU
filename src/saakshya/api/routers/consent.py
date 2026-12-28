"""A record of the applicant's consent: read by every role, added by an officer or admin, never changed.

It records; it does not block analysis, and nothing else reads it. No audit action of its own."""

from __future__ import annotations

from fastapi import APIRouter, status

from saakshya.api.auth import AnyRoleDep, DeciderDep
from saakshya.api.consent_view import ConsentBody, ConsentListView, ConsentView
from saakshya.api.deps import ServicesDep
from saakshya.api.errors import ApiError, error_responses
from saakshya.api.routers.cases import CaseIdPath

router = APIRouter(prefix="/api/v1/cases", tags=["consent"])
_ERRORS = error_responses(401, 403, 404, 422)


@router.get("/{case_id}/consent", response_model=ConsentListView, responses=_ERRORS)
def list_consent(case_id: CaseIdPath, user: AnyRoleDep, services: ServicesDep) -> ConsentListView:
    """The consent records of the case, oldest first, with the note that must be shown with them."""
    found = services.list_consents(case_id)
    if found is None:
        raise ApiError("E-API-005")
    return found


@router.post(
    "/{case_id}/consent",
    response_model=ConsentView,
    status_code=status.HTTP_201_CREATED,
    responses=_ERRORS,
)
def record_consent(
    case_id: CaseIdPath, body: ConsentBody, user: DeciderDep, services: ServicesDep
) -> ConsentView:
    """Add one record. A wrong record is corrected by adding another one: none is changed or deleted."""
    return services.record_consent(user, case_id, body)
