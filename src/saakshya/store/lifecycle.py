"""The synchronous store lifecycle functions named in CCR-003/CCR-004 decisions item B8
(`docs/contracts/decisions/CCR-003-004-decisions.md`): `create_case`, `register_document`,
`start_run`, `get_status`, `list_cases`, `get_review_packet`, `answer_objection`,
`submit_decision`, `list_audit`, `verify_audit_chain`, `audit_auth_event`.

`start_run` now enqueues a job (`store/jobs.py`, W1-07 part 2); `submit_decision` now calls
`store.decisions.finalize_decision`, the approval invariant — both were explicitly out of scope
in the prior session and are complete as of this one.

Owner: Nikhil. Allowed imports: contracts, stdlib only.
"""

from __future__ import annotations

import sqlite3
import uuid
from collections.abc import Collection
from typing import Final

from saakshya.contracts.audit import ActorKind, AuditAction, AuditEvent
from saakshya.contracts.case import CaseRecord
from saakshya.contracts.decision import Decision, DecisionRequest
from saakshya.contracts.documents import Document
from saakshya.contracts.enums import (
    AgentName,
    BlockerClass,
    CaseStatus,
    ObjectionStatus,
    Role,
    Severity,
)
from saakshya.contracts.ids import CaseId, ObjectionId
from saakshya.contracts.objections import Objection
from saakshya.contracts.ports import Clock
from saakshya.contracts.review import BlockingSummary, ReviewPacket, objection_blocks_approval
from saakshya.store import audit_chain, db, jobs
from saakshya.store import decisions as decisions_core
from saakshya.store.repos import (
    audit_log,
    cam_versions,
    cases,
    documents,
    findings,
    metrics,
    objections,
    policy_results,
    proposals,
    users,
)
from saakshya.store.repos import decisions as decisions_repo
from saakshya.store.repos.risk_assessments import get_risk_assessment


def _new_case_id() -> CaseId:
    return f"CASE-{uuid.uuid4().hex[:10].upper()}"


def create_case(
    conn: sqlite3.Connection,
    clock: Clock,
    *,
    applicant_name: str,
    created_by: str,
    synthetic: bool = False,
    request_id: str,
) -> CaseRecord:
    """Create a new case in `DRAFT` status, record `CASE_CREATED` in the audit log, and return
    its `CaseRecord`. The `case_id` is generated here (ids.py: "Producer: case-creation path
    (store)")."""
    case_id = _new_case_id()
    at = clock.now()
    with db.transaction(conn):
        record = cases.insert_case(
            conn,
            case_id=case_id,
            applicant_name=applicant_name,
            created_by=created_by,
            synthetic=synthetic,
            at=at,
        )
        audit_chain.append_event(
            conn,
            action=AuditAction.CASE_CREATED,
            actor_kind=ActorKind.USER,
            actor_user_id=created_by,
            case_id=case_id,
            request_id=request_id,
            at=at,
        )
    return record


class PapersClosedError(ValueError):
    """Raised by `register_document`: the case is being analysed or was decided, so its papers stay as they are."""

    def __init__(self, status: CaseStatus) -> None:
        super().__init__(f"a case that is {status.value} takes no paper")
        self.status = status


class ShortIdTakenError(ValueError):
    """Raised by `register_document`: a different file of the same case starts its SHA-256 with the same 6 hex
    characters. Evidence ids carry only those 6 characters (`contracts/ids.py`), so the two files could not be told
    apart. `doc_id` is the paper already registered."""

    def __init__(self, doc_id: str) -> None:
        super().__init__("another paper of this case has the same short id")
        self.doc_id = doc_id


def _short_id_owner(conn: sqlite3.Connection, document: Document) -> str | None:
    """The paper of the case, other than this same file, whose SHA-256 starts with the same 6 hex characters. The
    contract keeps every `sha256` lowercase hex, so the characters compare as they are."""
    for known in documents.list_documents(conn, document.case_id):
        if known.sha256 != document.sha256 and known.sha256[:6] == document.sha256[:6]:
            return known.doc_id
    return None


