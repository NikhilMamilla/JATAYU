"""The register of approved loans. One read for every signed-in user; no route changes an entry."""

from __future__ import annotations

from fastapi import APIRouter

from saakshya.api.auth import AnyRoleDep
from saakshya.api.deps import ServicesDep
from saakshya.api.errors import error_responses
from saakshya.api.sanctions_view import SanctionsView

router = APIRouter(tags=["sanctions"])


@router.get(
    "/api/v1/sanctions", response_model=SanctionsView, responses=error_responses(401, 403, 503)
)
def list_sanctions(user: AnyRoleDep, services: ServicesDep) -> SanctionsView:
    """The approved loans, newest first. Each is a draft entry in a practice ledger; no money moves."""
    return services.list_sanctions()
