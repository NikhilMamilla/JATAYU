"""Case list, detail, review packet, evidence read, case creation and run start. Owner: Rishith.

Thin router: reads go to `Services` read methods, writes go to `Services` (Nikhil's lifecycle functions in
Week 2). Writes require an Idempotency-Key; a repeat with the same body returns the original result.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Path, Query, Response, status
from pydantic import StringConstraints

from saakshya.api.activity_view import ActivityView
from saakshya.api.auth import AdminDep, AnyRoleDep, DeciderDep
from saakshya.api.certificate_view import CertificateView
from saakshya.api.deps import (
    IdempotencyKeyDep,
    IdempotencyStoreDep,
    RequestIdDep,
    ServicesDep,
    SettingsDep,
)
from saakshya.api.errors import ApiError, error_responses
from saakshya.api.masking import PAGES_REFUSED
from saakshya.api.report_view import CaseReportView
from saakshya.api.schemas import (
    AnswerView,
    CaseDetail,
    CaseListResponse,
    CaseStatus,
    CreateCaseRequest,
    EvidenceBatch,
    EvidenceView,
    QuestionBody,
    ReviewPacket,
    Role,
    RunStarted,
    WorkflowView,
)

router = APIRouter(prefix="/api/v1/cases", tags=["cases"])
CaseIdPath = Annotated[str, Path(pattern=r"^[A-Za-z0-9-]{1,64}$")]
_ERRORS = error_responses(401, 403, 404, 409, 422, 428, 503)


def page_window(page: int, page_size: int | None, default: int, maximum: int) -> tuple[int, int]:
    """(offset, limit) for 1-based pages. A page size above the configured maximum is a validation error."""
    size = default if page_size is None else page_size
    if size > maximum:
        raise ApiError("E-API-002", {"fields": "query.page_size"})
    return (page - 1) * size, size


@router.get("", response_model=CaseListResponse, responses=_ERRORS)
def list_cases(
    user: AnyRoleDep,
    services: ServicesDep,
    settings: SettingsDep,
    status_filter: Annotated[CaseStatus | None, Query(alias="status")] = None,
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    page_size: Annotated[int | None, Query(ge=1)] = None,
) -> CaseListResponse:
    offset, limit = page_window(page, page_size, settings.page_size_default, settings.page_size_max)
    items, total = services.list_cases(status_filter, offset, limit)
    return CaseListResponse(
        items=items,
        page=page,
        page_size=limit,
        total=total,
        synthetic=any(item.synthetic for item in items),
    )


@router.get("/{case_id}", response_model=CaseDetail, responses=_ERRORS)
def get_case(case_id: CaseIdPath, user: AnyRoleDep, services: ServicesDep) -> CaseDetail:
    case = services.get_case(case_id)
    if case is None:
        raise ApiError("E-API-005")
    return case


@router.get("/{case_id}/review", response_model=ReviewPacket, responses=_ERRORS)
def get_review_packet(case_id: CaseIdPath, user: AnyRoleDep, services: ServicesDep) -> ReviewPacket:
    """Everything the officer approves, with the four binding values. 409 when no packet exists yet."""
    packet = services.get_review_packet(case_id)
    if packet is not None:
        return packet
    case = services.get_case(case_id)
    if case is None:
        raise ApiError("E-API-005")
    # R-RS-04 (agreed Tue 8 Dec): name the reason instead of a bare 409. `missing` is a comma list: RUN, or
    # LOAN_PROPOSAL and/or CAM_VERSION. The worker still moves such a case to AWAITING_APPROVAL; the UI shows the
    # reason and offers no Approve. Same code E-API-008: the error catalogue (contracts) is unchanged.
    details = {"status": case.status.value, "reason": "NO_REVIEW_PACKET"}
    missing = services.review_packet_missing(case_id)
    if missing:
        details["missing"] = ",".join(missing)
    raise ApiError("E-API-008", details)


@router.get("/{case_id}/workflow", response_model=WorkflowView, responses=_ERRORS)
def get_workflow(case_id: CaseIdPath, user: AnyRoleDep, services: ServicesDep) -> WorkflowView:
    """What each agent did in the current run, in order, from the rows it stored. Readable while the run is going."""
    view = services.get_workflow(case_id)
    if view is None:
        raise ApiError("E-API-005")
    return view


@router.get("/{case_id}/activity", response_model=ActivityView, responses=_ERRORS)
def get_activity(case_id: CaseIdPath, user: AdminDep, services: ServicesDep) -> ActivityView:
    """Who wrote what in the current run, and when, for the admin. Readable while the run is going."""
    view = services.get_activity(case_id)
    if view is None:
        raise ApiError("E-API-005")
    return view


@router.get("/{case_id}/report", response_model=CaseReportView, responses=_ERRORS)
def get_report(case_id: CaseIdPath, user: DeciderDep, services: ServicesDep) -> CaseReportView:
    """Papers, policy, proposal, objections, decision and the state of the audit trail, for a printed report."""
    view = services.get_report(case_id)
    if view is None:
        raise ApiError("E-API-005")
    return view


@router.get("/{case_id}/certificate", response_model=CertificateView, responses=_ERRORS)
def get_certificate(
    case_id: CaseIdPath, user: DeciderDep, services: ServicesDep
) -> CertificateView:
    """An integrity check of a decided case: does the stored loan, memo, audit log and approver still fit what was
    decided? Each check is a match or not. It is not a signature. 409 when the case has no decision yet."""
    view = services.get_certificate(case_id)
    if view is not None:
        return view
    if services.get_case(case_id) is None:
        raise ApiError("E-API-005")
    raise ApiError("E-API-008", {"reason": "NO_DECISION"})


@router.post("/{case_id}/questions", response_model=AnswerView, responses=_ERRORS)
def ask_case(
    case_id: CaseIdPath, body: QuestionBody, user: AnyRoleDep, services: ServicesDep
) -> AnswerView:
    """Answer one question from what this case holds. A read: it changes nothing and can't decide anything."""
    answer = services.ask_case(case_id, body.question, body.after or "")
    if answer is None:
        raise ApiError("E-API-005")
    return answer


