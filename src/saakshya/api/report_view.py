"""One case as a report that can be printed and kept: which papers, which policy, what was proposed, who decided, and
whether the stored files and the audit trail still fit. A read only: it writes nothing and works nothing out anew."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Final, Literal

from pydantic import Field

from saakshya.api.document_files import DocumentFiles
from saakshya.api.schemas import (
    ApiModel,
    AuditCheckpointView,
    AuditVerifyResponse,
    CaseDetail,
    ObjectionStatus,
    UntrustedText,
)
from saakshya.contracts.documents import Document
from saakshya.contracts.enums import DocType
from saakshya.orchestrator.policy_wiring import load_active_bundle
from saakshya.store.repos import (
    cam_versions,
    cases,
    decisions,
    documents,
    objections,
    proposals,
    upload_sessions,
    users,
)

NOT_PROVED: Final = (
    "That a paper tells the truth. The report only shows that a stored file is still the file that was uploaded.",
    "That the business can repay the loan. The checks follow the policy of this system, and a person decides.",
    "That the audit trail was never written again from the start. For that, compare it with a checkpoint that was "
    "kept on another computer.",
    "Who sat at the keyboard. A name here is the name of the account that was signed in.",
)
"""Printed on every report, so nobody reads more into it than it can show."""


class ReportPaperView(ApiModel):
    doc_id: str
    doc_type: DocType
    sha256: str
    page_count: int
    size_bytes: int
    file: Literal["SAME", "CHANGED", "NOT_KEPT"] = Field(
        description="the stored file against its fingerprint; NOT_KEPT: a demo case that was loaded without files"
    )


class ReportObjectionView(ApiModel):
    objection_id: str
    code: str
    blocker_class: str
    status: ObjectionStatus
    text: UntrustedText
    answer_text: UntrustedText | None = None
    answered_by_name: str | None = None
    answered_at: datetime | None = None


class ReportRunView(ApiModel):
    run_id: str
    run_no: int
    status: str
    started_at: datetime
    finished_at: datetime | None = None
    policy_hash: str | None = None
    policy_name: str | None = Field(
        default=None, description="null when the run used another policy than the one in use now"
    )
    policy_version: int | None = None
    proposal_hash: str | None = None
    cam_hash: str | None = None


class CaseReportView(ApiModel):
    made_at: datetime
    case: CaseDetail
    run: ReportRunView | None = None
    papers: list[ReportPaperView]
    objections: list[ReportObjectionView]
    decided_on_this: bool | None = Field(
        default=None,
        description="did the officer decide on exactly this run, proposal and memo? null: no decision yet",
    )
    audit: AuditVerifyResponse
    checkpoint: AuditCheckpointView
    not_proved: list[str]


def _file(
    files: DocumentFiles | None, document: Document, uploaded: bool
) -> Literal["SAME", "CHANGED", "NOT_KEPT"]:
    if files is None:
        return "CHANGED" if uploaded else "NOT_KEPT"
    if files.changed(document, uploaded=uploaded):
        return "CHANGED"
    found = files.read(document)
    return "SAME" if found is not None and found[0] == "UPLOADED" else "NOT_KEPT"


def _run(conn: sqlite3.Connection, case_id: str, run_no: int | None) -> ReportRunView | None:
    run = None if run_no is None else cases.get_run(conn, case_id, run_no)
    if run is None:
        return None
    policy = load_active_bundle()
    same = policy.policy_hash == run.policy_hash
    proposal = proposals.latest_proposal(conn, case_id, run.run_no)
    memo = cam_versions.latest_cam_version(conn, case_id, run.run_no)
    return ReportRunView(
        run_id=run.run_id,
        run_no=run.run_no,
        status=run.status,
        started_at=run.started_at,
        finished_at=run.finished_at,
        policy_hash=run.policy_hash,
        policy_name=policy.policy_id if same else None,
        policy_version=policy.version if same else None,
        proposal_hash=proposal.proposal_hash if proposal else None,
        cam_hash=memo.cam_hash if memo else None,
    )


def report_view(
    conn: sqlite3.Connection,
    case: CaseDetail,
    files: DocumentFiles | None,
    audit: AuditVerifyResponse,
    checkpoint: AuditCheckpointView,
    now: datetime,
) -> CaseReportView:
    case_id, run_no = case.case_id, case.current_run_no
    run = _run(conn, case_id, run_no)
    uploaded = upload_sessions.uploaded_documents(conn, case_id)
    decision = decisions.latest_for_case(conn, case_id)

    def name(user_id: str | None) -> str | None:
        user = None if user_id is None else users.get_by_id(conn, user_id)
        return None if user is None else user.username

    return CaseReportView(
        made_at=now,
        case=case,
        run=run,
        papers=[
            ReportPaperView(
                doc_id=d.doc_id,
                doc_type=d.doc_type,
                sha256=d.sha256,
                page_count=d.page_count,
                size_bytes=d.size_bytes,
                file=_file(files, d, d.doc_id in uploaded),
            )
            for d in documents.list_documents(conn, case_id)
        ],
        objections=[
            ReportObjectionView(
                objection_id=o.objection_id,
                code=o.code,
                blocker_class=o.blocker_class.value,
                status=o.status,
                text=o.summary,
                answer_text=o.answer_text,
                answered_by_name=name(o.answered_by),
                answered_at=o.answered_at,
            )
            for o in (objections.list_objections(conn, case_id, run_no) if run_no else ())
        ],
        decided_on_this=None
        if decision is None
        else run is not None
        and (decision.run_no, decision.proposal_hash, decision.cam_hash)
        == (run.run_no, run.proposal_hash, run.cam_hash),
        audit=audit,
        checkpoint=checkpoint,
        not_proved=list(NOT_PROVED),
    )
