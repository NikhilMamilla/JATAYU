"""Request and response models of the HTTP API.

Owner: Rishith.
Rules: pydantic only, `extra="forbid"`, frozen, no `float` (money is integer paise, ratios are Decimal strings).
View models of the API. Enums are the contract's (0.2.2); the view models are adapted from the contract records by
the services layer (`lifecycle_services.py` for the real store, `dev_services.py` for the DEV ONLY stand-in).
Text that comes from documents or an LLM is typed `UntrustedText`: the OpenAPI schema marks it `x-untrusted`,
and the UI must render it as plain text, never as HTML.
"""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, Final, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from saakshya.contracts.audit import AuditAction
from saakshya.contracts.enums import (
    BlockerClass,
    CaseStatus,
    DecisionKind,
    DocType,
    ObjectionStatus,
    Role,
    Severity,
)

__all__ = [
    "AuditAction",
    "BlockerClass",
    "CaseStatus",
    "DecisionKind",
    "ObjectionStatus",
    "Role",
    "Severity",
]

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


EMAIL: Final = r"^[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]{1,63}(\.[A-Za-z0-9-]{1,63}){1,8}$"
"""One plain address. No spaces, commas, quotes or line breaks, so it can't name a second receiver."""
Email = Annotated[str, StringConstraints(max_length=254, pattern=EMAIL)]


# ---------------------------------------------------------------- enums: the contract's own (contracts 0.2.2)
# Re-exported so routers, services and tests keep importing them from here. CaseStatus values are the store's:
# DRAFT, UPLOADED, QUEUED, RUNNING, INTERRUPTED, NEEDS_DOCS, AGENT_FAILED, AWAITING_APPROVAL, APPROVED (approved for
# sanction; the ledger entry is a draft sanction record, nothing else happens), REJECTED, SENT_BACK.
# ObjectionStatus is OPEN / CLEARED (an OVERRIDABLE objection answered in writing) / SUPERSEDED (by a re-run).


class PolicyOutcome(StrEnum):
    """Same values as the contract's `PolicyOutcome` literal (PASS / FAIL / UNKNOWN)."""

    PASS = "PASS"  # noqa: S105 - a policy outcome, not a password
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"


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
    "E-API-009",
    "E-DEC-001",
    "E-DEC-002",
    "E-DEC-003",
    "E-DEC-004",
    "E-DEC-005",
    "E-DEC-006",
    "E-DEC-007",
    "E-DEC-008",
    "E-SYS-001",
    "E-SYS-002",
    "E-SYS-003",
    "E-UPL-001",
    "E-UPL-002",
    "E-UPL-003",
    "E-UPL-004",
    "E-UPL-005",
    "E-UPL-006",
    "E-UPL-007",
    "E-UPL-008",
    "E-UPL-009",
    "E-UPL-010",
    "E-ING-001",
    "E-ING-002",
    "E-ING-003",
    "E-ING-004",
    "E-ING-005",
    "E-ING-006",
    "E-ING-007",
    "E-ING-008",
    "E-ING-009",
    "E-ING-010",
    "E-ING-011",
    "E-ING-012",
    "E-LLM-001",
    "E-LLM-002",
    "E-LLM-003",
    "E-LLM-004",
    "E-LLM-005",
    "E-LLM-006",
    "E-LLM-007",
    "E-LLM-008",
    "E-POL-001",
    "E-POL-002",
    "E-POL-003",
    "E-POL-004",
    "E-POL-005",
    "E-POL-006",
    "E-POL-007",
    "E-POL-008",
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
    applicant_label: UntrustedText | None = Field(
        default=None,
        description="from CaseRecord.applicant_name (request 5a, CCR-005 item 2); "
        "null when the case has none",
        json_schema_extra={"x-untrusted": True},  # on the field itself, not only inside anyOf
    )
    status: CaseStatus
    case_version: int = Field(ge=1)
    current_run_no: int | None = Field(default=None, ge=1)
    requested_amount_paise: Paise | None = Field(
        default=None, description="from the parsed loan application; null until one exists"
    )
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