EvidenceIdPath = Annotated[str, Path(pattern=r"^ev:[0-9A-F]{6}:[TRFPS]:p[0-9]{3}:r[0-9]{3}$")]
"""ASCII digits only (`[0-9]`, not `\\d`): a look-alike digit is a validation error, not a lookup."""


@router.get("/{case_id}/evidence/{ev_id}", response_model=EvidenceView, responses=_ERRORS)
def get_evidence(
    case_id: CaseIdPath, ev_id: EvidenceIdPath, user: AnyRoleDep, services: ServicesDep
) -> EvidenceView:
    """One evidence row of this case (W3-RS-02; ruled by Nikhil, Tue 15 Dec): same authorisation as the case
    read. An unknown case, an unknown id and an id that belongs to another case are the same 404, so no
    response tells one case's evidence from another's."""
    evidence = services.get_evidence(case_id, ev_id)
    if evidence is None:
        raise ApiError("E-API-005")
    return evidence


MAX_EVIDENCE_BATCH = 50
EvidenceIdItem = Annotated[
    str, StringConstraints(pattern=r"^ev:[0-9A-F]{6}:[TRFPS]:p[0-9]{3}:r[0-9]{3}$")
]


@router.get("/{case_id}/evidence", response_model=EvidenceBatch, responses=_ERRORS)
def get_evidence_batch(
    case_id: CaseIdPath,
    user: AnyRoleDep,
    services: ServicesDep,
    ids: Annotated[list[EvidenceIdItem], Query(min_length=1, max_length=MAX_EVIDENCE_BATCH)],
) -> EvidenceBatch:
    """Up to 50 evidence rows of this case in one read, so a source list loads together. The same authorisation
    and the same per-id case scope as the single read: an id that is unknown or another case's is only listed
    in `missing`. An unknown case is the same 404 as the single read. Repeated ids are read once."""
    if services.get_case(case_id) is None:
        raise ApiError("E-API-005")
    items: list[EvidenceView] = []
    missing: list[str] = []
    for ev_id in dict.fromkeys(ids):
        evidence = services.get_evidence(case_id, ev_id)
        if evidence is None:
            missing.append(ev_id)
        else:
            items.append(evidence)
    return EvidenceBatch(case_id=case_id, items=items, missing=missing)


