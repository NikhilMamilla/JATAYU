"""API settings, the `Services` protocol the routers call, and FastAPI dependencies.

Owner: Rishith.
The routers never talk to the store or the orchestrator directly; they call a `Services` object.
Week 1: tests inject fakes and dev mode uses the in-memory DEV ONLY services (`dev_services.py`).
Week 2: an adapter over Nikhil's lifecycle functions and read repositories implements the same protocol.
The authoritative approval invariant (role, binding values, objections) lives in the store; any check here or in
the dev services is a convenience layer, never the only layer.
"""

from __future__ import annotations

import hashlib
import os
import re
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Annotated, Literal, Protocol, Self, TypeVar, cast

from fastapi import Depends, Header, Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

from saakshya.api.activity_view import ActivityView
from saakshya.api.certificate_view import CertificateView
from saakshya.api.consent_view import ConsentBody, ConsentListView, ConsentView
from saakshya.api.errors import ApiError
from saakshya.api.report_view import CaseReportView
from saakshya.api.sanctions_view import SanctionsView
from saakshya.api.schemas import (
    AnswerView,
    AuditAction,
    AuditCheckpointView,
    AuditEventView,
    AuditVerifyResponse,
    CaseDetail,
    CaseStatus,
    CaseSummary,
    CreateCaseRequest,
    DecisionKind,
    DecisionRequestBody,
    DecisionView,
    EvidenceView,
    ObjectionView,
    ReviewPacket,
    Role,
    RunStarted,
    WorkflowView,
)
from saakshya.store.repos.customer_messages import CustomerMessage
from saakshya.store.repos.customer_messages import Status as MessageStatus

if TYPE_CHECKING:
    from saakshya.api.changes_view import ChangesView
    from saakshya.api.insight_view import BriefView, ChainTrialView, HelperView

T = TypeVar("T")
DEV_ENV = "dev"
_DEFAULT_ENV = "unset"  # fail closed: a missing SAAKSHYA_ENV is treated as NOT dev
MIN_SECRET_BYTES = 32