class CaseDecisionView(ApiModel):
    """The last decision on a case, as the case page shows it: what, who, when and the reason that was written."""

    kind: DecisionKind
    reason_text: UntrustedText
    decided_by_name: str | None = Field(description="the username; null when the user is unknown")
    decided_by_role: Role
    decided_at: datetime
    run_no: int = Field(ge=1)


class CaseDetail(CaseSummary):
    created_at: datetime
    created_by: str | None = None
    created_by_name: str | None = Field(
        default=None, description="the username; null for a ready-made case"
    )
    status_history: list[StatusChange]
    last_decision: CaseDecisionView | None = None


class CreateCaseRequest(ApiModel):
    """The requested amount is not part of case creation: it comes from the parsed loan application
    (`store.lifecycle.create_case` takes the applicant name only)."""

    applicant_label: str = Field(min_length=1, max_length=120)
    email: Email | None = Field(
        default=None, description="Used only to tell the business the decision"
    )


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
    deleted_count: int = Field(
        default=0, ge=0, description="sentences removed for insufficient evidence"
    )


class ObjectionView(ApiModel):
    objection_id: str
    code: str
    severity: Severity
    blocker_class: BlockerClass
    status: ObjectionStatus
    owner_agent: str
    raised_by: str | None = None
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


class MoneyCirclePartyView(ApiModel):
    """One party on the circle. `label` is the party key read from documents: untrusted text, shown as plain text."""

    label: UntrustedText
    is_applicant: bool = Field(
        description="True only when the stored bank statements prove this party is the APPLICANT account holder"
    )


class MoneyCircleView(ApiModel):
    """What the screen draws for a CIRCULAR_TRADING finding, built only from the finding's own params. The parties
    are in cycle order; when the applicant is one of them the list starts with it (the order is rotated, not
    changed)."""

    parties: list[MoneyCirclePartyView] = Field(min_length=2)
    amount_paise: Paise = Field(
        description="The money that went round the cycle in all trips together: the first hop's amount summed over "
        "every trip (`cycle_total_paise`). It is not the amount of one leg."
    )
    elapsed_days: int = Field(ge=0, description="First hop to last hop of the chosen trip")
    trips: int | None = Field(
        default=None,
        ge=1,
        description="Disjoint trips round the cycle. Not a param: read from the finding's own sentence, null when "
        "that sentence does not say it",
    )
    other_sets_fit: bool | None = Field(
        default=None,
        description="True: other payments also fit this circle, so the shown ones are not the only possible ones. "
        "False: all were counted and none other fits. Null: not known (the count was cut short, or an older run); "
        "then nothing may be said about it",
    )


class FindingView(ApiModel):
    finding_id: str
    code: str
    severity: Severity
    agent: str
    text: UntrustedText
    ev_ids: list[EvidenceId]
    money_circle: MoneyCircleView | None = Field(
        default=None,
        description="Only for CIRCULAR_TRADING, and null when its params are missing or malformed",
    )


class WorkflowDocumentView(ApiModel):
    doc_id: str
    doc_type: str
    page_count: int | None = Field(default=None, ge=0)
    read_status: str | None = Field(
        default=None,
        description="How this run finished reading the file; null while it has not, and for prepared demo data",
    )
    holder_role: str | None = Field(
        default=None,
        description="Whose account a bank statement is; null until its rows are stored",
    )
    holder_label: UntrustedText | None = None
    file: Literal["UPLOADED", "SAMPLE"] | None = Field(
        default=None,
        description="UPLOADED: the file somebody uploaded, checked against its hash. SAMPLE: a PDF drawn from "
        "loaded demo data. Null when there is no file to show",
    )


class WorkflowStepView(ApiModel):
    agent: str
    state: Literal["DONE", "WORKING", "WAITING", "NOT_RUN"]


