"""The real `Services`: an adapter over Nikhil's store (`store.lifecycle` and its read repositories).

Owner: Rishith.
- Every state change goes through a `store.lifecycle` function, which writes its own audit event in the same
  transaction. The approval invariant is `store.decisions.finalize_decision` (via `lifecycle.submit_decision`);
  nothing here re-implements it. Its typed refusals pass through untouched; `routers/decisions.py` maps them.
- The API never runs agents: `start_run` only enqueues a job for the worker (`store.jobs`).
- The checks in this file (case exists, run-startable status, objection belongs to the case) are conveniences
  that give a precise error code before the store is called. They are never the only layer.
- One SQLite connection per thread (`sqlite3` connections must not cross threads; `store/db.py`). The schema is
  migrated once, when the services are created.
- Gaps in what the store exposes today are listed as request #5 in docs/architecture/api/REQUESTS_TO_NIKHIL.md
  (filtered/counted case and audit lists, a status history read). Until they land, the affected view fields are
  null or computed here by paging through the store, and that is said where it happens. Users are created through
  `store.lifecycle.create_user` (5c, landed 0.2.3); the applicant name is read from `CaseRecord.applicant_name`
  (5a, landed contracts 0.2.5); `start_run`'s state guard is `store.lifecycle.RunNotStartableError` (5d, landed).
"""

from __future__ import annotations

import secrets
import sqlite3
import threading
from collections.abc import Iterator, Mapping
from contextlib import suppress
from datetime import datetime
from typing import Final

from pydantic import ValidationError

from saakshya.api.activity_view import ActivityView, activity_view
from saakshya.api.auth import PasswordHasher, StoredAuthState
from saakshya.api.certificate_view import CertificateView, certificate_view
from saakshya.api.changes_view import ChangesView, changes_view
from saakshya.api.consent_view import NOTE as CONSENT_NOTE
from saakshya.api.consent_view import ConsentBody, ConsentListView, ConsentView
from saakshya.api.deps import (
    DECISION_STATUS,
    RUN_STARTABLE,
    AuditEntry,
    AuthenticatedUser,
    Clock,
    UserRecord,
)
from saakshya.api.desk_view import call_first
from saakshya.api.document_files import DocumentFiles
from saakshya.api.engine_view import engine_view
from saakshya.api.errors import ApiError
from saakshya.api.evidence_detail import describe as describe_evidence
from saakshya.api.insight_view import (
    BriefView,
    ChainTrialView,
    HelperLineView,
    HelperView,
    brief_view,
    case_row,
    policy_numbers,
    trial_view,
)
from saakshya.api.links_view import links_view
from saakshya.api.money_circle import money_circle_view
from saakshya.api.report_view import CaseReportView, report_view
from saakshya.api.reuse_view import reuse_view
from saakshya.api.sanctions_view import SanctionsView, sanctions_view
from saakshya.api.schemas import (
    DECISION_ACTIONS,
    AnswerLineView,
    AnswerRowView,
    AnswerView,
    AuditAction,
    AuditCheckpointView,
    AuditEventView,
    AuditVerifyResponse,
    BlockerClass,
    BlockingSummary,
    CamSentenceView,
    CamView,
    CaseDecisionView,
    CaseDetail,
    CaseStatus,
    CaseSummary,
    CreateCaseRequest,
    DecisionRequestBody,
    DecisionView,
    EvidenceView,
    FindingView,
    LoanProposalView,
    MetricView,
    ObjectionStatus,
    ObjectionView,
    PolicyOutcome,
    PolicyResultView,
    ProposalScenario,
    ReviewPacket,
    Role,
    RunStarted,
    Severity,
    StatusChange,
    WorkflowView,
)
from saakshya.api.two_papers import two_papers
from saakshya.api.workflow_view import workflow_view
from saakshya.assistant.answer import Answer
from saakshya.assistant.brief import build_brief
from saakshya.assistant.cards import DOCS, build
from saakshya.assistant.desk import CaseRow, ask_desk
from saakshya.assistant.hetu import Known, tell
from saakshya.assistant.model import writer_from_env
from saakshya.contracts.audit import ActorKind, AuditEvent
from saakshya.contracts.case import CaseRecord
from saakshya.contracts.decision import Decision, DecisionRequest
from saakshya.contracts.enums import DecisionKind
from saakshya.contracts.findings import Finding
from saakshya.contracts.metrics import Metric
from saakshya.contracts.objections import Objection
from saakshya.contracts.policy import PolicyResult
from saakshya.contracts.review import ReviewPacket as StoreReviewPacket
from saakshya.contracts.review import objection_blocks_approval
from saakshya.kernel.policy import required_rule_ids
from saakshya.kernel.policy.errors import PolicyInvalid
from saakshya.orchestrator.policy_wiring import load_active_bundle
from saakshya.store import audit_chain, consents, customer_messages, db, lifecycle
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.chain_trial import try_to_change
from saakshya.store.repos import (
    activity,
    audit_log,
    bank_statements,
    cam_versions,
    cases,
    guide_switch,
    parsed_docs,
    proposals,
    upload_sessions,
    users,
)
from saakshya.store.repos import consents as consents_repo
from saakshya.store.repos import customer_messages as customer_messages_repo
from saakshya.store.repos import decisions as decisions_repo
from saakshya.store.repos import documents as documents_repo
from saakshya.store.repos import evidence as evidence_repo
from saakshya.store.repos.customer_messages import CustomerMessage
from saakshya.store.repos.customer_messages import Status as MessageStatus