def register_document(
    conn: sqlite3.Connection,
    clock: Clock,
    document: Document,
    *,
    actor_user_id: str,
    request_id: str,
) -> Document:
    """Persist a `Document` already assigned by ingestion/upload (ids.py: "Producer:
    ingestion/upload") and record `DOCUMENT_REGISTERED`. Idempotent on `(case_id, sha256)`: a
    repeat registration of the same file content audits nothing new and returns the existing
    document unchanged. Raises `PapersClosedError` (no write) for a new paper on a case that is not in
    `RUN_STARTABLE`: a run that started while the file was being checked must not get one more paper. Raises
    `ShortIdTakenError` (no write) for a different file whose first 6 hex characters are another paper's of the
    case: checked inside this transaction, so two uploads finishing at the same moment cannot both pass."""
    at = clock.now()
    with db.transaction(conn):
        taken = _short_id_owner(conn, document)
        if taken is not None:
            raise ShortIdTakenError(taken)
        inserted = documents.insert_document(conn, document, at=at)
        if inserted:
            case = cases.get_case(conn, document.case_id)
            if case is not None and case.status not in RUN_STARTABLE:
                raise PapersClosedError(case.status)
            audit_chain.append_event(
                conn,
                action=AuditAction.DOCUMENT_REGISTERED,
                actor_kind=ActorKind.USER,
                actor_user_id=actor_user_id,
                case_id=document.case_id,
                subject_ref=document.doc_id,
                request_id=request_id,
                at=at,
            )
    return document


RUN_STARTABLE: frozenset[CaseStatus] = frozenset(
    {
        CaseStatus.DRAFT,
        CaseStatus.UPLOADED,
        CaseStatus.SENT_BACK,
        CaseStatus.AGENT_FAILED,
        CaseStatus.NEEDS_DOCS,
        CaseStatus.INTERRUPTED,
    }
)
"""A run may only start from these statuses (REQUESTS_TO_NIKHIL.md request #5d) — the
authoritative set, enforced inside `start_run`'s own transaction. `api.deps.RUN_STARTABLE`
mirrors this list as a non-authoritative pre-check; it is not imported from here because `api`
sits above `store` in the layering (`.importlinter`) and `api.deps` must stay usable without a
store (the in-memory `dev_services` demo)."""


class RunNotStartableError(ValueError):
    """Raised when `start_run` is called for a case not in `RUN_STARTABLE` — e.g. a second
    `start_run` for a case already `QUEUED`/`RUNNING` (request 5d: the API's own pre-check races
    two concurrent calls; this is the authoritative, transaction-scoped guard)."""


def start_run(
    conn: sqlite3.Connection,
    clock: Clock,
    case_id: CaseId,
    *,
    request_id: str,
    actor_user_id: str | None = None,
    max_job_attempts: int = 5,
) -> CaseRecord:
    """Create the next run row, enqueue its job (`config/app.yaml`'s `worker.max_job_attempts`,
    default 5, matching the shipped value), and move the case to `QUEUED`. Raises
    `RunNotStartableError` (no write) for a case not in `RUN_STARTABLE` — checked inside this
    transaction, so two concurrent `start_run` calls for the same case cannot both pass."""
    at = clock.now()
    with db.transaction(conn):
        existing = cases.get_case(conn, case_id)
        if existing is None:
            raise ValueError(f"no such case: {case_id!r}")
        if existing.status not in RUN_STARTABLE:
            raise RunNotStartableError(
                f"case {case_id!r} is {existing.status.value}, not startable"
            )
        next_run_no = (cases.latest_run_no(conn, case_id) or 0) + 1
        run_id = f"RUN-{case_id}-{next_run_no:04d}"
        cases.insert_run(
            conn,
            run_id=run_id,
            case_id=case_id,
            run_no=next_run_no,
            status="QUEUED",
            policy_hash=None,  # not known until the Policy node runs (W1-09)
            at=at,
        )
        jobs.enqueue(
            conn, case_id=case_id, run_no=next_run_no, max_attempts=max_job_attempts, at=at
        )
        record = cases.update_case_status(
            conn, case_id=case_id, status=CaseStatus.QUEUED, current_run_no=next_run_no, at=at
        )
        audit_chain.append_event(
            conn,
            action=AuditAction.RUN_STARTED,
            actor_kind=ActorKind.USER if actor_user_id else ActorKind.SYSTEM,
            actor_user_id=actor_user_id,
            case_id=case_id,
            run_no=next_run_no,
            request_id=request_id,
            at=at,
        )
    return record