class WorkflowMonthView(ApiModel):
    label: str
    inflow_paise: Paise
    outflow_paise: Paise


class WorkflowMetricView(ApiModel):
    agent: str
    code: str
    value_text: str | None = None
    unit: Literal["PAISE", "BPS", "RATIO", "COUNT", "MONTHS", "BOOL"]
    status: Literal["OK", "PARTIAL", "INCONCLUSIVE"]
    ev_ids: list[EvidenceId]


class WorkflowFactorView(ApiModel):
    factor_code: str
    observed_text: UntrustedText | None = None
    points: int = Field(ge=0)
    max_points: int = Field(gt=0)
    status: Literal["OK", "MISSING"]
    ev_ids: list[EvidenceId]


class WorkflowCapView(ApiModel):
    cap_code: str
    capped_at: str


class WorkflowRiskView(ApiModel):
    grade: Literal["A", "B", "C", "D", "E", "INCONCLUSIVE"]
    score_points: int = Field(ge=0)
    max_points: int = Field(gt=0)
    factors: list[WorkflowFactorView]
    caps: list[WorkflowCapView]


class WorkflowMessageView(ApiModel):
    """One message an agent sent to another agent in this run, as stored."""

    frm: str
    to: str
    kind: str
    code: str
    text: UntrustedText
    ev_ids: list[EvidenceId]


class WorkflowView(ApiModel):
    """What each agent did in the current run, in order. A read only: it decides nothing and computes nothing."""

    case_id: str
    status: CaseStatus
    run_no: int | None = Field(default=None, ge=1)
    documents: list[WorkflowDocumentView]
    steps: list[WorkflowStepView]
    months: list[WorkflowMonthView]
    metrics: list[WorkflowMetricView]
    risk: WorkflowRiskView | None = None
    messages: list[WorkflowMessageView]
    synthetic: bool


class EngineRuleView(ApiModel):
    rule_id: str
    rule_kind: Literal["HARD", "SOFT"]
    threshold_text: str
    blocks_when_unknown: bool
    clause_ref: str
    reason: str


class EngineBandView(ApiModel):
    from_text: str | None = None
    to_text: str | None = None
    points: int = Field(ge=0)


class EngineFactorView(ApiModel):
    factor_code: str
    max_points: int = Field(gt=0)
    reason: str
    bands: list[EngineBandView]


class EngineCardView(ApiModel):
    card_id: Literal["standard", "thin_file"]
    best_grade: str
    factors: list[EngineFactorView]


class EngineGradeView(ApiModel):
    grade: str
    min_points: int = Field(ge=0)


class EngineCapView(ApiModel):
    cap_code: str
    capped_at: str
    reason: str


class EngineView(ApiModel):
    """The policy and the scorecard the worker runs with, loaded and checked the same way."""

    policy_id: str
    policy_version: int = Field(ge=1)
    rules: list[EngineRuleView]
    rate_bps_by_grade: dict[str, int]
    tenures_months: list[int]
    min_loan_paise: Paise
    scorecard_version: str
    min_scored_weight_pct: int = Field(ge=0, le=100)
    grades: list[EngineGradeView]
    caps: list[EngineCapView]
    cards: list[EngineCardView]
    synthetic: bool