class ApiSettings(BaseModel):
    """Limits and switches for the API.

    Defaults are the values proposed in CCR-004 item 7 and spike R1. They move to `config/app.yaml`
    (`api:` section, owned by Nikhil) once he adds it; see docs/architecture/api/REQUESTS_TO_NIKHIL.md.
    Fails (pydantic ValidationError) when demo data is requested outside dev or the secret is too short.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    env: str = Field(default=_DEFAULT_ENV, min_length=1, max_length=32)
    demo_data: bool = False
    auth_secret: SecretStr | None = None
    max_json_body_bytes: int = Field(default=1_048_576, gt=0)
    # Hansika's chunked upload router enforces its own (larger) limits.
    body_limit_exempt_prefixes: tuple[str, ...] = ("/api/v1/uploads",)
    access_token_minutes: int = Field(default=60, gt=0, le=24 * 60)
    login_max_failures: int = Field(default=5, gt=0)
    login_lockout_minutes: int = Field(default=15, gt=0)
    page_size_default: int = Field(default=20, gt=0)
    page_size_max: int = Field(default=100, gt=0)
    bcrypt_cost: int = Field(default=13, ge=4, le=31)  # spike R1: 13 = ~374 ms on Rishith's laptop
    idempotency_ttl_hours: int = Field(default=24, gt=0)
    idempotency_max_entries: int = Field(default=10_000, gt=0)
    # Which services back the API when create_app() is not given one explicitly:
    #   "none"  - nothing configured: data endpoints answer 503 (fail closed)
    #   "dev"   - DEV ONLY in-memory stand-in (requires SAAKSHYA_ENV=dev and SAAKSHYA_DEMO_DATA=1)
    #   "store" - the real store (`store.lifecycle`) on the SQLite file `database_path`; allowed in any env
    services_backend: Literal["none", "dev", "store"] = "none"
    database_path: str | None = Field(default=None, min_length=1)

    @property
    def is_dev(self) -> bool:
        return self.env == DEV_ENV

    @property
    def backend(self) -> Literal["none", "dev", "store"]:
        """`services_backend`, where demo data implies the DEV ONLY services."""
        return "dev" if self.demo_data else self.services_backend

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.demo_data and not self.is_dev:
            raise ValueError("SAAKSHYA_DEMO_DATA=1 is only allowed with SAAKSHYA_ENV=dev")
        if self.services_backend == "dev" and not (self.is_dev and self.demo_data):
            raise ValueError(
                "the DEV ONLY services need SAAKSHYA_ENV=dev and SAAKSHYA_DEMO_DATA=1; outside dev use the store"
            )
        if self.demo_data and self.services_backend == "store":
            raise ValueError(
                "SAAKSHYA_DEMO_DATA=1 and SAAKSHYA_SERVICES=store are mutually exclusive"
            )
        if self.services_backend == "store" and not self.database_path:
            raise ValueError("SAAKSHYA_SERVICES=store needs SAAKSHYA_DB_PATH (an SQLite file path)")
        if self.page_size_default > self.page_size_max:
            raise ValueError("page_size_default must not exceed page_size_max")
        if (
            self.auth_secret is not None
            and len(self.auth_secret.get_secret_value().encode()) < MIN_SECRET_BYTES
        ):
            raise ValueError(f"SAAKSHYA_AUTH_SECRET must be at least {MIN_SECRET_BYTES} bytes")
        return self

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> ApiSettings:
        """Read SAAKSHYA_ENV, SAAKSHYA_DEMO_DATA, SAAKSHYA_AUTH_SECRET, SAAKSHYA_SERVICES and SAAKSHYA_DB_PATH.
        SAAKSHYA_SERVICES defaults to "dev" when demo data is on, otherwise "none". Raises ValueError on bad values."""
        env = os.environ if environ is None else environ
        demo_flag = env.get("SAAKSHYA_DEMO_DATA", "0").strip()
        if demo_flag not in ("", "0", "1"):
            raise ValueError("SAAKSHYA_DEMO_DATA must be 0 or 1")
        backend = env.get("SAAKSHYA_SERVICES", "").strip() or (
            "dev" if demo_flag == "1" else "none"
        )
        if backend not in ("none", "dev", "store"):
            raise ValueError("SAAKSHYA_SERVICES must be none, dev or store")
        secret = env.get("SAAKSHYA_AUTH_SECRET", "").strip()
        db_path = env.get("SAAKSHYA_DB_PATH", "").strip()
        return cls(
            env=env.get("SAAKSHYA_ENV", _DEFAULT_ENV).strip() or _DEFAULT_ENV,
            demo_data=demo_flag == "1",
            auth_secret=SecretStr(secret) if secret else None,
            services_backend=backend,  # type: ignore[arg-type]
            database_path=db_path or None,
        )


# ---------------------------------------------------------------- records shared by services and API
@dataclass(frozen=True)
class UserRecord:
    """A user as the services layer stores it. `password_hash` never leaves the API process."""

    user_id: str
    username: str
    role: Role
    password_hash: bytes
    disabled: bool = False


@dataclass(frozen=True)
class AuthenticatedUser:
    """The caller, as established from a valid token and re-read from the users store on every request."""

    user_id: str
    username: str
    role: Role


@dataclass(frozen=True)
class AuditEntry:
    """What the API asks the services layer to append to the audit chain. Ids and codes only: no PII."""

    action: AuditAction
    request_id: str
    actor_user_id: str | None = None
    case_id: str | None = None
    subject_ref: str | None = None
    error_code: str | None = None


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
"""API pre-check (both services layers): a run may only start from these statuses, so the API can
give a precise error before touching the store. `store.lifecycle.start_run` enforces the same set
authoritatively inside its own transaction (request 5d) — this is a convenience, not the only
check; kept as its own literal here rather than imported, so `api.deps` (used by the store-free
`dev_services`) stays independent of `saakshya.store`. T-API-112
(`tests/api/test_lifecycle_services.py`) fails if the two sets ever differ."""

DECISION_STATUS: Mapping[DecisionKind, CaseStatus] = {
    DecisionKind.APPROVE: CaseStatus.APPROVED,
    DecisionKind.REJECT: CaseStatus.REJECTED,
    DecisionKind.SEND_BACK: CaseStatus.SENT_BACK,
}
"""Case status after an accepted decision (same table as `store.decisions.finalize_decision`)."""


class Clock(Protocol):
    def now(self) -> datetime: ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


class Services(Protocol):
    """What the routers need from the rest of the system.

    Implementations raise `ApiError` (errors.py) with a catalogue code for expected refusals (stale approval,
    open objection, wrong state); anything else is a bug and becomes E-SYS-001.
    """

    def is_ready(self) -> bool:
        """True when the store and other dependencies answer. Must not raise."""
        ...

    def get_user_by_username(self, username: str) -> UserRecord | None: ...

    def get_user_by_id(self, user_id: str) -> UserRecord | None: ...

    def record_audit(self, entry: AuditEntry) -> None:
        """Only for events no state change carries: login success/failure/lockout, logout, audit verification."""
        ...

    def list_cases(
        self, status: CaseStatus | None, offset: int, limit: int
    ) -> tuple[list[CaseSummary], int]: ...

    def get_case(self, case_id: str) -> CaseDetail | None: ...

    def get_review_packet(self, case_id: str) -> ReviewPacket | None: ...

    def review_packet_missing(self, case_id: str) -> list[str]:
        """Why a known case has no review packet (R-RS-04, agreed Tue 8 Dec): `["RUN"]` when it has no run yet,
        otherwise the parts its current run lacks, in this order: `LOAN_PROPOSAL`, `CAM_VERSION`. Empty when the
        packet exists or the case is unknown. A read only: it decides nothing."""
        ...

    def get_evidence(self, case_id: str, ev_id: str) -> EvidenceView | None:
        """One evidence row of `case_id` (W3-RS-02, ruled by Nikhil Tue 15 Dec). `None` when the id is unknown
        OR belongs to another case: an evidence id is never readable across cases. A read only."""
        ...

    def get_document_page(
        self, case_id: str, doc_id: str, page: int, ev_id: str | None
    ) -> tuple[bytes, bool] | None:
        """One page of one of this case's documents as a PNG, and whether the row of `ev_id` was found and marked.
        `None` when the case, the document, its file or the page is unknown. A read only."""
        ...

    def remove_case(self, actor: AuthenticatedUser, case_id: str, request_id: str) -> None:
        """Take a case off the list. Nothing is deleted from the store and the audit log records it. Refused
        (E-API-008) once anything was decided on the case, or while it is being analysed."""
        ...

    def ask_case(self, case_id: str, question: str, after: str = "") -> AnswerView | None:
        """An answer from what the case holds, or `None` when the case is unknown. A read only."""
        ...

    def ask_desk(self, question: str, case_id: str | None, page: str = "") -> HelperView:
        """An answer about all cases, the lending rules or this app; `case_id` and `page`: where it was asked. A read."""
        ...

    def private_names(self) -> list[str]:
        """Every business and person in the store. Only to keep a question here, never to show or to log."""
        ...

    def guide_is_on(self) -> bool:
        """May the guide ask an online model?"""
        ...

    def set_guide(self, actor: AuthenticatedUser, on: bool) -> None: ...

    def get_brief(self, case_id: str) -> BriefView | None:
        """What to ask the owner, and companies shared with other cases. A read only."""
        ...

    def get_changes(self, case_id: str) -> ChangesView | None:
        """What changed between the last two finished runs, or `None` when the case is unknown. A read only."""
        ...

    def get_email(self, case_id: str) -> str | None:
        """The address of the business. A contact detail: never in a log, a chat answer or the audit trail."""
        ...

    def list_messages(self, case_id: str) -> list[CustomerMessage]:
        """The messages to the customer, newest first. A read only."""
        ...

    def list_consents(self, case_id: str) -> ConsentListView | None:
        """The consent records of a case, oldest first, or `None` when the case is unknown. A read only."""
        ...

    def record_consent(
        self, actor: AuthenticatedUser, case_id: str, body: ConsentBody
    ) -> ConsentView:
        """Add one consent record. It is never changed afterwards; it blocks nothing."""
        ...

    def try_audit(self, seq: int | None) -> ChainTrialView | None:
        """Change one audit line in a copy in memory and say where the check finds it. The log is only read."""
        ...

    def list_sanctions(self) -> SanctionsView:
        """The approved loans, newest first: draft entries of a practice ledger. A read only."""
        ...

    def get_certificate(self, case_id: str) -> CertificateView | None:
        """The integrity check of the latest decision of a case, or `None` when the case is unknown or has no
        decision. A read only."""
        ...

    def get_activity(self, case_id: str) -> ActivityView | None:
        """Who wrote what in the current run, and when, or `None` when the case is unknown. A read only."""
        ...

    def get_report(self, case_id: str) -> CaseReportView | None:
        """The report of a case for printing, or `None` when the case is unknown. A read only."""
        ...

    def get_workflow(self, case_id: str) -> WorkflowView | None:
        """What each agent did in the case's current run, in order. `None` when the case is unknown. A read only."""
        ...

    # Writes audit themselves, in the same transaction as the change (the store does; the dev stand-in mimics it).
    def create_case(
        self, actor: AuthenticatedUser, request: CreateCaseRequest, request_id: str
    ) -> CaseDetail: ...

    def set_email(self, actor: AuthenticatedUser, case_id: str, email: str | None) -> None: ...

    def begin_message(
        self, actor: AuthenticatedUser, case_id: str, key: str, *, language: str, to: str, subject: str, text: str
    ) -> tuple[CustomerMessage, bool]:  # fmt: skip
        """Store a message as "sending" before the mail server is called. False: it was stored before, send nothing."""
        ...

    def finish_message(
        self, message: CustomerMessage, status: MessageStatus, problem: str | None, request_id: str
    ) -> None:
        """Close a message once. A sent one is written to the audit trail in the same transaction."""
        ...

    def start_run(self, actor: AuthenticatedUser, case_id: str, request_id: str) -> RunStarted: ...

    def answer_objection(
        self,
        actor: AuthenticatedUser,
        case_id: str,
        objection_id: str,
        answer_text: str,
        request_id: str,
    ) -> ObjectionView: ...

    def submit_decision(
        self,
        actor: AuthenticatedUser,
        case_id: str,
        body: DecisionRequestBody,
        idempotency_key: str,
        request_id: str,
    ) -> DecisionView: ...

    def list_audit(
        self,
        case_id: str | None,
        action: AuditAction | None,
        offset: int,
        limit: int,
        *,
        decisions_only: bool = False,
    ) -> tuple[list[AuditEventView], int]: ...

    def verify_audit_chain(self) -> AuditVerifyResponse: ...

    def audit_checkpoint(self) -> AuditCheckpointView: ...