class PolicyHashMismatchError(ValueError):
    """Raised when `begin_run` is called with a `policy_hash` that differs from the one
    already pinned for this run (failure_modes.md row 5) — fail closed rather than silently
    re-pin and evaluate against a different policy bundle than the run started with."""


class StaleRunError(ValueError):
    """Raised by `begin_run`/`reach_human_gate`/`fail_run` when `(case_id, run_no)` is no
    longer the case's live run — a late or duplicate worker replaying a stale job after the
    case has already moved on (a human decision was made, a newer run started, or the run
    itself already finished). The guard runs before any write, inside the same transaction, so
    nothing is written and no audit event is appended when this is raised. Carries `case_id`,
    `run_no` and the status actually found, for the caller's own logging
    (`orchestrator.worker`'s SUPERSEDED path)."""

    def __init__(self, message: str, *, case_id: CaseId, run_no: int, status: CaseStatus) -> None:
        super().__init__(message)
        self.case_id = case_id
        self.run_no = run_no
        self.status = status


_LIVE_RUN_STATUSES: dict[str, tuple[CaseStatus, ...]] = {
    # begin_run also accepts an idempotent replay once the run is already RUNNING; the other
    # two only ever run once a run is genuinely in progress.
    "begin_run": (CaseStatus.QUEUED, CaseStatus.RUNNING),
    "reach_human_gate": (CaseStatus.RUNNING,),
    "fail_run": (CaseStatus.RUNNING,),
    "stop_for_documents": (CaseStatus.RUNNING,),
}


def _guard_live_run(fn_name: str, case: CaseRecord, run_no: int) -> None:
    """Raise `StaleRunError` unless `case.status` is one of `fn_name`'s allowed statuses AND
    `case.current_run_no` is exactly `run_no` — the one check every run-transition function
    below runs first, before any write."""
    if case.status not in _LIVE_RUN_STATUSES[fn_name] or case.current_run_no != run_no:
        raise StaleRunError(
            f"{fn_name} refused for case {case.case_id!r} run {run_no}: case is "
            f"{case.status.value} at run {case.current_run_no!r}",
            case_id=case.case_id,
            run_no=run_no,
            status=case.status,
        )


def require_running_run(conn: sqlite3.Connection, case_id: CaseId, run_no: int, what: str) -> None:
    """The guard every store *replace* path runs before overwriting a row: the case must be
    `RUNNING` at exactly `run_no` and the run row itself `RUNNING` — the same two checks as
    `reach_human_gate`. Raises `StaleRunError` otherwise; the caller then writes nothing. Must
    run inside the caller's transaction, so the check and the write are one atomic step."""
    case = cases.get_case(conn, case_id)
    if case is None:
        raise ValueError(f"no such case: {case_id!r}")
    _guard_live_run("reach_human_gate", case, run_no)
    run = cases.get_run(conn, case_id, run_no)
    if run is None or run.status != "RUNNING":
        raise StaleRunError(
            f"{what} refused for case {case_id!r} run {run_no}: run status is "
            f"{run.status if run is not None else 'MISSING'!r}",
            case_id=case_id,
            run_no=run_no,
            status=case.status,
        )


def begin_run(
    conn: sqlite3.Connection,
    clock: Clock,
    case_id: CaseId,
    run_no: int,
    *,
    policy_hash: str,
    request_id: str,
) -> CaseRecord:
    """The orchestrator's first act on a claimed job (W1-09): pin this run's `policy_hash`
    (D14) the first time it is called for this run, mark the run `RUNNING`, and move the case
    to `CaseStatus.RUNNING`, appending `CASE_STATUS_CHANGED` only when the status actually changes (a
    requeued job finds the case already RUNNING and adds no event). Idempotent on the same `policy_hash`; raises
    `PolicyHashMismatchError` on a different one — a run is pinned to exactly one policy
    bundle hash for its whole lifetime, never silently re-pinned. Raises `StaleRunError` (no
    write) for a case that is not `QUEUED`/`RUNNING`, or for a `run_no` that is not the case's
    current run."""
    at = clock.now()
    with db.transaction(conn):
        case = cases.get_case(conn, case_id)
        if case is None:
            raise ValueError(f"no such case: {case_id!r}")
        _guard_live_run("begin_run", case, run_no)
        existing = cases.get_run(conn, case_id, run_no)
        if existing is not None and existing.policy_hash is not None:
            if existing.policy_hash != policy_hash:
                raise PolicyHashMismatchError(
                    f"run {run_no} of case {case_id!r} is pinned to policy_hash "
                    f"{existing.policy_hash!r}, not {policy_hash!r}"
                )
        else:
            cases.update_run_status(
                conn,
                case_id=case_id,
                run_no=run_no,
                status="RUNNING",
                at=at,
                policy_hash=policy_hash,
            )
        was_running = case.status is CaseStatus.RUNNING
        record = cases.update_case_status(
            conn, case_id=case_id, status=CaseStatus.RUNNING, current_run_no=run_no, at=at
        )
        if (
            not was_running
        ):  # hardening 42: a requeued job finds the case RUNNING; no change to audit
            audit_chain.append_event(
                conn,
                action=AuditAction.CASE_STATUS_CHANGED,
                actor_kind=ActorKind.SYSTEM,
                case_id=case_id,
                run_no=run_no,
                request_id=request_id,
                at=at,
            )
    return record