class EvidenceView(ApiModel):
    """One evidence row, read by its id inside one case (W3-RS-02). Where a fact came from: the document, the
    physical page (0 = the whole document), the row or field ordinal and how it was extracted. `text_excerpt` is
    document text: at most the cited line, typed untrusted, rendered as plain text."""

    ev_id: EvidenceId
    case_id: str
    doc_id: str
    page: int = Field(ge=0, le=999)
    row: int = Field(ge=0, le=999)
    kind: Literal["T", "R", "F", "P", "S"] = Field(
        description="T transaction, R table row, F field, P page, S scan signal"
    )
    extraction_source: str
    confidence_pct: int | None = Field(default=None, ge=0, le=100)
    text_excerpt: UntrustedText
    created_run_no: int = Field(ge=1)
    synthetic: bool
    doc_type: DocType | None = Field(
        default=None, description="The classified paper the row is on; null when not recorded"
    )
    field_name: str | None = Field(
        default=None,
        description="The parsed field this id is cited by (e.g. `pan`); null for a transaction or when not found",
    )
    txn_date: date | None = Field(default=None, description="Bank row only: the transaction date")
    party: UntrustedText | None = Field(
        default=None, description="Bank row only: the payer or payee read from the narration"
    )
    amount_paise: Paise | None = Field(default=None, description="Bank row only: the amount")
    direction: Literal["CR", "DR"] | None = Field(
        default=None, description="Bank row only: CR money in, DR money out"
    )


class EvidenceBatch(ApiModel):
    """Several evidence rows of one case, read together. `items` keeps the order asked for; an id that is not
    this case's (unknown, or another case's) is listed in `missing` and never described."""

    case_id: str
    items: list[EvidenceView]
    missing: list[EvidenceId]


class BlockingSummary(ApiModel):
    """Computed by the services layer (the store in Week 2), never by the API or the UI.
    Same meaning as contracts `review.BlockingSummary`: blocked iff any objection is OPEN and RULE-origin
    (contracts `review.objection_blocks_approval`). An LLM-origin objection is advisory: it is listed in
    `objections` but never blocks. The counts and reasons cover the blocking objections only."""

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
    two_papers: str | None = Field(
        default=None,
        description="Set only on a blocked case that holds two papers of one kind: what to do, for the officer",
    )
    synthetic: bool


# ---------------------------------------------------------------- objections and decisions
class AnswerObjectionRequest(ApiModel):
    answer_text: str = Field(min_length=10, max_length=2000)


class QuestionBody(ApiModel):
    question: str = Field(min_length=2, max_length=400)
    after: str | None = Field(
        default=None,
        max_length=400,
        description="What the last answer was about, so that `which date?` can point to it",
    )


class AnswerLineView(ApiModel):
    text: str
    ev_ids: list[str]


class AnswerRowView(ApiModel):
    date: str
    party: str
    text: str
    way: str
    paise: int
    ev_id: str


class AnswerView(ApiModel):
    how: str
    """FACTS, MODEL, CALCULATED, ASKS, NOT_FOUND or REFUSED: said on the screen, so nobody has to guess who wrote it."""
    lines: list[AnswerLineView]
    rows: list[AnswerRowView] = Field(default_factory=list)
    dropped: int = 0
    about: str = Field(default="", description="Send it back as `after` with the next question")
    next: list[str] = Field(
        default_factory=list, description="Two questions that this case can answer"
    )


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
DECISION_ACTIONS: Final = frozenset({AuditAction.DECISION_ACCEPTED, AuditAction.DECISION_REFUSED})
"""What "only the decisions" means in the audit trail: made, or refused by the system."""


class AuditEventView(ApiModel):
    seq: int = Field(ge=0)
    at: datetime
    action: AuditAction
    actor_user_id: str | None
    actor_name: str | None = Field(
        default=None, description="the username of actor_user_id; null for the system"
    )
    actor_role: Role | None = Field(
        default=None, description="the role of actor_user_id today; null for the system"
    )
    decision: DecisionKind | None = Field(
        default=None, description="which decision a DECISION_ACCEPTED event records"
    )
    case_id: str | None
    business: UntrustedText | None = Field(
        default=None, description="the business of case_id; null once the case was deleted"
    )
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


class AuditCheckpointView(ApiModel):
    """The last line of the audit trail, to keep outside this computer. `scripts/audit_checkpoint.py` reads it back."""

    format: Literal["saakshya-audit-checkpoint-1"] = "saakshya-audit-checkpoint-1"
    seq: int = Field(ge=0)
    hash: str
    count: int = Field(ge=0)
    taken_at: datetime
