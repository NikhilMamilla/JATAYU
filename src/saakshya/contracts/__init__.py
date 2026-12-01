"""L0 contracts: pure Pydantic types, enums, ID builders, error codes, ports (Protocols).

Owner: Nikhil ONLY (everyone else proposes changes through a CCR)
Allowed imports: pydantic and the standard library only
Status: v0.1 IN PROGRESS. v1.0 freeze target Sun 6 Dec (W1-06).
"""

from __future__ import annotations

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
from saakshya.contracts.ids import (
    CaseId,
    DocId,
    EvidenceId,
    JobId,
    ParsedEvId,
    RunId,
    TxnId,
    make_ev_id,
    parse_ev_id,
)
from saakshya.contracts.money import Money, Paise, ParsedAmount, Ratio, UnitAsWritten, format_inr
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
    "AgentName",
    "AgentStatus",
    "BankStatement",
    "BlockerClass",
    "BureauReport",
    "CaseId",
    "CaseStatus",
    "ChannelKind",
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
    "ExtractionSource",
    "FactBasis",
    "FinancialStatements",
    "GstReturn",
    "ItrReturn",
    "JobId",
    "KycPack",
    "LoanApplication",
    "MessageKind",
    "MetricStatus",
    "Money",
    "ObjectionStatus",
    "Paise",
    "ParsedAmount",
    "ParsedEvId",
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