_DESK_CASES: Final = 200
"""Cases the helper on every page looks at: the newest ones."""
_PAGE: Final = 500
"""Rows fetched per store call when the adapter has to filter or count itself (request #5)."""


def _printed_names(
    conn: sqlite3.Connection, case_id: str, run: int
) -> tuple[tuple[str, str, str], ...]:
    """(paper, the name of the business as it is printed there, where)"""
    return tuple(
        (DOCS[kind], name, paper.field_ev_ids.get("name") or paper.field_ev_ids.get(field, ""))
        for kind, field, papers in (
            ("KYC", "name", parsed_docs.list_kyc_packs(conn, case_id, run)),
            ("UDYAM", "name", parsed_docs.list_udyam_records(conn, case_id, run)),
            ("LOAN_APPLICATION", "applicant_name", parsed_docs.list_loan_applications(conn, case_id, run)),
        )
        for paper in papers
        if (name := getattr(paper, field))
    )  # fmt: skip


class LifecycleServices:
    """`Services` over the store on one SQLite file. Thread-safe: one connection per thread."""

    def __init__(
        self,
        database_path: str,
        clock: Clock,
        *,
        max_job_attempts: int = 5,
        synthetic_cases: bool = True,
        files: DocumentFiles | None = None,
    ) -> None:
        """Opens (and migrates) the database. `synthetic_cases`: cases created through the API are marked
        synthetic; this PoC handles synthetic data only."""
        self._path = database_path
        self._clock = clock
        self._max_job_attempts = max_job_attempts
        self._synthetic_cases = synthetic_cases
        self._files = files
        self._writer = writer_from_env()
        self._local = threading.local()
        self._local.conn = db.connect_and_migrate(database_path)

    # ------------------------------------------------------------ plumbing
    def _conn(self) -> sqlite3.Connection:
        conn: sqlite3.Connection | None = getattr(self._local, "conn", None)
        if conn is None:
            conn = db.connect(self._path)
            self._local.conn = conn
        return conn

    def auth_state(self) -> StoredAuthState:
        """Sign-in locks and revoked token ids in this database, on this thread's connection (migration 0012)."""
        return StoredAuthState(self._conn)

    def is_ready(self) -> bool:
        try:
            self._conn().execute("SELECT 1").fetchone()
        except sqlite3.Error:
            return False
        return True

    # ------------------------------------------------------------ users and auth audit
    def get_user_by_username(self, username: str) -> UserRecord | None:
        stored = users.get_by_username(self._conn(), username.casefold())
        return None if stored is None else _user_record(stored)

    def get_user_by_id(self, user_id: str) -> UserRecord | None:
        stored = users.get_by_id(self._conn(), user_id)
        return None if stored is None else _user_record(stored)

    def create_user(
        self,
        *,
        username: str,
        role: Role,
        password_hash: bytes,
        created_by: str | None,
        request_id: str,
    ) -> str:
        """Create a user through `store.lifecycle.create_user` (request 5c), which writes USER_CREATED in the same
        transaction and never records the hash. Returns the store's new user id. `created_by` is None only for the
        very first user (bootstrap). Used by DEV ONLY seeding and tests; the admin user screen is not built yet.

        Errors: a taken username -> E-API-009 (request #8, accepted in CCR-005 item 5, contracts 0.2.5);
        `created_by` missing after the first user is a caller bug -> E-SYS-001."""
        try:
            return lifecycle.create_user(
                self._conn(),
                self._clock,
                username=username.casefold(),
                password_hash=password_hash.decode("ascii"),
                role=role,
                created_by=created_by,
                request_id=request_id,
            )
        except lifecycle.DuplicateUsernameError as exc:
            raise ApiError("E-API-009") from exc
        except lifecycle.CreatedByRequiredError as exc:
            raise ApiError("E-SYS-001") from exc

    def record_audit(self, entry: AuditEntry) -> None:
        """Login, logout and verification events: the store's `audit_auth_event`."""
        lifecycle.audit_auth_event(
            self._conn(),
            self._clock,
            action=entry.action,
            actor_kind=ActorKind.USER if entry.actor_user_id else ActorKind.SYSTEM,
            actor_user_id=entry.actor_user_id,
            subject_ref=entry.subject_ref,
            request_id=entry.request_id,
            error_code=entry.error_code,
        )

    # ------------------------------------------------------------ cases (reads)
    def list_cases(
        self, status: CaseStatus | None, offset: int, limit: int
    ) -> tuple[list[CaseSummary], int]:
        """Reads only the rows of the page. Reading them all was the slowest step with many users."""
        conn = self._conn()
        page = lifecycle.list_cases(conn, limit=limit, offset=offset, status=status)
        total = lifecycle.count_cases(conn, status=status)
        return [self._summary(conn, r) for r in page], total

    def get_case(self, case_id: str) -> CaseDetail | None:
        conn = self._conn()
        record = lifecycle.get_status(conn, case_id)
        return None if record is None else self._detail(conn, record)

    def get_review_packet(self, case_id: str) -> ReviewPacket | None:
        conn = self._conn()
        packet = lifecycle.get_review_packet(conn, case_id)
        if packet is None:
            return None
        view = _packet_view(packet, _applicant_keys(conn, case_id, packet.run_no))
        if not view.blocking.blocked:
            return view
        compared = any(m.code == "BANK_TO_GST_RATIO" and m.value_text for m in view.metrics)
        doubled = two_papers(conn, case_id, packet.run_no, gst_compared=compared)
        return view.model_copy(update={"two_papers": doubled})

    def review_packet_missing(self, case_id: str) -> list[str]:
        """The same two reads `store.lifecycle.get_review_packet` makes, so the API can name what is missing
        (R-RS-04) instead of a bare 409."""
        conn = self._conn()
        record = lifecycle.get_status(conn, case_id)
        if record is None:
            return []
        run_no = record.current_run_no
        if run_no is None:
            return ["RUN"]
        missing: list[str] = []
        if proposals.latest_proposal(conn, case_id, run_no) is None:
            missing.append("LOAN_PROPOSAL")
        if cam_versions.latest_cam_version(conn, case_id, run_no) is None:
            missing.append("CAM_VERSION")
        return missing

    def get_evidence(self, case_id: str, ev_id: str) -> EvidenceView | None:
        """The store's existing read, scoped by case in its own query (`evidence.get_evidence`), plus what the
        id points at in words (`evidence_detail.describe`, read only, scoped by the same case and run)."""
        conn = self._conn()
        row = evidence_repo.get_evidence(conn, ev_id, case_id)
        if row is None:
            return None
        detail = describe_evidence(conn, row)
        return EvidenceView(
            ev_id=row.ev_id,
            case_id=row.case_id,
            doc_id=row.doc_id,
            page=row.page,
            row=row.row,
            kind=row.kind,
            extraction_source=row.extraction_source.value,
            confidence_pct=row.confidence_pct,
            text_excerpt=row.text_excerpt,
            created_run_no=row.created_run_no,
            synthetic=self._synthetic_cases,
            doc_type=detail.doc_type,
            field_name=detail.field_name,
            txn_date=detail.txn_date,
            party=detail.party,
            amount_paise=detail.amount_paise,
            direction=detail.direction,
        )

    def list_sanctions(self) -> SanctionsView:
        return sanctions_view(self._conn())

    def get_certificate(self, case_id: str) -> CertificateView | None:
        return certificate_view(self._conn(), case_id)

    def get_activity(self, case_id: str) -> ActivityView | None:
        conn = self._conn()
        record = lifecycle.get_status(conn, case_id)
        return None if record is None else activity_view(conn, record)

    def get_report(self, case_id: str) -> CaseReportView | None:
        case = self.get_case(case_id)
        if case is None:
            return None
        return report_view(
            self._conn(),
            case,
            self._files,
            self.verify_audit_chain(),
            self.audit_checkpoint(),
            self._clock.now(),
        )

    def ask_desk(self, question: str, case_id: str | None, page: str = "") -> HelperView:
        items, _ = self.list_cases(None, 0, _DESK_CASES)
        rows = [self._desk_row(c) for c in items]
        register = self.list_sanctions()
        done = ask_desk(
            question,
            rows,
            engine_view().model_dump(mode="json"),
            self._ask_case,
            here=case_id,
            writer=self._writer,
            now=self._clock.now(),
            page=page,
            approved=(len(register.items), register.total_paise),
            changed=sum(not i.fits for i in register.items),
            first=lambda: call_first(self, self._clock.now()),
        )
        return HelperView(
            how=done.how,  # type: ignore[arg-type]
            lines=[HelperLineView(text=x.text, link=x.link) for x in done.lines],
            case_id=done.case_id,
            dropped=done.dropped,
        )

    def private_names(self) -> list[str]:
        return guide_switch.private_names(self._conn())

    def guide_is_on(self) -> bool:
        return guide_switch.is_on(self._conn())

    def set_guide(self, actor: AuthenticatedUser, on: bool) -> None:
        conn = self._conn()
        with db.transaction(conn):
            guide_switch.put(conn, on, by=actor.user_id, at=self._clock.now().isoformat())

    def _desk_row(self, case: CaseSummary) -> CaseRow:
        """One case for the helper: only what the case page shows to the same roles."""
        conn, packet = self._conn(), self.get_review_packet(case.case_id)
        decided = case.status in (CaseStatus.APPROVED, CaseStatus.REJECTED, CaseStatus.SENT_BACK)
        detail = self.get_case(case.case_id) if decided else None
        papers = (
            {d.doc_type.value for d in documents_repo.list_documents(conn, case.case_id)}
            if packet is None
            else ()
        )
        return case_row(
            case,
            packet,
            detail.last_decision if detail is not None else None,
            papers,
            0 if packet is None else _run_ms(conn, case),  # a run that stopped early says nothing
        )

    def get_brief(self, case_id: str) -> BriefView | None:
        case, work = self.get_case(case_id), self.get_workflow(case_id)
        if case is None or work is None:
            return None
        packet = self.get_review_packet(case_id)
        items, _ = self.list_cases(None, 0, _DESK_CASES)
        others = [
            (c.case_id, c.applicant_label or c.case_id, self.get_review_packet(c.case_id))
            for c in items
            if c.case_id != case_id
        ]
        brief = build_brief(
            case.model_dump(mode="json"),
            work.model_dump(mode="json"),
            packet.model_dump(mode="json") if packet else {},
        )
        conn = self._conn()
        # the cases the officer may open are the ones on the list: a removed case is not on it
        visible = {r.case_id: r.applicant_name or r.case_id for r in self._all_cases(conn)}
        return brief_view(
            brief,
            links_view(conn, case_id, work.run_no, others, packet),
            reuse_view(conn, case_id, visible),
        )

    def try_audit(self, seq: int | None) -> ChainTrialView | None:
        done = try_to_change(self._conn(), seq)
        return None if done is None else trial_view(done)

    def ask_case(self, case_id: str, question: str, after: str = "") -> AnswerView | None:
        known = self._known(case_id)
        if known is None:
            return None
        told = tell(question, known, after=after)
        done = told.answer
        return AnswerView(
            how=done.how,
            lines=[AnswerLineView(text=x.text, ev_ids=list(x.ev_ids)) for x in done.lines],
            rows=[AnswerRowView(**r) for r in done.rows],
            dropped=done.dropped,
            about=told.about,
            next=list(told.next),
        )

    def _ask_case(self, case_id: str, question: str) -> Answer | None:
        known = self._known(case_id)
        return None if known is None else tell(question, known).answer

    def _known(self, case_id: str) -> Known | None:
        """What the chat of one case may read: the stored results of its last run."""
        case, work = self.get_case(case_id), self.get_workflow(case_id)
        if case is None or work is None:
            return None
        packet = self.get_review_packet(case_id)
        review = packet.model_dump(mode="json") if packet is not None else {}
        conn, run = self._conn(), work.run_no or 0
        stored = case.model_dump(mode="json")
        files = documents_repo.list_documents(conn, case_id)
        returns = parsed_docs.list_gst_returns(conn, case_id, run) if run else ()
        statements = bank_statements.list_bank_statements(conn, case_id, run) if run else ()
        cards = build(
            stored,
            work.model_dump(mode="json"),
            review,
            papers={d.sha256[:6].upper(): d.doc_type.value for d in files},
            declared=[
                (g.taxable_outward_paise, e)
                for g in returns
                if (e := g.field_ev_ids.get("taxable_outward_paise"))
            ],
        )
        return Known(
            case=stored,
            cards=cards,
            review=review,
            risk=work.risk.model_dump(mode="json") if work.risk is not None else None,
            papers=tuple(d.doc_type.value for d in files),
            statements=tuple(statements),
            names=_printed_names(conn, case_id, run) if run else (),
            policy=policy_numbers(),
            reasons={r.rule_id: r.reason for r in engine_view().rules},
            writer=self._writer,
        )

    def get_workflow(self, case_id: str) -> WorkflowView | None:
        conn = self._conn()
        record = lifecycle.get_status(conn, case_id)
        return (
            None
            if record is None
            else workflow_view(conn, record, self._synthetic_cases, self._files)
        )

    def get_document_page(
        self, case_id: str, doc_id: str, page: int, ev_id: str | None
    ) -> tuple[bytes, bool] | None:
        """Every lookup is scoped to the case: a document or evidence id of another case is unknown here."""
        conn = self._conn()
        if self._files is None or lifecycle.get_status(conn, case_id) is None:
            return None
        document = next(
            (d for d in documents_repo.list_documents(conn, case_id) if d.doc_id == doc_id), None
        )
        if document is None:
            return None
        row, words = 0, ""
        cited = None if ev_id is None else evidence_repo.get_evidence(conn, ev_id, case_id)
        # Only a bank row can be found on the page.
        if cited and cited.kind == "T" and (cited.doc_id, cited.page) == (doc_id, page):
            row, words = cited.row, cited.text_excerpt or ""
        return self._files.page(document, page, row, words)

    # ------------------------------------------------------------ cases (writes; the store audits)
    def create_case(
        self, actor: AuthenticatedUser, request: CreateCaseRequest, request_id: str
    ) -> CaseDetail:
        conn = self._conn()
        record = lifecycle.create_case(
            conn,
            self._clock,
            applicant_name=request.applicant_label,
            created_by=actor.user_id,
            synthetic=self._synthetic_cases,
            request_id=request_id,
        )
        if request.email is not None:
            self.set_email(actor, record.case_id, request.email)
        return self._detail(conn, record)

    def get_changes(self, case_id: str) -> ChangesView | None:
        conn = self._conn()
        return changes_view(
            conn, case_id, lambda p: _packet_view(p, _applicant_keys(conn, case_id, p.run_no))
        )

    # ------------------------------------------------------------ messages to the customer
    def get_email(self, case_id: str) -> str | None:
        return customer_messages_repo.get_email(self._conn(), case_id)

    def list_messages(self, case_id: str) -> list[CustomerMessage]:
        return customer_messages_repo.list_for_case(self._conn(), case_id)

    # ------------------------------------------------------------ consent records
    def _consent_view(self, conn: sqlite3.Connection, c: consents_repo.Consent) -> ConsentView:
        return ConsentView(
            consent_id=c.consent_id,
            basis=c.basis,
            purpose=c.purpose,
            notice_version=c.notice_version,
            recorded_by_name=self._name_of(conn, c.recorded_by),
            recorded_at=c.recorded_at,
        )

    def list_consents(self, case_id: str) -> ConsentListView | None:
        conn = self._conn()
        if cases.get_case(conn, case_id) is None:
            return None
        rows = consents_repo.list_for_case(conn, case_id)
        return ConsentListView(
            case_id=case_id, records=[self._consent_view(conn, c) for c in rows], note=CONSENT_NOTE
        )

    def record_consent(
        self, actor: AuthenticatedUser, case_id: str, body: ConsentBody
    ) -> ConsentView:
        conn = self._conn()
        try:
            consent = consents.record(
                conn, self._clock, case_id,
                basis=body.basis, purpose=body.purpose, notice_version=body.notice_version, by=actor.user_id,
            )  # fmt: skip
        except LookupError as exc:
            raise ApiError("E-API-005") from exc
        except consents.MayNotRecordError as exc:
            raise ApiError("E-AUTH-003") from exc
        return self._consent_view(conn, consent)

    def set_email(self, actor: AuthenticatedUser, case_id: str, email: str | None) -> None:
        try:
            customer_messages.set_email(self._conn(), self._clock, case_id, email, by=actor.user_id)
        except LookupError as exc:
            raise ApiError("E-API-005") from exc

    def begin_message(
        self, actor: AuthenticatedUser, case_id: str, key: str, *, language: str, to: str, subject: str, text: str
    ) -> tuple[CustomerMessage, bool]:  # fmt: skip
        try:
            return customer_messages.begin(
                self._conn(), self._clock, case_id,
                language=language, to=to, subject=subject, body=text, key=key, by=actor.user_id,
            )  # fmt: skip
        except LookupError as exc:
            raise ApiError("E-API-005") from exc
        except customer_messages.MayNotSendError as exc:
            raise ApiError("E-AUTH-003") from exc
        except customer_messages.NothingToTellError as exc:
            raise ApiError("E-API-008", {"status": str(exc)}) from exc
        except customer_messages.AddressChangedError as exc:
            raise ApiError("E-API-002", {"fields": "body.to"}) from exc
        except customer_messages.KeyReusedError as exc:
            raise ApiError("E-API-003") from exc

    def finish_message(
        self, message: CustomerMessage, status: MessageStatus, problem: str | None, request_id: str
    ) -> None:
        customer_messages.finish(
            self._conn(), self._clock, message, status, problem, request_id=request_id
        )

    def remove_case(self, actor: AuthenticatedUser, case_id: str, request_id: str) -> None:
        conn = self._conn()
        try:
            lifecycle.remove_case(
                conn, self._clock, case_id, removed_by=actor.user_id, request_id=request_id
            )
        except LookupError as exc:
            raise ApiError("E-API-005") from exc
        except lifecycle.CaseNotRemovableError as exc:
            raise ApiError("E-API-008", {"status": str(exc)}) from exc

    def start_run(self, actor: AuthenticatedUser, case_id: str, request_id: str) -> RunStarted:
        """Enqueues a job; the worker runs the agents. The pre-check below is only a precise
        error before the store is touched; `store.lifecycle.start_run`'s own transaction-scoped
        `RunNotStartableError` (request 5d) is what actually closes the race between two
        concurrent calls."""
        conn = self._conn()
        current = lifecycle.get_status(conn, case_id)
        if current is None:
            raise ApiError("E-API-005")
        if current.status not in RUN_STARTABLE:
            raise ApiError("E-API-008", {"status": current.status.value})
        try:
            record = lifecycle.start_run(
                conn,
                self._clock,
                case_id,
                request_id=request_id,
                actor_user_id=actor.user_id,
                max_job_attempts=self._max_job_attempts,
            )
        except lifecycle.RunNotStartableError as exc:  # another call moved the case first
            latest = lifecycle.get_status(conn, case_id)
            status = current.status if latest is None else latest.status
            raise ApiError("E-API-008", {"status": status.value}) from exc
        except ValueError as exc:  # the case vanished between the check and the transaction
            raise ApiError("E-API-005") from exc
        if record.current_run_no is None:  # pragma: no cover - start_run always sets it
            raise RuntimeError("start_run returned a case without a current run")
        return RunStarted(
            case_id=record.case_id,
            run_no=record.current_run_no,
            status=record.status,
            case_version=record.case_version,
        )

    def answer_objection(
        self,
        actor: AuthenticatedUser,
        case_id: str,
        objection_id: str,
        answer_text: str,
        request_id: str,
    ) -> ObjectionView:
        """`lifecycle.answer_objection` takes only the objection id, so the adapter first checks that the
        objection belongs to this case's current run (no answering another case's objection by id)."""
        conn = self._conn()
        case = lifecycle.get_status(conn, case_id)
        if case is None:
            raise ApiError("E-API-005")
        if case.status != CaseStatus.AWAITING_APPROVAL or case.current_run_no is None:
            raise ApiError("E-API-008", {"status": case.status.value})
        reader = StoreCaseReader(conn, case_id=case_id, run_no=case.current_run_no)
        objection = next((o for o in reader.objections() if o.objection_id == objection_id), None)
        if objection is None:
            raise ApiError("E-API-005")
        if (
            objection.blocker_class != BlockerClass.OVERRIDABLE
            or objection.status != ObjectionStatus.OPEN
        ):
            raise ApiError(
                "E-DEC-005",
                {
                    "blocker_class": objection.blocker_class.value,
                    "status": objection.status.value,
                },
            )
        try:
            updated = lifecycle.answer_objection(
                conn,
                self._clock,
                objection_id=objection_id,
                answer_text=answer_text,
                answered_by=actor.user_id,
                request_id=request_id,
            )
        except ValueError as exc:  # the store refuses HARD objections itself
            raise ApiError("E-DEC-005") from exc
        return _objection_view(updated)

    # ------------------------------------------------------------ decisions
    def submit_decision(
        self,
        actor: AuthenticatedUser,
        case_id: str,
        body: DecisionRequestBody,
        idempotency_key: str,
        request_id: str,
    ) -> DecisionView:
        """Builds the contract `DecisionRequest` (no user field: the actor comes from the token) and calls
        `lifecycle.submit_decision`. Store refusals (`store.decisions.*Error`) are NOT caught here."""
        conn = self._conn()
        if lifecycle.get_status(conn, case_id) is None:
            raise ApiError("E-API-005")
        try:
            request = DecisionRequest(
                case_id=case_id,
                kind=body.kind,
                case_version=body.case_version,
                run_no=body.run_no,
                proposal_hash=body.proposal_hash,
                cam_hash=body.cam_hash,
                reason_text=body.reason_text or None,
                idempotency_key=idempotency_key,
            )
        except ValidationError as exc:
            raise ApiError("E-API-002", {"fields": "body.reason_text"}) from exc
        rule_ids: tuple[str, ...] = ()
        if request.kind is DecisionKind.APPROVE:
            self._papers_unchanged(conn, actor, request, request_id)
            # A policy that cannot be read leaves the list empty: the store refuses and audits the approval.
            with suppress(PolicyInvalid, OSError):
                rule_ids = required_rule_ids(load_active_bundle())
        decision = lifecycle.submit_decision(
            conn,
            self._clock,
            request,
            actor.user_id,
            request_id=request_id,
            required_rule_ids=rule_ids,
        )
        return _decision_view(decision)

    def _papers_unchanged(
        self,
        conn: sqlite3.Connection,
        actor: AuthenticatedUser,
        request: DecisionRequest,
        request_id: str,
    ) -> None:
        """Nobody approves a loan on a paper that is not the uploaded one any more. The refusal goes to the audit
        trail. Reject and Send back need no paper."""
        if self._files is None:
            return
        uploaded = upload_sessions.uploaded_documents(conn, request.case_id)
        for document in documents_repo.list_documents(conn, request.case_id):
            if not self._files.changed(document, uploaded=document.doc_id in uploaded):
                continue
            with db.transaction(conn):
                audit_chain.append_event(
                    conn,
                    action=AuditAction.DECISION_REFUSED,
                    actor_kind=ActorKind.USER,
                    actor_user_id=actor.user_id,
                    case_id=request.case_id,
                    run_no=request.run_no,
                    subject_ref=document.doc_id,
                    error_code="E-UPL-006",
                    request_id=request_id,
                    at=self._clock.now(),
                )
            raise ApiError("E-UPL-006", {"doc_type": document.doc_type.value})

    # ------------------------------------------------------------ audit
    def list_audit(
        self,
        case_id: str | None,
        action: AuditAction | None,
        offset: int,
        limit: int,
        *,
        decisions_only: bool = False,
    ) -> tuple[list[AuditEventView], int]:
        """One page, newest first, and how many events match in all."""
        conn = self._conn()
        actions = None if action is None else frozenset({action})
        if decisions_only:
            actions = DECISION_ACTIONS & (actions or DECISION_ACTIONS)
        shown, total = audit_log.page(conn, case_id, actions, offset=offset, limit=limit)
        found = (cases.get_case(conn, i) for i in {e.case_id for e in shown} if i)
        names = {r.case_id: r.applicant_name for r in found if r}
        people = {i: users.get_by_id(conn, i) for i in {e.actor_user_id for e in shown} if i}
        return [self._audit_view(conn, e, names, people) for e in shown], total

    @staticmethod
    def _name_of(conn: sqlite3.Connection, user_id: str | None) -> str | None:
        user = None if user_id is None else users.get_by_id(conn, user_id)
        return None if user is None else user.username

    def _audit_view(
        self,
        conn: sqlite3.Connection,
        e: AuditEvent,
        names: Mapping[str, str | None],
        people: Mapping[str, users.StoredUser | None],
    ) -> AuditEventView:
        decision = None
        if e.action == AuditAction.DECISION_ACCEPTED and e.case_id and e.run_no is not None:
            decision = decisions_repo.get_for_run(conn, e.case_id, e.run_no)
        person = people.get(e.actor_user_id) if e.actor_user_id else None
        return AuditEventView(
            seq=e.seq,
            at=e.at,
            action=e.action,
            actor_user_id=e.actor_user_id,
            actor_name=None if person is None else person.username,
            actor_role=None if person is None else person.role,
            decision=None if decision is None else decision.kind,
            case_id=e.case_id,
            business=names.get(e.case_id) if e.case_id else None,
            subject_ref=e.subject_ref,
            error_code=e.error_code,
            request_id=e.request_id,
            event_hash=e.hash,
        )

    def verify_audit_chain(self) -> AuditVerifyResponse:
        conn = self._conn()
        broken = lifecycle.verify_audit_chain(conn)
        if broken is not None:
            return AuditVerifyResponse(ok=False, events_checked=broken, first_broken_seq=broken)
        return AuditVerifyResponse(ok=True, events_checked=len(audit_log.all_rows_in_order(conn)))

    def audit_checkpoint(self) -> AuditCheckpointView:
        taken = audit_chain.checkpoint(self._conn(), self._clock.now())
        return AuditCheckpointView(
            seq=taken.seq, hash=taken.hash, count=taken.count, taken_at=taken.taken_at
        )

    # ------------------------------------------------------------ view building
    @staticmethod
    def _all_cases(conn: sqlite3.Connection) -> Iterator[CaseRecord]:
        offset = 0
        while True:
            batch = lifecycle.list_cases(conn, limit=_PAGE, offset=offset)
            yield from batch
            if len(batch) < _PAGE:
                return
            offset += _PAGE

    @staticmethod
    def _requested_amount(conn: sqlite3.Connection, record: CaseRecord) -> int | None:
        """From the parsed loan application of the current run, when one exists."""
        if record.current_run_no is None:
            return None
        reader = StoreCaseReader(conn, case_id=record.case_id, run_no=record.current_run_no)
        applications = reader.loan_applications()
        return applications[0].requested_amount_paise if applications else None

    def _summary(self, conn: sqlite3.Connection, record: CaseRecord) -> CaseSummary:
        return CaseSummary(
            case_id=record.case_id,
            applicant_label=record.applicant_name,  # request 5a, CCR-005 item 2
            status=record.status,
            case_version=record.case_version,
            current_run_no=record.current_run_no,
            requested_amount_paise=self._requested_amount(conn, record),
            updated_at=record.updated_at,
            synthetic=record.synthetic,
        )

    def _detail(self, conn: sqlite3.Connection, record: CaseRecord) -> CaseDetail:
        """`created_by` is the value the approval rule reads (E-DEC-008). The store keeps no status history
        (request #5): the history shows creation (always DRAFT) and the current status only."""
        created_by = cases.created_by(conn, record.case_id)
        history = [StatusChange(status=CaseStatus.DRAFT, at=record.created_at)]
        if record.status != CaseStatus.DRAFT:
            history.append(StatusChange(status=record.status, at=record.updated_at))
        decision = decisions_repo.latest_for_case(conn, record.case_id)
        return CaseDetail(
            **self._summary(conn, record).model_dump(),
            created_at=record.created_at,
            created_by=created_by,
            created_by_name=self._name_of(conn, created_by),
            status_history=history,
            last_decision=None
            if decision is None
            else CaseDecisionView(
                kind=decision.kind,
                reason_text=decision.reason_text or "",
                decided_by_name=self._name_of(conn, decision.decided_by),
                decided_by_role=decision.decided_by_role,
                decided_at=decision.decided_at,
                run_no=decision.run_no,
            ),
        )


