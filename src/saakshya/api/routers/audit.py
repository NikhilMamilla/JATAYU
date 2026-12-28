"""Audit trail read and hash-chain verification. Owner: Rishith.

The chain itself is written and verified by the store (Nikhil); this router only exposes it.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from saakshya.api.auth import AdminDep, DeciderDep
from saakshya.api.deps import AuditEntry, RequestIdDep, ServicesDep, SettingsDep
from saakshya.api.errors import error_responses
from saakshya.api.routers.cases import page_window
from saakshya.api.schemas import (
    AuditAction,
    AuditCheckpointView,
    AuditListResponse,
    AuditVerifyResponse,
)

router = APIRouter(prefix="/api/v1/audit", tags=["audit"])
_ERRORS = error_responses(401, 403, 422, 503)


@router.get("", response_model=AuditListResponse, responses=_ERRORS)
def list_audit(
    user: DeciderDep,
    services: ServicesDep,
    settings: SettingsDep,
    case_id: Annotated[str | None, Query(pattern=r"^[A-Za-z0-9-]{1,64}$")] = None,
    action: Annotated[AuditAction | None, Query()] = None,
    decisions: Annotated[
        bool, Query(description="only the decisions, and the refused ones")
    ] = False,
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    page_size: Annotated[int | None, Query(ge=1)] = None,
) -> AuditListResponse:
    """Officers and admins. Newest first."""
    offset, limit = page_window(page, page_size, settings.page_size_default, settings.page_size_max)
    items, total = services.list_audit(case_id, action, offset, limit, decisions_only=decisions)
    return AuditListResponse(items=items, page=page, page_size=limit, total=total)


@router.get("/verify", response_model=AuditVerifyResponse, responses=_ERRORS)
def verify_audit(
    user: AdminDep, services: ServicesDep, request_id: RequestIdDep
) -> AuditVerifyResponse:
    """Admins only. Runs the hash-chain verification and records that it was run."""
    result = services.verify_audit_chain()
    services.record_audit(
        AuditEntry(
            AuditAction.AUDIT_CHAIN_VERIFIED,
            request_id,
            user.user_id,
            error_code=None if result.ok else "E-SYS-001",
            subject_ref=None
            if result.first_broken_seq is None
            else f"seq:{result.first_broken_seq}",
        )
    )
    return result


@router.get("/checkpoint", response_model=AuditCheckpointView, responses=_ERRORS)
def audit_checkpoint(user: DeciderDep, services: ServicesDep) -> AuditCheckpointView:
    """Officers and admins. The last line, to be kept elsewhere. It protects only what was written before it."""
    return services.audit_checkpoint()