def reach_human_gate(
    conn: sqlite3.Connection, clock: Clock, case_id: CaseId, run_no: int, *, request_id: str
) -> CaseRecord:
    """The graph's terminal, successful outcome (W1-09 brief): move the case to
    `AWAITING_APPROVAL` and mark the run `SUCCEEDED`. The orchestrator never creates a ledger
    draft or calls `finalize_decision` itself — this is as far as a run goes without a human.
    Raises `StaleRunError` (no write) unless the case is `RUNNING` at exactly this `run_no` AND
    the run row itself is still `RUNNING` — a late or duplicate worker's call for a run that
    has already finished, or that the case has moved past, is refused rather than resurrecting
    an already-decided case (DECISIONS_LOG, 2026-12-03)."""
    at = clock.now()
    with db.transaction(conn):
        case = cases.get_case(conn, case_id)
        if case is None:
            raise ValueError(f"no such case: {case_id!r}")
        _guard_live_run("reach_human_gate", case, run_no)
        run = cases.get_run(conn, case_id, run_no)
        if run is None or run.status != "RUNNING":
            raise StaleRunError(
                f"reach_human_gate refused for case {case_id!r} run {run_no}: run status is "
                f"{run.status if run is not None else 'MISSING'!r}",
                case_id=case_id,
                run_no=run_no,
                status=case.status,
            )
        cases.update_run_status(
            conn, case_id=case_id, run_no=run_no, status="SUCCEEDED", at=at, finished=True
        )
        record = cases.update_case_status(
            conn, case_id=case_id, status=CaseStatus.AWAITING_APPROVAL, current_run_no=run_no, at=at
        )
        audit_chain.append_event(
            conn,
            action=AuditAction.RUN_COMPLETED,
            actor_kind=ActorKind.SYSTEM,
            case_id=case_id,
            run_no=run_no,
            request_id=request_id,
            at=at,
        )
    return record


def stop_for_documents(
    conn: sqlite3.Connection, clock: Clock, case_id: CaseId, run_no: int, *, request_id: str
) -> CaseRecord:
    """The graph's other clean ending (R-HK-07): Intake says a required document is missing, so
    the run stops before any analysis, the run is `SUCCEEDED` (it did what it could; it did not
    fail) and the case goes to `NEEDS_DOCS`, from where a new run may start once the document is
    uploaded (`RUN_STARTABLE`). Never `AWAITING_APPROVAL`: a case with a missing required
    document has nothing to approve. Same guard as `reach_human_gate`: `StaleRunError`, no write,
    unless the case is `RUNNING` at exactly this `run_no` and the run row is still `RUNNING`.
    The audit event is `RUN_COMPLETED` with `subject_ref` `NEEDS_DOCS` (no new action: the
    audit action list is a contract)."""
    at = clock.now()
    with db.transaction(conn):
        case = cases.get_case(conn, case_id)
        if case is None:
            raise ValueError(f"no such case: {case_id!r}")
        _guard_live_run("stop_for_documents", case, run_no)
        run = cases.get_run(conn, case_id, run_no)
        if run is None or run.status != "RUNNING":
            raise StaleRunError(
                f"stop_for_documents refused for case {case_id!r} run {run_no}: run status is "
                f"{run.status if run is not None else 'MISSING'!r}",
                case_id=case_id,
                run_no=run_no,
                status=case.status,
            )
        cases.update_run_status(
            conn, case_id=case_id, run_no=run_no, status="SUCCEEDED", at=at, finished=True
        )
        record = cases.update_case_status(
            conn, case_id=case_id, status=CaseStatus.NEEDS_DOCS, current_run_no=run_no, at=at
        )
        audit_chain.append_event(
            conn,
            action=AuditAction.RUN_COMPLETED,
            actor_kind=ActorKind.SYSTEM,
            case_id=case_id,
            run_no=run_no,
            subject_ref="NEEDS_DOCS",
            request_id=request_id,
            at=at,
        )
    return record


