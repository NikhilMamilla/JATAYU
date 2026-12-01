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
from typing import Annotated, Protocol, Self, TypeVar, cast

from fastapi import Depends, Header, Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

from saakshya.api.errors import ApiError
from saakshya.api.schemas import (
    AuditAction,
    AuditEventView,
    AuditVerifyResponse,
    CaseDetail,
    CaseStatus,
    CaseSummary,
    CreateCaseRequest,
    DecisionRequestBody,
    DecisionView,
    ObjectionView,
    ReviewPacket,
    Role,
    RunStarted,
)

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

    @property
    def is_dev(self) -> bool:
        return self.env == DEV_ENV

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.demo_data and not self.is_dev:
            raise ValueError("SAAKSHYA_DEMO_DATA=1 is only allowed with SAAKSHYA_ENV=dev")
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
        """Read SAAKSHYA_ENV, SAAKSHYA_DEMO_DATA and SAAKSHYA_AUTH_SECRET. Raises ValueError on bad values."""
        env = os.environ if environ is None else environ
        demo_flag = env.get("SAAKSHYA_DEMO_DATA", "0").strip()
        if demo_flag not in ("", "0", "1"):
            raise ValueError("SAAKSHYA_DEMO_DATA must be 0 or 1")
        secret = env.get("SAAKSHYA_AUTH_SECRET", "").strip()
        return cls(
            env=env.get("SAAKSHYA_ENV", _DEFAULT_ENV).strip() or _DEFAULT_ENV,
            demo_data=demo_flag == "1",
            auth_secret=SecretStr(secret) if secret else None,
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

    def record_audit(self, entry: AuditEntry) -> None: ...

    def list_cases(
        self, status: CaseStatus | None, offset: int, limit: int
    ) -> tuple[list[CaseSummary], int]: ...

    def get_case(self, case_id: str) -> CaseDetail | None: ...

    def get_review_packet(self, case_id: str) -> ReviewPacket | None: ...

    def create_case(self, actor: AuthenticatedUser, request: CreateCaseRequest) -> CaseDetail: ...

    def start_run(self, actor: AuthenticatedUser, case_id: str) -> RunStarted: ...

    def answer_objection(
        self, actor: AuthenticatedUser, case_id: str, objection_id: str, answer_text: str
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
        self, case_id: str | None, action: AuditAction | None, offset: int, limit: int
    ) -> tuple[list[AuditEventView], int]: ...

    def verify_audit_chain(self) -> AuditVerifyResponse: ...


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
