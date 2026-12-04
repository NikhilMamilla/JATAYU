"""Closed vocabularies shared across the system. Routing and validation read these, never free text.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

`MetricStatus` is defined here only (not also in `money.py`) per DECISIONS_LOG 2026-12-01:
"MetricStatus: single definition in enums.py".
"""

from __future__ import annotations

from enum import StrEnum


class AgentName(StrEnum):
    """Which agent produced or owns a record. architecture.md 11; master.md 7.2 #3."""

    INTAKE = "intake"
    CASH_FLOW = "cash_flow"
    FRAUD = "fraud"
    CREDIT_RISK = "credit_risk"
    POLICY = "policy"
    STRUCTURING = "structuring"
    CHALLENGER = "challenger"
    CAM_WRITER = "cam_writer"
    ORCHESTRATOR = "orchestrator"


class Severity(StrEnum):
    """Finding/objection/message severity, highest first when sorted by this enum's declaration order."""

    INFO = "INFO"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class FactBasis(StrEnum):
    """How a record was derived. architecture.md 5.4: a CALCULATED record needs formula_id and
    input evidence; an LLM-authored record may never carry OBSERVED or CALCULATED."""

    OBSERVED = "OBSERVED"
    CALCULATED = "CALCULATED"
    INFERRED = "INFERRED"
    RISK_INDICATOR = "RISK_INDICATOR"
    MISSING = "MISSING"
    CONTRADICTION = "CONTRADICTION"
    RECOMMENDATION = "RECOMMENDATION"


class CaseStatus(StrEnum):
    """Lifecycle status of a case."""

    DRAFT = "DRAFT"
    UPLOADED = "UPLOADED"
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    INTERRUPTED = "INTERRUPTED"
    NEEDS_DOCS = "NEEDS_DOCS"
    AGENT_FAILED = "AGENT_FAILED"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    SENT_BACK = "SENT_BACK"


class DocType(StrEnum):
    """Classified document type."""

    BANK_STATEMENT = "BANK_STATEMENT"
    GST_RETURN_1 = "GST_RETURN_1"
    GST_RETURN_3B = "GST_RETURN_3B"
    ITR = "ITR"
    FINANCIAL_STATEMENTS = "FINANCIAL_STATEMENTS"
    KYC = "KYC"
    UDYAM = "UDYAM"
    BUREAU_REPORT = "BUREAU_REPORT"
    LOAN_APPLICATION = "LOAN_APPLICATION"
    UNKNOWN = "UNKNOWN"


class RuleKind(StrEnum):
    """A policy rule's severity class: HARD rules fail-closed on UNKNOWN; SOFT ones do not."""

    HARD = "HARD"
    SOFT = "SOFT"


class MetricStatus(StrEnum):
    """Whether a computed metric could be fully evaluated. Single definition (see module docstring)."""

    OK = "OK"
    PARTIAL = "PARTIAL"
    INCONCLUSIVE = "INCONCLUSIVE"


class AgentStatus(StrEnum):
    """An agent's own run outcome. architecture.md 5.8 agent envelope."""

    OK = "ok"
    FALLBACK = "fallback"
    INCONCLUSIVE = "inconclusive"
    FAILED = "failed"


class MessageKind(StrEnum):
    """A2A message kind. Routing reads this, never the message's free-text `text` field."""

    FINDING = "FINDING"
    OBJECTION = "OBJECTION"
    REQUEST_RECHECK = "REQUEST_RECHECK"
    INCONCLUSIVE = "INCONCLUSIVE"
    ANSWER = "ANSWER"


class ExtractionSource(StrEnum):
    """How a piece of evidence was extracted. architecture.md 5.5."""

    PDF_TEXT = "pdf_text"
    OCR = "ocr"
    TABLE = "table"
    RULE = "rule"
    LLM_SUGGESTION = "llm_suggestion"


class BlockerClass(StrEnum):
    """Whether an objection can ever be cleared by an answer (OVERRIDABLE) or only superseded
    by a re-run that no longer raises it (HARD)."""

    HARD = "HARD"
    OVERRIDABLE = "OVERRIDABLE"


class ObjectionStatus(StrEnum):
    """Lifecycle status of a Challenger objection."""

    OPEN = "OPEN"
    CLEARED = "CLEARED"
    SUPERSEDED = "SUPERSEDED"


class DecisionKind(StrEnum):
    """The officer's final decision on a case."""

    APPROVE = "APPROVE"
    REJECT = "REJECT"
    SEND_BACK = "SEND_BACK"


class ChannelKind(StrEnum):
    """Payment channel for a bank transaction. master.md 7.2 #6. `ECS_NACH`, `CARD`, `INTERNAL`
    added per CCR-003 item 3.1 (decisions A3.1, v0.2)."""

    UPI = "UPI"
    NEFT = "NEFT"
    RTGS = "RTGS"
    IMPS = "IMPS"
    CHEQUE = "CHEQUE"
    CASH = "CASH"
    ECS_NACH = "ECS_NACH"
    CARD = "CARD"
    INTERNAL = "INTERNAL"
    OTHER = "OTHER"


class Role(StrEnum):
    """Human-user role for authorization."""

    OFFICER = "officer"
    ANALYST = "analyst"
    ADMIN = "admin"