# ---------------------------------------------------------------- dependencies
def get_settings(request: Request) -> ApiSettings:
    settings: ApiSettings = request.app.state.settings
    return settings


def get_optional_services(request: Request) -> Services | None:
    services: Services | None = request.app.state.services
    return services


def get_services(request: Request) -> Services:
    """The configured services, or 503 E-SYS-002 when none are configured (fail closed)."""
    services: Services | None = request.app.state.services
    if services is None:
        raise ApiError("E-SYS-002")
    return services


def get_clock(request: Request) -> Clock:
    clock: Clock = request.app.state.clock
    return clock


def get_request_id(request: Request) -> str:
    request_id: str = request.state.request_id
    return request_id


def get_client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


_IDEMPOTENCY_KEY_RE = re.compile(r"^[A-Za-z0-9-]{16,64}$")


def require_idempotency_key(
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> str:
    """428 E-API-007 when missing; 422 E-API-002 when not 16-64 chars of [A-Za-z0-9-] (a UUID fits)."""
    if idempotency_key is None:
        raise ApiError("E-API-007")
    if not _IDEMPOTENCY_KEY_RE.fullmatch(idempotency_key):
        raise ApiError("E-API-002", {"fields": "header.Idempotency-Key"})
    return idempotency_key


@dataclass
class _IdemEntry:
    fingerprint: str
    result: object
    created_at: datetime


class IdempotencyStore:
    """Replays the original result for a repeated (scope, key, same request); refuses the same key with a
    different request. In memory, bounded, with a TTL; a single lock serialises writes (PoC: one API process).
    Only successful results are stored: a refused request can be retried with the same key.
    The store (Nikhil) keeps the authoritative UNIQUE(idempotency key) for decisions."""

    def __init__(self, ttl: timedelta, max_entries: int, clock: Clock) -> None:
        self._ttl = ttl
        self._max = max_entries
        self._clock = clock
        self._entries: dict[tuple[str, str], _IdemEntry] = {}
        self._lock = threading.RLock()

    @staticmethod
    def fingerprint(*parts: str) -> str:
        return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()

    def run(
        self, scope: str, key: str, fingerprint: str, conflict_code: str, action: Callable[[], T]
    ) -> T:
        with self._lock:
            now = self._clock.now()
            self._entries = {
                k: e for k, e in self._entries.items() if now - e.created_at < self._ttl
            }
            entry = self._entries.get((scope, key))
            if entry is not None:
                if entry.fingerprint != fingerprint:
                    raise ApiError(conflict_code)
                return cast("T", entry.result)
            result = action()
            if len(self._entries) >= self._max:
                oldest = min(self._entries, key=lambda k: self._entries[k].created_at)
                del self._entries[oldest]
            self._entries[(scope, key)] = _IdemEntry(fingerprint, result, now)
            return result


def get_idempotency_store(request: Request) -> IdempotencyStore:
    store: IdempotencyStore = request.app.state.idempotency
    return store


SettingsDep = Annotated[ApiSettings, Depends(get_settings)]
IdempotencyKeyDep = Annotated[str, Depends(require_idempotency_key)]
IdempotencyStoreDep = Annotated[IdempotencyStore, Depends(get_idempotency_store)]
OptionalServicesDep = Annotated[Services | None, Depends(get_optional_services)]
ServicesDep = Annotated[Services, Depends(get_services)]
ClockDep = Annotated[Clock, Depends(get_clock)]
RequestIdDep = Annotated[str, Depends(get_request_id)]
ClientIpDep = Annotated[str, Depends(get_client_ip)]