# ---------------------------------------------------------------- contract record -> API view
def _run_ms(conn: sqlite3.Connection, case: CaseSummary) -> int:
    """How long the last run of the agents took, from its stored start and end."""
    if case.current_run_no is None:
        return 0
    started, finished = activity.run_times(conn, case.case_id, case.current_run_no)
    if started is None or finished is None:
        return 0
    took = datetime.fromisoformat(finished) - datetime.fromisoformat(started)
    return round(took.total_seconds() * 1000)


def _user_record(stored: users.StoredUser) -> UserRecord:
    return UserRecord(
        user_id=stored.user_id,
        username=stored.username,
        role=stored.role,
        password_hash=stored.password_hash.encode("ascii"),
        disabled=not stored.active,
    )


def _objection_view(o: Objection) -> ObjectionView:
    return ObjectionView(
        objection_id=o.objection_id,
        code=o.code,
        severity=o.severity,
        blocker_class=o.blocker_class,
        status=o.status,
        owner_agent=o.owner_agent.value,
        raised_by=o.raised_by.value,
        text=o.summary,
        ev_ids=list(o.ev_ids),
        answer_text=o.answer_text,
        answered_by=o.answered_by,
        answered_at=o.answered_at,
    )


def _policy_view(r: PolicyResult) -> PolicyResultView:
    return PolicyResultView(
        rule_id=r.rule_id,
        rule_kind=r.kind.value,  # RuleKind values are HARD / SOFT
        outcome=PolicyOutcome(r.outcome),
        observed_text=r.value_shown,
        threshold_text=r.threshold_shown,
        ev_ids=list(r.input_ev_ids),
    )


