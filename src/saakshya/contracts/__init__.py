"""L0 contracts: pure Pydantic types, enums, ID builders, error codes, ports (Protocols).

Owner: Nikhil ONLY (everyone else proposes changes through a CCR)
Allowed imports: pydantic and the standard library only
Status: v0.1 IN PROGRESS. v1.0 freeze target Sun 6 Dec (W1-06).
"""

from __future__ import annotations

from saakshya.contracts.agent_io import (
    AgentContext,
    AgentError,
    AgentInput,
    AgentOutput,
    Budget,
    LLMCallRecord,
    LLMResult,
)
from saakshya.contracts.codes import (
    CLAIM_CODES,
    FINDING_CODES,
    METRIC_CODES,
    OBJECTION_CODES,
    RULE_CODES,
    CodeKind,
    validate_code,
)
from saakshya.contracts.documents import Document
from saakshya.contracts.enums import (
    AgentName,
    AgentStatus,
    BlockerClass,
    CaseStatus,
    ChannelKind,
    DecisionKind,
    DocType,
    ExtractionSource,
    FactBasis,
    MessageKind,
    MetricStatus,
    ObjectionStatus,
    Role,
    RuleKind,
    Severity,
)
from saakshya.contracts.errors import ERROR_CATALOGUE, ErrorCode, ErrorMeta
from saakshya.contracts.evidence import Evidence, EvidenceKind
from saakshya.contracts.findings import Finding, FindingParamValue
from saakshya.contracts.ids import (
    CaseId,
    DocId,
    EvidenceId,
    FindingId,
    JobId,
    MetricId,
    MsgId,
    ObjectionId,
    ParsedEvId,
    RunId,
    TxnId,
    make_ev_id,
    parse_ev_id,
)
from saakshya.contracts.messages import AgentMessage
from saakshya.contracts.metrics import Metric, MetricUnit
from saakshya.contracts.money import Money, Paise, ParsedAmount, Ratio, UnitAsWritten, format_inr
from saakshya.contracts.objections import Objection
from saakshya.contracts.parsed import (
    BankStatement,
    BureauReport,
    FinancialStatements,
    GstReturn,
    ItrReturn,
    KycPack,
    LoanApplication,
    UdyamRecord,
)
from saakshya.contracts.policy import (
    PolicyBundle,
    PolicyOutcome,
    PolicyParamValue,
    PolicyResult,
    PolicyRule,
)
from saakshya.contracts.ports import (
    AgentFn,
    AgentWriter,
    CaseReader,
    Clock,
    EvidenceResolver,
    FormulaPort,
    LLMPort,
    PolicyEnginePort,
)
from saakshya.contracts.transactions import Transaction

CONTRACT_VERSION = "0.1.0"

__all__ = [
    "CLAIM_CODES",
    "CONTRACT_VERSION",
    "ERROR_CATALOGUE",
    "FINDING_CODES",
    "METRIC_CODES",
    "OBJECTION_CODES",
    "RULE_CODES",
    "AgentContext",
    "AgentError",
    "AgentFn",
    "AgentInput",
    "AgentMessage",
    "AgentName",
    "AgentOutput",
    "AgentStatus",
    "AgentWriter",
    "BankStatement",
    "BlockerClass",
    "Budget",
    "BureauReport",
    "CaseId",
    "CaseReader",
    "CaseStatus",
    "ChannelKind",
    "Clock",
    "CodeKind",
    "DecisionKind",
    "DocId",
    "DocType",
    "Document",
    "ErrorCode",
    "ErrorMeta",
    "Evidence",
    "EvidenceId",
    "EvidenceKind",
    "EvidenceResolver",
    "ExtractionSource",
    "FactBasis",
    "FinancialStatements",
    "Finding",
    "FindingId",
    "FindingParamValue",
    "FormulaPort",
    "GstReturn",
    "ItrReturn",
    "JobId",
    "KycPack",
    "LLMCallRecord",
    "LLMPort",
    "LLMResult",
    "LoanApplication",
    "MessageKind",
    "Metric",
    "MetricId",
    "MetricStatus",
    "MetricUnit",
    "Money",
    "MsgId",
    "Objection",
    "ObjectionId",
    "ObjectionStatus",
    "Paise",
    "ParsedAmount",
    "ParsedEvId",
    "PolicyBundle",
    "PolicyEnginePort",
    "PolicyOutcome",
    "PolicyParamValue",
    "PolicyResult",
    "PolicyRule",
    "Ratio",
    "Role",
    "RuleKind",
    "RunId",
    "Severity",
    "Transaction",
    "TxnId",
    "UdyamRecord",
    "UnitAsWritten",
    "format_inr",
    "make_ev_id",
    "parse_ev_id",
    "validate_code",
]
