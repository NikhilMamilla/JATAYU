"""What each agent did in one run, in order, for the "Step by step" screen. A read only.

Everything here is copied from rows the agents already stored: nothing is computed, judged or worded. A step is DONE
when it, or a step after it, left a row in this run; the order is the graph's (`orchestrator.graph.NODES`), with the
two Policy nodes shown as one step. While the run is going the first step with nothing yet is WORKING.
"""

from __future__ import annotations

import sqlite3
from typing import Final, Literal

from saakshya.api.document_files import DocumentFiles
from saakshya.api.schemas import (
    CaseStatus,
    WorkflowCapView,
    WorkflowDocumentView,
    WorkflowFactorView,
    WorkflowMessageView,
    WorkflowMetricView,
    WorkflowMonthView,
    WorkflowRiskView,
    WorkflowStepView,
    WorkflowView,
)
from saakshya.contracts.case import CaseRecord
from saakshya.contracts.documents import Document
from saakshya.contracts.enums import AgentName
from saakshya.contracts.metrics import Metric
from saakshya.contracts.risk import RiskAssessment
from saakshya.store.repos import (
    bank_statements,
    cam_versions,
    document_slots,
    documents,
    findings,
    ingestion_rows,
    messages,
    metrics,
    objections,
    policy_results,
    proposals,
    risk_assessments,
)

STEPS: Final[tuple[AgentName, ...]] = (
    AgentName.INTAKE,
    AgentName.CASH_FLOW,
    AgentName.FRAUD,
    AgentName.CREDIT_RISK,
    AgentName.POLICY,
    AgentName.STRUCTURING,
    AgentName.CHALLENGER,
    AgentName.CAM_WRITER,
)
_RUNNING: Final = frozenset({CaseStatus.QUEUED, CaseStatus.RUNNING})
# The run went through every agent, so a step that left no row still ran (a clean case has no objection, for example).
_FINISHED: Final = frozenset(
    {
        CaseStatus.AWAITING_APPROVAL,
        CaseStatus.APPROVED,
        CaseStatus.REJECTED,
        CaseStatus.SENT_BACK,
    }
)

StepState = Literal["DONE", "WORKING", "WAITING", "NOT_RUN"]


def step_states(status: CaseStatus, wrote: frozenset[AgentName]) -> list[WorkflowStepView]:
    last = max((i for i, agent in enumerate(STEPS) if agent in wrote), default=-1)
    if status in _FINISHED:
        last = len(STEPS) - 1
    elif status == CaseStatus.NEEDS_DOCS:
        last = max(last, 0)  # Intake ran and stopped the case
    steps: list[WorkflowStepView] = []
    for i, agent in enumerate(STEPS):
        state: StepState
        if i <= last:
            state = "DONE"
        elif status not in _RUNNING:
            state = "NOT_RUN"
        elif status == CaseStatus.RUNNING and i == last + 1:
            state = "WORKING"
        else:
            state = "WAITING"
        steps.append(WorkflowStepView(agent=agent.value, state=state))
    return steps


def months_of(rows: tuple[Metric, ...]) -> list[WorkflowMonthView]:
    """Money in and out per calendar month, as Cash-Flow stored it. A month without both figures is left out."""
    money: dict[str, dict[str, int]] = {}
    for m in rows:
        if m.code not in ("TOTAL_INFLOW", "TOTAL_OUTFLOW") or m.period.kind != "MONTH":
            continue
        if m.value is not None and int(m.value) >= 0:
            money.setdefault(m.period.label, {})[m.code] = int(m.value)
    return [
        WorkflowMonthView(
            label=label, inflow_paise=v["TOTAL_INFLOW"], outflow_paise=v["TOTAL_OUTFLOW"]
        )
        for label, v in sorted(money.items())
        if len(v) == 2
    ]


def _metric(m: Metric) -> WorkflowMetricView:
    return WorkflowMetricView(
        agent=m.agent.value,
        code=m.code,
        value_text=None if m.value is None else str(m.value),
        unit=m.unit,
        status=m.status.value,
        ev_ids=list(m.input_ev_ids),
    )