def fail_run(
    conn: sqlite3.Connection,
    clock: Clock,
    case_id: CaseId,
    run_no: int,
    *,
    failed_agent: AgentName,
    request_id: str,
) -> CaseRecord:
    """A node reported `AgentStatus.FAILED` (architecture.md line 167's `guarded()`): write the
    HARD `AGENT_FAILED` objection (D8 — a failed agent is never answerable away), mark the run
    `FAILED`, and move the case to `CaseStatus.AGENT_FAILED`. `objection_id` is derived only
    from `(case_id, run_no, failed_agent)`, so a retried call while the run is still genuinely
    `RUNNING` is idempotent (`AgentWriter`/`insert_objection`'s own idempotency on the record's
    id); a call after the run has already finished (including an earlier `fail_run` for the
    same run) raises `StaleRunError` (no write) instead, under the same guard as
    `reach_human_gate`."""
    at = clock.now()
    with db.transaction(conn):
        case = cases.get_case(conn, case_id)
        if case is None:
            raise ValueError(f"no such case: {case_id!r}")
        _guard_live_run("fail_run", case, run_no)
        run = cases.get_run(conn, case_id, run_no)
        if run is None or run.status != "RUNNING":
            raise StaleRunError(
                f"fail_run refused for case {case_id!r} run {run_no}: run status is "
                f"{run.status if run is not None else 'MISSING'!r}",
                case_id=case_id,
                run_no=run_no,
                status=case.status,
            )
        objections.insert_objection(
            conn,
            case_id,
            run_no,
            Objection(
                objection_id=f"OBJ-AGENT-FAILED-{case_id}-{run_no}-{failed_agent.value}",
                code="AGENT_FAILED",
                severity=Severity.CRITICAL,
                blocker_class=BlockerClass.HARD,
                owner_agent=failed_agent,
                raised_by=AgentName.ORCHESTRATOR,
                summary=f"{failed_agent.value} agent failed during run {run_no}",
                status=ObjectionStatus.OPEN,
            ),
            at=at,
        )
        cases.update_run_status(
            conn, case_id=case_id, run_no=run_no, status="FAILED", at=at, finished=True
        )
        record = cases.update_case_status(
            conn, case_id=case_id, status=CaseStatus.AGENT_FAILED, current_run_no=run_no, at=at
        )
        audit_chain.append_event(
            conn,
            action=AuditAction.RUN_FAILED,
            actor_kind=ActorKind.SYSTEM,
            case_id=case_id,
            run_no=run_no,
            subject_ref=failed_agent.value,
            request_id=request_id,
            at=at,
        )
    return record


REMOVED_REF: Final = "REMOVED"
"""`subject_ref` of the audit event a removal writes (the contract's action list has no action of its own for it)."""


class CaseNotRemovableError(ValueError):
    """The case has a decision, or is being analysed right now."""


def remove_case(
    conn: sqlite3.Connection,
    clock: Clock,
    case_id: CaseId,
    *,
    removed_by: str,
    request_id: str,
) -> None:
    """Take a case off the list. Nothing is deleted: rows, files and audit events stay, and the removal is itself an
    audit event (`CASE_STATUS_CHANGED`, subject `REMOVED`) in the same transaction.

    Refused (`CaseNotRemovableError`) once anything was decided on it, because a decision is a record, and while it is
    queued or running. `LookupError` for an unknown or already removed case."""
    at = clock.now()
    with db.transaction(conn):
        case = cases.get_case(conn, case_id)
        if case is None:
            raise LookupError(case_id)
        if case.status in (CaseStatus.QUEUED, CaseStatus.RUNNING) or decisions_repo.has_any(
            conn, case_id
        ):
            raise CaseNotRemovableError(case.status.value)
        cases.mark_removed(conn, case_id, removed_by=removed_by, at=at)
        audit_chain.append_event(
            conn,
            action=AuditAction.CASE_STATUS_CHANGED,
            actor_kind=ActorKind.USER,
            actor_user_id=removed_by,
            case_id=case_id,
            subject_ref=REMOVED_REF,
            request_id=request_id,
            at=at,
        )


