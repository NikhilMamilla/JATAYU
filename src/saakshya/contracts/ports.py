"""Protocol ports the orchestrator injects into agents. master.md 7.2 #20.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

The master prompt names these Protocols in prose, without exact method signatures (except
`FormulaPort`, given as `compute(formula_id, inputs) -> Metric`). Every other method signature
below is this module's own minimal design to match the master's prose description — not an
architecture mandate — logged in DECISIONS_LOG 2026-12-01. `LLMPort` was replaced in contracts
0.2.4 (CCR-002 item 1): `generate_text(req: LLMRequest) -> LLMResult` /
`generate_structured(req: LLMRequest) -> LLMResult`, never raising for a model failure.

`CaseReader.proposals()`, `.policy_results()`, `.cam_versions()` are implemented (CCR-002
item 12, contracts 0.2.4) — the "deferred" note from earlier versions no longer applies.

This module imports `agent_io` directly (`AgentContext`, `AgentInput`, `AgentOutput`) — not
circular, because `agent_io`'s import of this module is `TYPE_CHECKING`-only (it only needs
these Protocols for static typing of `AgentContext`'s fields, never at runtime).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from datetime import datetime
from enum import StrEnum
from typing import Literal, Protocol, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from saakshya.contracts.agent_io import AgentContext, AgentInput, AgentOutput
from saakshya.contracts.cam import CamVersion
from saakshya.contracts.documents import Document, DocumentProfile
from saakshya.contracts.enums import DocType, Severity
from saakshya.contracts.evidence import Evidence
from saakshya.contracts.findings import Finding
from saakshya.contracts.formulas import FormulaRequest, FormulaResult
from saakshya.contracts.ids import CaseId, DocId, EvidenceId, SessionId, parse_ev_id
from saakshya.contracts.llm import CachedResponse, LLMCallRecord, LLMRequest, LLMResult
from saakshya.contracts.messages import AgentMessage
from saakshya.contracts.metrics import Metric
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
from saakshya.contracts.policy import FactValue, PolicyBundle, PolicyResult, PolicyStage
from saakshya.contracts.proposal import LoanProposal
from saakshya.contracts.risk import RiskAssessment
from saakshya.contracts.transactions import Transaction


class Clock(Protocol):
    """The only source of the current time an agent may read; never `datetime.now()` directly,
    so a run is reproducible. architecture.md 5.7/5.8."""

    def now(self) -> datetime: ...


class EvidenceResolver(Protocol):
    """Read-only evidence lookup, used to verify a citation before a record is written.
    architecture.md 5.5: cross-case or unknown ids are rejected at write and at verify."""

    def exists(self, ev_id: EvidenceId, case_id: CaseId) -> bool: ...

    def get(self, ev_id: EvidenceId, case_id: CaseId) -> Evidence: ...


class CaseReader(Protocol):
    """Read-only view of a case, filtered to the current run. master.md 7.2 #20: "docs, evidence,
    transactions, parsed docs, metrics, findings, objections, proposals". Every method is
    implemented by `store.case_reader.StoreCaseReader` (see module docstring)."""

    def documents(self) -> tuple[Document, ...]: ...

    def transactions(self) -> tuple[Transaction, ...]: ...

    def bank_statements(self) -> tuple[BankStatement, ...]: ...

    def gst_returns(self) -> tuple[GstReturn, ...]: ...

    def itr_returns(self) -> tuple[ItrReturn, ...]: ...

    def financial_statements(self) -> tuple[FinancialStatements, ...]: ...

    def kyc_packs(self) -> tuple[KycPack, ...]: ...

    def udyam_records(self) -> tuple[UdyamRecord, ...]: ...

    def bureau_reports(self) -> tuple[BureauReport, ...]: ...

    def loan_applications(self) -> tuple[LoanApplication, ...]: ...

    def metrics(self) -> tuple[Metric, ...]: ...

    def findings(self) -> tuple[Finding, ...]: ...

    def objections(self) -> tuple[Objection, ...]: ...

    def get_risk_assessment(self, case_id: CaseId, run_no: int) -> RiskAssessment | None: ...

    def policy_results(self) -> tuple[PolicyResult, ...]:
        """CCR-002 item 12. Consumer: CAM Writer, post-CAM Challenger."""
        ...

    def proposals(self) -> tuple[LoanProposal, ...]:
        """CCR-002 item 12. Consumer: CAM Writer, Challenger."""
        ...

    def cam_versions(self) -> tuple[CamVersion, ...]:
        """CCR-002 item 12. Consumer: post-CAM Challenger."""
        ...

    def scan_signals(self) -> tuple[ScanSignal, ...]:
        """CCR-001 item 8.2. Consumers: Fraud, Challenger, CAM prompt builder, UI."""
        ...


class AgentWriter(Protocol):
    """Typed, idempotent write facade. Rejects a record whose `agent` differs from the writer's
    own, and an unknown code. architecture.md 5.7. `write_risk_assessment` (decisions E2) stamps
    `case_id`/`run_no`/`agent` and rejects a `RiskAssessment` whose `agent` is not
    `CREDIT_RISK` — automatic, since `RiskAssessment` itself fixes that field.

    `write_objection` (v0.2.1) rejects an objection whose `raised_by` is not the writer's bound
    agent, the same rule `write_finding`/`write_metric` apply via their own `agent` field.

    `write_policy_results`/`write_proposal`/`write_cam_version` (v0.2.1): added because none of
    `PolicyResult`, `LoanProposal`, `CamVersion` had any write path through this protocol before
    — a real gap, not an oversight (see `agent_writer.py`'s module docstring, 2026-12-02 session).
    Binding rule, enforced by the implementation, not by these types themselves (none of the
    three carries a producer-agent field the way `Finding`/`Metric` do): `write_policy_results`
    only from a writer bound to `POLICY`; `write_proposal` only from `STRUCTURING`;
    `write_cam_version` only from `CAM_WRITER`. `write_policy_results` takes every rule result
    for one evaluation together (`PolicyResult` carries no `case_id`/`run_no` of its own, unlike
    `LoanProposal`/`CamVersion`, which already carry both)."""

    def write_finding(self, finding: Finding) -> None: ...

    def write_metric(self, metric: Metric) -> None: ...

    def write_objection(self, objection: Objection) -> None: ...

    def write_message(self, message: AgentMessage) -> None: ...

    def write_risk_assessment(self, risk_assessment: RiskAssessment) -> None: ...

    def write_policy_results(self, results: tuple[PolicyResult, ...]) -> None: ...

    def write_proposal(self, proposal: LoanProposal) -> None: ...

    def write_cam_version(self, cam_version: CamVersion) -> None: ...


class LLMPort(Protocol):
    """The only way an agent calls an LLM. `None` for non-LLM agents (architecture.md 5.7:
    Policy gets no LLM). CCR-002 item 1 (contracts 0.2.4): never raises for a model failure —
    returns `LLMResult(status=FALLBACK|FAILED, error_code=...)` instead."""

    def generate_text(self, req: LLMRequest) -> LLMResult: ...

    def generate_structured(self, req: LLMRequest) -> LLMResult: ...


class LLMCachePort(Protocol):
    """Cache for LLM responses, keyed by `sha256(model_digest, prompt, schema, options)`
    (`llm/keys.py`, llm-layer-owned): `key` must match `^[0-9a-f]{64}$`, enforced by whichever
    concrete implementation builds the key, not by this Protocol. CCR-002 item 2: the `llm`
    layer may not import `store` directly, so the orchestrator wires this to the real store
    implementation."""

    def get(self, key: str) -> CachedResponse | None: ...

    def put(self, key: str, response: CachedResponse) -> None: ...


class LLMCallLogPort(Protocol):
    """Call-log sink for cost/replay accounting. CCR-002 item 2, same layering reason as
    `LLMCachePort`."""

    def record(self, call: LLMCallRecord) -> None: ...


class PolicyEnginePort(Protocol):
    """Evaluates a policy bundle against case facts. master.md 7.2 #20. CCR-002 item 3
    (contracts 0.2.4): facts may be `None` (UNKNOWN, also used for INCONCLUSIVE metrics,
    decision A12a), ratios cross as `Decimal`, and the caller passes each fact's evidence ids
    and the stage being evaluated."""

    def evaluate(
        self,
        bundle: PolicyBundle,
        facts: Mapping[str, FactValue | None],
        ev_ids: Mapping[str, tuple[EvidenceId, ...]],
        stage: PolicyStage | None,
    ) -> tuple[PolicyResult, ...]: ...


class FormulaPort(Protocol):
    """Pure numeric formula evaluation. Supersedes the master's `compute(formula_id, inputs) ->
    Metric` (DECISIONS_LOG 2026-12-01) with CCR-003 item 9's typed shape (decisions A9,
    formulas.py): no evidence requirement — the caller cites the evidence of its own inputs in
    its own records."""

    def calc(self, request: FormulaRequest) -> FormulaResult: ...


AgentFn = Callable[[AgentContext, AgentInput], AgentOutput]
"""The shape every agent implementation has. master.md 7.2 #20."""

_SHA256_HEX = r"^[0-9a-f]{64}$"


class UploadSession(BaseModel):
    """One in-progress chunked upload. CCR-001 item 3. Producer: `api/routers/uploads.py`.
    Consumer: the same router, the web upload screen."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    session_id: SessionId
    case_id: CaseId
    slot: DocType
    expected_size_bytes: int = Field(ge=1)
    chunk_size_bytes: int = Field(ge=1)
    chunk_count: int = Field(ge=1)
    chunks_received: tuple[int, ...] = ()
    expected_sha256: str = Field(pattern=_SHA256_HEX)
    created_at: datetime
    expires_at: datetime
    state: Literal["OPEN", "ASSEMBLED", "VERIFIED", "REJECTED", "EXPIRED"]

    @model_validator(mode="after")
    def _chunk_count_matches_expected_size(self) -> Self:
        expected = math.ceil(self.expected_size_bytes / self.chunk_size_bytes)
        if self.chunk_count != expected:
            raise ValueError(
                f"chunk_count {self.chunk_count} does not match "
                f"ceil(expected_size_bytes / chunk_size_bytes) = {expected}"
            )
        return self

    @model_validator(mode="after")
    def _chunks_received_sorted_unique_in_range(self) -> Self:
        if list(self.chunks_received) != sorted(set(self.chunks_received)):
            raise ValueError("chunks_received must be sorted and unique")
        if any(not (0 <= i < self.chunk_count) for i in self.chunks_received):
            raise ValueError(f"every chunks_received index must be in 0..{self.chunk_count - 1}")
        return self


class UploadChunkAck(BaseModel):
    """Acknowledgement for one uploaded chunk. CCR-001 item 3."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    session_id: str
    index: int = Field(ge=0)
    chunk_sha256: str = Field(pattern=_SHA256_HEX)
    accepted: bool
    error_code: str | None = None


class ScanSignalKind(StrEnum):
    """CCR-001 item 8.2."""

    HIDDEN_TEXT_WHITE = "HIDDEN_TEXT_WHITE"
    HIDDEN_TEXT_TINY = "HIDDEN_TEXT_TINY"
    HIDDEN_TEXT_OFFPAGE = "HIDDEN_TEXT_OFFPAGE"
    HIDDEN_TEXT_COVERED = "HIDDEN_TEXT_COVERED"
    HIDDEN_TEXT_INVISIBLE_MODE = "HIDDEN_TEXT_INVISIBLE_MODE"
    INJECTION_PHRASE = "INJECTION_PHRASE"
    METADATA_ANOMALY = "METADATA_ANOMALY"
    MULTIPLE_REVISIONS = "MULTIPLE_REVISIONS"
    EMBEDDED_FILE = "EMBEDDED_FILE"
    JAVASCRIPT_ACTION = "JAVASCRIPT_ACTION"
    ZERO_WIDTH_OR_HOMOGLYPH = "ZERO_WIDTH_OR_HOMOGLYPH"
    EDITOR_PRODUCER = "EDITOR_PRODUCER"


class ScanSignal(BaseModel):
    """One detected signal, persisted by ingestion. CCR-001 item 8.2. `ev_id` is kind S; basis is
    always RISK_INDICATOR; it is a signal, not an accusation. Producer: ingestion. Consumer:
    Intake (writes the HIDDEN_TEXT/TAMPER_METADATA/ACTIVE_CONTENT/INJECTION_PHRASE findings),
    Fraud (consumes, never re-raises the same code)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    ev_id: EvidenceId
    doc_id: DocId
    signal_kind: ScanSignalKind
    page: int = Field(ge=0)
    bbox_cpt: tuple[int, int, int, int] | None = None
    severity: Severity
    detector_id: str = Field(min_length=1)
    detail: str = Field(max_length=200, json_schema_extra={"x-untrusted": True})
    affected_ev_ids: tuple[EvidenceId, ...] = ()

    @model_validator(mode="after")
    def _ev_id_kind_is_s(self) -> Self:
        if parse_ev_id(self.ev_id).kind != "S":
            raise ValueError("ScanSignal.ev_id must be kind S")
        return self


class IngestionIssue(BaseModel):
    """One ingestion-quality problem Intake turns into a `Finding`. CCR-001 item 11."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    doc_id: DocId
    code: str = Field(min_length=1)
    params: dict[str, str | int | bool] = Field(default_factory=dict)
    ev_ids: tuple[EvidenceId, ...] = ()


class IngestionReport(BaseModel):
    """Result of running one case's documents through ingestion. CCR-001 item 11."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    case_id: CaseId
    run_no: int = Field(ge=1)
    documents: tuple[DocumentProfile, ...] = ()
    signals: tuple[ScanSignal, ...] = ()
    quality: tuple[IngestionIssue, ...] = ()


class OriginalFileStore(Protocol):
    """Immutable, content-addressed storage for an uploaded file's original bytes. CCR-001
    item 11. Never takes or returns a filename or path."""

    def put_original(self, case_id: CaseId, data: bytes) -> str:
        """Returns the lowercase sha256 key; idempotent (same bytes -> same key, no rewrite)."""
        ...

    def get_original(self, case_id: CaseId, sha256: str) -> bytes:
        """Raises `KeyError` if absent."""
        ...


class IngestionWriter(Protocol):
    """Typed write facade for ingestion, bound to one `(case_id, run_no)`. Every method is an
    idempotent upsert, all-or-nothing per call. CCR-001 item 11."""

    def write_profile(self, profile: DocumentProfile) -> None:
        """Key: (doc_id, run_no)."""
        ...

    def write_evidence(self, items: tuple[Evidence, ...]) -> None:
        """Key: (case_id, ev_id)."""
        ...

    def write_bank_statement(self, stmt: BankStatement) -> None:
        """Key: (case_id, statement_id, run_no)."""
        ...

    def write_parsed(
        self,
        doc: GstReturn
        | ItrReturn
        | FinancialStatements
        | KycPack
        | UdyamRecord
        | BureauReport
        | LoanApplication,
    ) -> None:
        """Key: (case_id, doc_ev_id or doc_id, run_no)."""
        ...

    def write_scan_signals(self, signals: tuple[ScanSignal, ...]) -> None:
        """Key: (case_id, ev_id)."""
        ...

    def mark_document_done(self, doc_id: DocId, status: str) -> None:
        """Checkpoint, written LAST, after all rows (replay rule)."""
        ...


class IngestionPort(Protocol):
    """How the Intake agent reaches ingestion (CCR-001 item 11, Q9): `AgentContext.ingest:
    IngestionPort | None`, the orchestrator wires the real service for Intake only and `None`
    for every other agent, the same pattern as `llm`."""

    def ingest_case(self, case_id: CaseId, run_no: int) -> IngestionReport:
        """Runs every document's pipeline in a limited child process; skips documents already
        marked done for this run."""
        ...