def _metric_view(m: Metric) -> MetricView:
    return MetricView(
        code=m.code,
        value_text=None if m.value is None else str(m.value),
        unit=m.unit,
        status=m.status.value,  # OK / PARTIAL / INCONCLUSIVE
        ev_ids=list(m.input_ev_ids),
    )


def _applicant_keys(conn: sqlite3.Connection, case_id: str, run_no: int) -> frozenset[str]:
    """Account-holder keys the stored bank statements of this run mark as the APPLICANT's. Nothing else proves it."""
    return frozenset(
        s.account_holder_key
        for s in bank_statements.list_bank_statements(conn, case_id, run_no)
        if s.holder_role == "APPLICANT"
    )


def _finding_view(f: Finding, applicant_keys: frozenset[str]) -> FindingView:
    return FindingView(
        finding_id=f.finding_id,
        code=f.code,
        severity=f.severity,
        agent=f.agent.value,
        text=f.summary,
        ev_ids=list(f.ev_ids),
        money_circle=money_circle_view(f, applicant_keys),
    )


def _blocking_view(objections: tuple[Objection, ...]) -> BlockingSummary:
    """Counts for the UI. `blocked` has the store's meaning: any objection `objection_blocks_approval`
    says blocks (OPEN and origin RULE; an LLM-origin objection is advisory, never a blocker)."""
    open_ = [o for o in objections if objection_blocks_approval(o)]
    return BlockingSummary(
        blocked=bool(open_),
        open_objections=len(open_),
        open_hard=sum(1 for o in open_ if o.blocker_class == BlockerClass.HARD),
        open_critical=sum(1 for o in open_ if o.severity == Severity.CRITICAL),
        reasons=sorted({o.code for o in open_}),
    )