def _risk(r: RiskAssessment | None) -> WorkflowRiskView | None:
    if r is None:
        return None
    return WorkflowRiskView(
        grade=r.grade.value,
        score_points=r.score_points,
        max_points=r.max_points,
        factors=[
            WorkflowFactorView(
                factor_code=f.factor_code,
                observed_text=f.observed_text,
                points=f.points,
                max_points=f.max_points,
                status=f.status.value,
                ev_ids=list(f.ev_ids),
            )
            for f in r.factors
        ],
        caps=[
            WorkflowCapView(cap_code=c.cap_code, capped_at=c.capped_at.value)
            for c in r.caps_applied
        ],
    )


def _document(
    conn: sqlite3.Connection, d: Document, files: DocumentFiles | None
) -> WorkflowDocumentView:
    """A document as it was registered. Whose account a bank statement is comes from what was stated at upload."""
    slot = document_slots.get_slot(conn, d.doc_id)
    return WorkflowDocumentView(
        doc_id=d.doc_id,
        doc_type=d.doc_type.value,
        page_count=d.page_count,
        holder_role=None if slot is None else slot.role,
        holder_label=None if slot is None else slot.holder_key,
        file=None if files is None else files.kind(d),
    )


def workflow_view(
    conn: sqlite3.Connection,
    record: CaseRecord,
    synthetic: bool,
    files: DocumentFiles | None = None,
) -> WorkflowView:
    case_id = record.case_id
    run_no = record.current_run_no
    status = CaseStatus(record.status)
    docs = documents.list_documents(conn, case_id)
    if run_no is None:
        return WorkflowView(
            case_id=case_id,
            status=status,
            run_no=None,
            documents=[_document(conn, d, files) for d in docs],
            steps=step_states(status, frozenset()),
            months=[],
            metrics=[],
            risk=None,
            messages=[],
            synthetic=synthetic,
        )
    rows = metrics.list_metrics(conn, case_id, run_no)
    risk = risk_assessments.get_risk_assessment(conn, case_id, run_no)
    wrote = {m.agent for m in rows}
    wrote |= {f.agent for f in findings.list_findings(conn, case_id, run_no)}
    if risk is not None:
        wrote.add(AgentName.CREDIT_RISK)
    if policy_results.list_policy_results(conn, case_id, run_no):
        wrote.add(AgentName.POLICY)
    if proposals.latest_proposal(conn, case_id, run_no) is not None:
        wrote.add(AgentName.STRUCTURING)
    if objections.list_objections(conn, case_id, run_no):
        wrote.add(AgentName.CHALLENGER)
    if cam_versions.latest_cam_version(conn, case_id, run_no) is not None:
        wrote.add(AgentName.CAM_WRITER)
    read = ingestion_rows.checkpoints(conn, case_id, run_no)
    # A statement's page id starts with the first six characters of its file's hash (`ev:<sha6>:P:...`).
    accounts = {
        s.doc_ev_id.split(":")[1]: s
        for s in bank_statements.list_bank_statements(conn, case_id, run_no)
    }
    case_docs: list[WorkflowDocumentView] = []
    for d in docs:
        account = accounts.get(d.sha256[:6].upper()) or accounts.get(d.sha256[:6])
        view = _document(conn, d, files)
        case_docs.append(
            view.model_copy(
                update={
                    "read_status": read.get(d.doc_id),
                    "holder_role": view.holder_role if account is None else account.holder_role,
                    "holder_label": view.holder_label
                    if account is None
                    else account.account_holder_key,
                }
            )
        )
    return WorkflowView(
        case_id=case_id,
        status=status,
        run_no=run_no,
        documents=case_docs,
        steps=step_states(status, frozenset(wrote)),
        months=months_of(rows),
        metrics=[_metric(m) for m in rows if m.period.kind != "MONTH"],
        risk=_risk(risk),
        messages=[
            WorkflowMessageView(
                frm=m.frm.value,
                to=m.to.value,
                kind=m.kind.value,
                code=m.code,
                text=m.text,
                ev_ids=list(m.ev_ids),
            )
            for m in messages.list_messages(conn, case_id, run_no)
        ],
        synthetic=synthetic,
    )