def get_status(conn: sqlite3.Connection, case_id: CaseId) -> CaseRecord | None:
    return cases.get_case(conn, case_id)


def list_cases(
    conn: sqlite3.Connection,
    *,
    limit: int = 100,
    offset: int = 0,
    status: CaseStatus | None = None,
) -> tuple[CaseRecord, ...]:
    return cases.list_cases(conn, limit=limit, offset=offset, status=status)


def count_cases(conn: sqlite3.Connection, *, status: CaseStatus | None = None) -> int:
    return cases.count_cases(conn, status=status)


def get_review_packet(
    conn: sqlite3.Connection, case_id: CaseId, run_no: int | None = None
) -> ReviewPacket | None:
    """Build the officer's `ReviewPacket` for a case's current run, or for the earlier run `run_no`.

    Returns `None` when there is no current run, or when no `LoanProposal`/`CamVersion` exists
    yet for it — both are mandatory fields on `ReviewPacket`, and nothing in this repository
    writes them (Structuring/CAM Writer are W1-09, out of scope here). This is therefore
    untestable end-to-end until the orchestrator exists; the query itself is complete.
    """
    case = cases.get_case(conn, case_id)
    if case is None or case.current_run_no is None:
        return None
    run_no = run_no or case.current_run_no
    proposal = proposals.latest_proposal(conn, case_id, run_no)
    cam_version = cam_versions.latest_cam_version(conn, case_id, run_no)
    if proposal is None or cam_version is None:
        return None
    case_objections = objections.list_objections(conn, case_id, run_no)
    blocking_ids = tuple(o.objection_id for o in case_objections if objection_blocks_approval(o))
    return ReviewPacket(
        case=case,
        proposal=proposal,
        cam_version=cam_version,
        objections=case_objections,
        policy_results=policy_results.list_policy_results(conn, case_id, run_no),
        metrics=metrics.list_metrics(conn, case_id, run_no),
        findings=findings.list_findings(conn, case_id, run_no),
        risk_assessment=get_risk_assessment(conn, case_id, run_no),
        blocking=BlockingSummary(blocked=bool(blocking_ids), blocking_objection_ids=blocking_ids),
        case_version=case.case_version,
        run_no=run_no,
        proposal_hash=proposal.proposal_hash,
        cam_hash=cam_version.cam_hash,
    )


def answer_objection(
    conn: sqlite3.Connection,
    clock: Clock,
    *,
    objection_id: ObjectionId,
    answer_text: str,
    answered_by: str,
    request_id: str,
) -> Objection:
    """Clear an OVERRIDABLE objection with a human answer. Raises `ValueError` (via
    `Objection`'s own validator) if the objection is `blocker_class=HARD` — a HARD objection can
    never reach `CLEARED` by an answer, only be superseded by a re-run. Also refused with `ValueError`: an
    objection that has an answer already (of two answers at the same moment the first one stays), and one of a
    case that was decided in the meantime."""
    at = clock.now()
    with db.transaction(conn):
        existing = objections.get_objection(conn, objection_id)
        if existing is None:
            raise ValueError(f"no such objection: {objection_id!r}")
        if existing.status is not ObjectionStatus.OPEN:
            raise ValueError(f"objection {objection_id!r} is {existing.status.value}")
        if objections.is_decided(conn, objection_id):
            raise ValueError(f"objection {objection_id!r} belongs to a decided case")
        merged = existing.model_dump(mode="python")
        merged.update(
            status=ObjectionStatus.CLEARED,
            answer_text=answer_text,
            answered_by=answered_by,
            answered_at=at,
        )
        updated = Objection.model_validate(merged)
        objections.replace_objection(conn, updated, at=at)
        audit_chain.append_event(
            conn,
            action=AuditAction.OBJECTION_ANSWERED,
            actor_kind=ActorKind.USER,
            actor_user_id=answered_by,
            subject_ref=objection_id,
            request_id=request_id,
            at=at,
        )
    return updated