def _packet_view(p: StoreReviewPacket, applicant_keys: frozenset[str]) -> ReviewPacket:
    proposal = p.proposal
    cam = p.cam_version
    blocking = _blocking_view(p.objections)
    if (
        blocking.blocked != p.blocking.blocked
    ):  # pragma: no cover - both use contracts `review.objection_blocks_approval`
        raise RuntimeError("blocking summary disagrees with the store's")
    return ReviewPacket(
        case_id=p.case.case_id,
        status=p.case.status,
        case_version=p.case_version,
        run_no=p.run_no,
        proposal_hash=p.proposal_hash,
        cam_hash=p.cam_hash,
        proposal=LoanProposalView(
            proposal_id=proposal.proposal_id,
            proposal_hash=proposal.proposal_hash,
            amount_paise=proposal.amount_paise,
            tenure_months=proposal.tenure_months,
            emi_paise=proposal.emi_paise,
            rate_bp=proposal.rate_bps,
            risk_grade=proposal.risk_grade.value,  # same six values
            binding_constraint=proposal.binding_constraint,
            scenarios=[
                ProposalScenario(
                    label=s.label,
                    amount_paise=s.amount_paise,
                    tenure_months=s.tenure_months,
                    emi_paise=s.emi_paise,
                )
                for s in proposal.scenarios
            ],
        ),
        cam=CamView(
            cam_version_no=cam.version_no,
            cam_hash=cam.cam_hash,
            sentences=[
                CamSentenceView(
                    sentence_id=s.sentence_id,
                    section=s.section,
                    text=s.rendered_text,
                    claim_ids=list(s.claim_ids),
                    ev_ids=list(s.ev_ids),
                    status="OK",  # a CamVersion holds kept sentences only; removals are deleted_count
                )
                for s in cam.sentences
            ],
            limitations=list(cam.limitations),
            deleted_count=cam.deleted_count,
        ),
        objections=[_objection_view(o) for o in p.objections],
        policy_results=[_policy_view(r) for r in p.policy_results],
        metrics=[_metric_view(m) for m in p.metrics],
        findings=[_finding_view(f, applicant_keys) for f in p.findings],
        blocking=blocking,
        synthetic=p.case.synthetic,
    )