DocumentIdPath = Annotated[str, Path(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,199}$")]


@router.get(
    "/{case_id}/documents/{doc_id}/pages/{page}",
    response_class=Response,
    responses={
        **_ERRORS,
        200: {"description": "The page as a picture", "content": {"image/png": {}}},
    },
)
def get_document_page(
    case_id: CaseIdPath,
    doc_id: DocumentIdPath,
    page: Annotated[int, Path(ge=1, le=999)],
    user: AnyRoleDep,
    services: ServicesDep,
    ev_id: Annotated[
        str | None, Query(pattern=r"^ev:[0-9A-F]{6}:[TRFPS]:p[0-9]{3}:r[0-9]{3}$")
    ] = None,
) -> Response:
    """A picture of one page of one of this case's documents, for the View button. The file itself is never sent.
    With `ev_id`, the bank row it cites is marked when it can be found on the page. Not for an analyst: a picture
    shows the full PAN and account number, and a picture cannot be masked (masking.py)."""
    if user.role == Role.ANALYST:
        raise ApiError("E-AUTH-003", {"reason": PAGES_REFUSED})
    found = services.get_document_page(case_id, doc_id, page, ev_id)
    if found is None:
        raise ApiError("E-API-005")
    picture, marked = found
    headers = {"X-Row-Marked": "1" if marked else "0"}
    return Response(content=picture, media_type="image/png", headers=headers)


@router.delete("/{case_id}", status_code=status.HTTP_204_NO_CONTENT, responses=_ERRORS)
def remove_case(
    case_id: CaseIdPath, user: DeciderDep, services: ServicesDep, request_id: RequestIdDep
) -> Response:
    """Officers and admins: take a case off the list while nothing was decided on it. The rows and the audit trail
    stay. Repeating it is safe: the case is then unknown (404)."""
    services.remove_case(user, case_id, request_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("", response_model=CaseDetail, status_code=status.HTTP_201_CREATED, responses=_ERRORS)
def create_case(
    body: CreateCaseRequest,
    user: DeciderDep,
    services: ServicesDep,
    idem_key: IdempotencyKeyDep,
    idem: IdempotencyStoreDep,
    request_id: RequestIdDep,
) -> CaseDetail:
    """Officers and admins. An analyst can only look (decision 113)."""

    def action() -> CaseDetail:
        return services.create_case(user, body, request_id)  # audited by the services layer

    fingerprint = idem.fingerprint("POST /cases", body.model_dump_json())
    return idem.run(f"{user.user_id}:create_case", idem_key, fingerprint, "E-API-003", action)


@router.post(
    "/{case_id}/runs",
    response_model=RunStarted,
    status_code=status.HTTP_202_ACCEPTED,
    responses=_ERRORS,
)
def start_run(
    case_id: CaseIdPath,
    user: DeciderDep,
    services: ServicesDep,
    idem_key: IdempotencyKeyDep,
    idem: IdempotencyStoreDep,
    request_id: RequestIdDep,
) -> RunStarted:
    """Officers and admins. An analyst can only look (decision 113)."""

    def action() -> RunStarted:
        # The API never runs agents: starting a run enqueues a job for the worker (audited by the services layer).
        return services.start_run(user, case_id, request_id)

    fingerprint = idem.fingerprint("POST /cases/runs", case_id)
    return idem.run(
        f"{user.user_id}:start_run:{case_id}", idem_key, fingerprint, "E-API-003", action
    )
