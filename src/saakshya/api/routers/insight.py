"""The officer's helpers: the question box on every page, the what-if slider, what to ask the owner, and the trial on a
copy of the audit trail. Every route here is a read: it stores nothing, decides nothing and sends nothing."""

from __future__ import annotations

from typing import Annotated

from anyio import to_thread
from fastapi import APIRouter, Path, Query, Request

from saakshya.api.auth import AnyRoleDep, DeciderDep
from saakshya.api.deps import ServicesDep
from saakshya.api.errors import ApiError, error_responses
from saakshya.api.insight_view import (
    BriefView,
    ChainTrialView,
    HelperBody,
    HelperView,
    IdentifiedView,
    PlanView,
    plan_view,
)
from saakshya.api.way_view import WayView, way_view
from saakshya.ingestion.identify import identify
from saakshya.ingestion.validate.limits import IngestLimits

router = APIRouter(tags=["insight"])
_ERRORS = error_responses(401, 403, 404, 409, 422, 503)
_LIMITS = IngestLimits()
CaseIdPath = Annotated[str, Path(pattern=r"^[A-Za-z0-9-]{1,64}$")]


@router.post("/api/v1/insight/questions", response_model=HelperView, responses=_ERRORS)
def ask_helper(body: HelperBody, user: AnyRoleDep, services: ServicesDep) -> HelperView:
    """One question about the cases, the lending rules or this app."""
    return services.ask_desk(body.question, body.case_id)


@router.get("/api/v1/insight/cases/{case_id}/plan", response_model=PlanView, responses=_ERRORS)
def get_plan(
    case_id: CaseIdPath,
    user: AnyRoleDep,
    services: ServicesDep,
    amount_paise: Annotated[int, Query(ge=10_000_00, le=10_000_000_00_00)],
    months: Annotated[int, Query(ge=1, le=120)],
    sales_fall_pct: Annotated[int, Query(ge=0, le=50)] = 0,
) -> PlanView:
    """The EMI and the cover for another amount or time, and how far the sales may fall before the
    loan no longer holds. The proposal of the case does not change."""
    packet = services.get_review_packet(case_id)
    if packet is None:
        raise ApiError("E-API-005")
    done = plan_view(packet, amount_paise, months, sales_fall_pct)
    if (
        done is None
    ):  # the yearly cash of the business is not known, so there is nothing to work with
        raise ApiError("E-API-008", {"missing": "CFADS_ANNUAL"})
    return done


@router.get("/api/v1/insight/cases/{case_id}/brief", response_model=BriefView, responses=_ERRORS)
def get_brief(case_id: CaseIdPath, user: AnyRoleDep, services: ServicesDep) -> BriefView:
    """Questions for the owner, a draft letter that asks for papers, and companies shared with other cases."""
    done = services.get_brief(case_id)
    if done is None:
        raise ApiError("E-API-005")
    return done


@router.get("/api/v1/insight/cases/{case_id}/way", response_model=WayView, responses=_ERRORS)
def get_way(case_id: CaseIdPath, user: DeciderDep, services: ServicesDep) -> WayView:
    """What stands in the way of a yes, who can settle it, and what moved the grade. Only for a person who decides."""
    done = way_view(services, case_id)
    if done is None:
        raise ApiError("E-API-005")
    return done


@router.post("/api/v1/insight/audit-trial", response_model=ChainTrialView, responses=_ERRORS)
def try_audit(
    user: DeciderDep, services: ServicesDep, seq: Annotated[int | None, Query(ge=1)] = None
) -> ChainTrialView:
    """Change one line in a copy of the audit trail and say where the check finds it. The real one is only read."""
    done = services.try_audit(seq)
    if done is None:
        raise ApiError("E-API-005")
    return done


@router.post(
    "/api/v1/uploads/identify",
    response_model=IdentifiedView,
    responses=error_responses(401, 403, 413, 422),
)
async def identify_file(request: Request, user: DeciderDep) -> IdentifiedView:
    """What one PDF is, before it belongs to a case. The body is the file; nothing of it is kept."""
    data = bytearray()
    async for part in request.stream():
        data += part
        if len(data) > _LIMITS.max_file_bytes:
            raise ApiError("E-UPL-005")
    if not data:
        raise ApiError("E-UPL-007")
    found = await to_thread.run_sync(lambda: identify(bytes(data), _LIMITS))
    return IdentifiedView(
        doc_type=found.doc_type.value,
        sure=found.sure,
        points=found.points,
        next_best=found.next_best.value if found.next_best else None,
        next_points=found.next_points,
        pages=found.pages,
        name=found.name,
        period=list(found.period) if found.period else None,
        ifsc=found.ifsc,
        warnings=list(found.warnings),
        error_code=found.error_code,
    )
