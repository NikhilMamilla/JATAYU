"""Request and response models of the HTTP API.

Owner: Rishith.
Rules: pydantic only, `extra="forbid"`, frozen, no `float` (money is integer paise, ratios are Decimal strings).
LOCAL models until contracts v1.0 (Sun 6 Dec); then they are built from / adapted to the contract types (CCR-004).
Text that comes from documents or an LLM is typed `UntrustedText`: the OpenAPI schema marks it `x-untrusted`,
and the UI must render it as plain text, never as HTML.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

UntrustedText = Annotated[
    str, StringConstraints(max_length=2000), Field(json_schema_extra={"x-untrusted": True})
]
Sha256Hex = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
EvidenceId = Annotated[str, StringConstraints(pattern=r"^ev:[0-9A-F]{6}:[TRFPS]:p\d{3}:r\d{3}$")]
Paise = Annotated[int, Field(ge=0, le=10**15)]
SignedPaise = Annotated[int, Field(ge=-(10**15), le=10**15)]
ResourceId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9-]{1,64}$")]


class ApiModel(BaseModel):
    """Base for every API model: immutable and strict about unknown fields."""

    model_config = ConfigDict(frozen=True, extra="forbid")


# ---------------------------------------------------------------- enums (local until contracts v1.0)
class Role(StrEnum):
    OFFICER = "officer"
    ANALYST = "analyst"
    ADMIN = "admin"


class CaseStatus(StrEnum):
    DRAFT = "DRAFT"
    ANALYSING = "ANALYSING"
    AWAITING_REVIEW = "AWAITING_REVIEW"
    SENT_BACK = "SENT_BACK"
    APPROVED = "APPROVED"  # approved for sanction; the ledger entry is a DRAFT sanction, nothing else happens
    REJECTED = "REJECTED"
    FAILED = "FAILED"


class DecisionKind(StrEnum):
    APPROVE = "APPROVE"  # UI label: "Approve for sanction"
    REJECT = "REJECT"
    SEND_BACK = "SEND_BACK"


class Severity(StrEnum):
    INFO = "INFO"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class BlockerClass(StrEnum):
    HARD = "HARD"
    OVERRIDABLE = "OVERRIDABLE"


class ObjectionStatus(StrEnum):
    OPEN = "OPEN"
    ANSWERED = "ANSWERED"
    CLEARED = "CLEARED"


class PolicyOutcome(StrEnum):
    PASS = "PASS"  # noqa: S105 - a policy outcome, not a password
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"


class AuditAction(StrEnum):
    AUTH_LOGIN_SUCCEEDED = "AUTH_LOGIN_SUCCEEDED"
    AUTH_LOGIN_FAILED = "AUTH_LOGIN_FAILED"
    AUTH_LOCKED_OUT = "AUTH_LOCKED_OUT"
    AUTH_LOGOUT = "AUTH_LOGOUT"
    CASE_CREATED = "CASE_CREATED"
    RUN_STARTED = "RUN_STARTED"
    OBJECTION_ANSWERED = "OBJECTION_ANSWERED"
    DECISION_ACCEPTED = "DECISION_ACCEPTED"
    DECISION_REFUSED = "DECISION_REFUSED"
    AUDIT_CHAIN_VERIFIED = "AUDIT_CHAIN_VERIFIED"


# ---------------------------------------------------------------- health
class HealthResponse(ApiModel):
    """Liveness: the process is up. Reveals nothing else."""

    status: Literal["ok"]


class ReadyResponse(ApiModel):
    """Readiness: the services the API depends on answer."""

    status: Literal["ready"]


# ---------------------------------------------------------------- errors
ErrorCode = Literal[
    "E-AUTH-001",
    "E-AUTH-002",
    "E-AUTH-003",
    "E-AUTH-004",
    "E-AUTH-005",
    "E-AUTH-006",
    "E-API-001",
    "E-API-002",
    "E-API-003",
    "E-API-004",
    "E-API-005",
    "E-API-006",
    "E-API-007",
    "E-API-008",
    "E-DEC-001",
    "E-DEC-002",
    "E-DEC-003",
    "E-DEC-004",
    "E-DEC-005",
    "E-DEC-006",
    "E-DEC-007",
    "E-SYS-001",
    "E-SYS-002",
]
"""Every code the API can return. Published as an enum in OpenAPI so the UI's message table is checked by the
TypeScript compiler. Must equal the keys of `errors.API_ERRORS` (test T-API-28) and of the contracts
`ERROR_CATALOGUE` (test T-API-29)."""


class ErrorBody(ApiModel):
    """The single error shape. `details` carries only safe, structured hints (never raw exception text)."""

    code: ErrorCode
    message: str = Field(max_length=200)
    retryable: bool
    request_id: str
    details: dict[str, str] = Field(default_factory=dict)


class ErrorEnvelope(ApiModel):
    """Every error response body: `{"error": {...}}`."""

    error: ErrorBody


# ---------------------------------------------------------------- auth
class LoginRequest(ApiModel):
    username: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
    # 72-byte bcrypt limit is checked in the route (spike R1) so an over-long password gets E-AUTH-001, not 422.
    password: str = Field(min_length=1, max_length=128)


class UserView(ApiModel):
    user_id: str
    username: str
    role: Role


class TokenResponse(ApiModel):
    access_token: str
    token_type: Literal["bearer"]
    expires_in: int = Field(description="seconds")
    user: UserView


# ---------------------------------------------------------------- cases
class CaseSummary(ApiModel):
    case_id: str
    applicant_label: UntrustedText
    status: CaseStatus
    case_version: int = Field(ge=1)
    current_run_no: int | None = Field(default=None, ge=1)
    requested_amount_paise: Paise
    updated_at: datetime
    synthetic: bool


class CaseListResponse(ApiModel):
    items: list[CaseSummary]
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total: int = Field(ge=0)
    synthetic: bool = Field(description="true when any listed data is synthetic")


class StatusChange(ApiModel):
    status: CaseStatus
    at: datetime


class CaseDetail(CaseSummary):
    created_at: datetime
    created_by: str
    status_history: list[StatusChange]


class CreateCaseRequest(ApiModel):
    applicant_label: str = Field(min_length=1, max_length=120)
    requested_amount_paise: int = Field(gt=0, le=10**15)


class RunStarted(ApiModel):
    case_id: str
    run_no: int = Field(ge=1)
    status: CaseStatus
    case_version: int = Field(ge=1)


# ---------------------------------------------------------------- review packet
class ProposalScenario(ApiModel):
    label: str
    amount_paise: Paise
    tenure_months: int = Field(ge=1, le=600)
    emi_paise: Paise


class LoanProposalView(ApiModel):
    proposal_id: str
    proposal_hash: Sha256Hex
    amount_paise: Paise
    tenure_months: int = Field(ge=1, le=600)
    emi_paise: Paise
    rate_bp: int = Field(ge=0, le=10_000)
    risk_grade: Literal["A", "B", "C", "D", "E", "INCONCLUSIVE"]
    binding_constraint: str
    scenarios: list[ProposalScenario]


class CamSentenceView(ApiModel):
    sentence_id: str
    section: str
    text: UntrustedText
    claim_ids: list[str]
    ev_ids: list[EvidenceId]
    status: Literal["OK", "DELETED_INSUFFICIENT_EVIDENCE"]


class CamView(ApiModel):
    cam_version_no: int = Field(ge=1)
    cam_hash: Sha256Hex
    sentences: list[CamSentenceView]
    limitations: list[str]


class ObjectionView(ApiModel):
    objection_id: str
    code: str
    severity: Severity
    blocker_class: BlockerClass
    status: ObjectionStatus
    owner_agent: str
    text: UntrustedText
    ev_ids: list[EvidenceId]
    answer_text: UntrustedText | None = None
    answered_by: str | None = None
    answered_at: datetime | None = None


class PolicyResultView(ApiModel):
    rule_id: str
    rule_kind: Literal["HARD", "SOFT"]
    outcome: PolicyOutcome
    observed_text: str
    threshold_text: str
    ev_ids: list[EvidenceId]


class MetricView(ApiModel):
    code: str
    value_text: str | None = Field(
        description="integer or Decimal as a string; null when INCONCLUSIVE"
    )
    unit: Literal["PAISE", "BPS", "RATIO", "COUNT", "MONTHS", "BOOL"]
    status: Literal["OK", "PARTIAL", "INCONCLUSIVE"]
    ev_ids: list[EvidenceId]


class FindingView(ApiModel):
    finding_id: str
    code: str
    severity: Severity
    agent: str
    text: UntrustedText
    ev_ids: list[EvidenceId]


class BlockingSummary(ApiModel):
    """Computed by the services layer (the store in Week 2), never by the API or the UI.
    Same meaning as contracts `review.BlockingSummary`: blocked iff any objection is OPEN."""

    blocked: bool
    open_objections: int = Field(ge=0)
    open_hard: int = Field(ge=0)
    open_critical: int = Field(ge=0)
    reasons: list[str]


class ReviewPacket(ApiModel):
    case_id: str
    status: CaseStatus
    case_version: int = Field(ge=1)
    run_no: int = Field(ge=1)
    proposal_hash: Sha256Hex
    cam_hash: Sha256Hex
    proposal: LoanProposalView
    cam: CamView
    objections: list[ObjectionView]
    policy_results: list[PolicyResultView]
    metrics: list[MetricView]
    findings: list[FindingView]
    blocking: BlockingSummary
    synthetic: bool


# ---------------------------------------------------------------- objections and decisions
class AnswerObjectionRequest(ApiModel):
    answer_text: str = Field(min_length=10, max_length=2000)


class DecisionRequestBody(ApiModel):
    """What the officer submits. There is deliberately NO officer/user field: identity comes from the token."""

    kind: DecisionKind
    case_version: int = Field(ge=1)
    run_no: int = Field(ge=1)
    proposal_hash: Sha256Hex
    cam_hash: Sha256Hex
    reason_text: str = Field(default="", max_length=2000)


class DecisionView(ApiModel):
    decision_id: str
    case_id: str
    kind: DecisionKind
    case_version: int
    run_no: int
    proposal_hash: Sha256Hex
    cam_hash: Sha256Hex
    reason_text: str
    decided_by: str
    decided_by_role: Role
    decided_at: datetime
    resulting_status: CaseStatus


# ---------------------------------------------------------------- audit
class AuditEventView(ApiModel):
    seq: int = Field(ge=1)
    at: datetime
    action: AuditAction
    actor_user_id: str | None
    case_id: str | None
    subject_ref: str | None
    error_code: str | None
    request_id: str
    event_hash: Sha256Hex


class AuditListResponse(ApiModel):
    items: list[AuditEventView]
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total: int = Field(ge=0)


class AuditVerifyResponse(ApiModel):
    ok: bool
    events_checked: int = Field(ge=0)
    first_broken_seq: int | None = None