def submit_decision(
    conn: sqlite3.Connection,
    clock: Clock,
    request: DecisionRequest,
    actor_user_id: str,
    *,
    request_id: str,
    required_rule_ids: Collection[str] = (),
) -> Decision:
    """Calls `store.decisions.finalize_decision`, the approval invariant. See that module for
    the full rule set and its error-code mapping."""
    return decisions_core.finalize_decision(
        conn,
        clock,
        request,
        actor_user_id=actor_user_id,
        request_id=request_id,
        required_rule_ids=required_rule_ids,
    )


def list_audit(
    conn: sqlite3.Connection, case_id: CaseId | None = None, *, limit: int = 100
) -> tuple[AuditEvent, ...]:
    if case_id is not None:
        return audit_log.list_for_case(conn, case_id, limit=limit)
    return audit_log.list_recent(conn, limit=limit)


def verify_audit_chain(conn: sqlite3.Connection) -> int | None:
    """Delegates to `store.audit_chain.verify_chain`. Read-only: does not itself append an
    `AUDIT_CHAIN_VERIFIED` event (a caller that wants one on record calls `audit_auth_event`-
    style logging itself, deliberately kept separate from this pure check)."""
    return audit_chain.verify_chain(conn)


def audit_auth_event(
    conn: sqlite3.Connection,
    clock: Clock,
    *,
    action: AuditAction,
    actor_kind: ActorKind,
    actor_user_id: str | None,
    subject_ref: str | None,
    request_id: str,
    client_ip: str | None = None,
    error_code: str | None = None,
) -> AuditEvent:
    """The one place that writes an authentication-related audit event (CCR-004 item 6: "the
    API never writes the table"). A failed login by an unknown user is written with
    `actor_kind=SYSTEM`, `actor_user_id=None`; the caller is responsible for computing
    `subject_ref` as the first 16 hex of `sha256(username)` in that case (decisions E7) — this
    function does not hash anything itself."""
    at = clock.now()
    with db.transaction(conn):
        return audit_chain.append_event(
            conn,
            action=action,
            actor_kind=actor_kind,
            actor_user_id=actor_user_id,
            subject_ref=subject_ref,
            error_code=error_code,
            request_id=request_id,
            client_ip=client_ip,
            at=at,
        )


class DuplicateUsernameError(ValueError):
    """Raised by `create_user` when `username` is already taken (`users.username` is `UNIQUE`
    at the DB layer); refuses rather than silently overwriting or returning the existing row."""


class CreatedByRequiredError(ValueError):
    """Raised by `create_user` when `created_by` is `None` but at least one user already
    exists — `None` is valid only for the very first user (bootstrap), never a silent default
    for an ordinary create."""


def _new_user_id() -> str:
    return f"USER-{uuid.uuid4().hex[:10].upper()}"


def create_user(
    conn: sqlite3.Connection,
    clock: Clock,
    *,
    username: str,
    password_hash: str,
    role: Role,
    created_by: str | None,
    request_id: str,
) -> str:
    """Create a new user, record `USER_CREATED` in the audit log in the same transaction, and
    return the new `user_id` (request 5c). Same transactional pattern as `create_case`/
    `register_document`: `BEGIN IMMEDIATE`, hash-chained audit write, all-or-nothing.

    The password/hash never reaches the audit log: `AuditEvent` carries no field that could
    hold one, so this is enforced by the contract type, not by care taken here."""
    at = clock.now()
    with db.transaction(conn):
        if created_by is None and users.count_users(conn) > 0:
            raise CreatedByRequiredError("created_by may be None only for the very first user")
        user_id = _new_user_id()
        try:
            users.insert_user(
                conn,
                user_id=user_id,
                username=username,
                password_hash=password_hash,
                role=role,
                at=at,
            )
        except sqlite3.IntegrityError as exc:
            raise DuplicateUsernameError(f"username {username!r} is already taken") from exc
        audit_chain.append_event(
            conn,
            action=AuditAction.USER_CREATED,
            actor_kind=ActorKind.USER if created_by is not None else ActorKind.SYSTEM,
            actor_user_id=created_by,
            subject_ref=user_id,
            request_id=request_id,
            at=at,
        )
    return user_id