def _decision_view(d: Decision) -> DecisionView:
    return DecisionView(
        decision_id=d.decision_id,
        case_id=d.case_id,
        kind=d.kind,
        case_version=d.case_version,
        run_no=d.run_no,
        proposal_hash=d.proposal_hash,
        cam_hash=d.cam_hash,
        reason_text=d.reason_text or "",
        decided_by=d.decided_by,
        decided_by_role=d.decided_by_role,
        decided_at=d.decided_at,
        resulting_status=DECISION_STATUS[d.kind],
    )


def seed_dev_users(services: LifecycleServices, hasher: PasswordHasher) -> dict[str, str]:
    """DEV ONLY (called by `create_app` only when SAAKSHYA_ENV=dev): create the `DEV_USERS` that do
    not exist yet, each with a random password. Returns {username: password} for the users created now; users
    that already exist keep the password shown when they were created (delete the dev database to reset).

    Users go through `store.lifecycle.create_user` (USER_CREATED audit). The dev admin is created first, as the
    bootstrap user (created_by None) when the database has no users; it is then the creator of the others."""
    from saakshya.api.dev_services import DEV_USERS  # DEV ONLY module, imported only on this path

    ordered = sorted(
        DEV_USERS, key=lambda pair: pair[1] != Role.ADMIN
    )  # admin first, order otherwise kept
    created: dict[str, str] = {}
    creator: str | None = None
    for username, role in ordered:
        existing = services.get_user_by_username(username)
        if existing is None:
            password = secrets.token_urlsafe(12)
            user_id = services.create_user(
                username=username,
                role=role,
                password_hash=hasher.hash(password),
                created_by=creator,
                request_id=f"dev-seed-{username}",
            )
            created[username] = password
        else:
            user_id = existing.user_id
        if creator is None and role == Role.ADMIN:
            creator = user_id
    return created
