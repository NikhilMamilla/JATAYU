"""Protocol ports the orchestrator injects into agents. master.md 7.2 #20.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

The master prompt names these Protocols in prose, without exact method signatures (except
`FormulaPort`, given as `compute(formula_id, inputs) -> Metric`, and `LLMPort`, given as
`generate_text(prompt_id, variables, ev_ids) -> LLMResult` /
`generate_structured(prompt_id, variables, schema_name) -> dict`). Every other method signature
below is this module's own minimal design to match the master's prose description — not an
architecture mandate — logged in DECISIONS_LOG 2026-12-01.

`CaseReader.proposals()` is NOT implemented: `LoanProposal` (proposal.py) does not exist yet in
the approved build order (step 3, after this file). Every other read the master names IS
implemented. See DECISIONS_LOG 2026-12-01 for why this one method is deferred rather than
stubbed with an invented type.

This module imports `agent_io` directly (`LLMResult`, `AgentContext`, `AgentInput`,
`AgentOutput`) — not circular, because `agent_io`'s import of this module is `TYPE_CHECKING`-only
(it only needs these Protocols for static typing of `AgentContext`'s fields, never at runtime).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Protocol

from saakshya.contracts.agent_io import AgentContext, AgentInput, AgentOutput, LLMResult
from saakshya.contracts.documents import Document
from saakshya.contracts.evidence import Evidence
from saakshya.contracts.findings import Finding
from saakshya.contracts.formulas import FormulaRequest, FormulaResult
from saakshya.contracts.ids import CaseId, EvidenceId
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
from saakshya.contracts.policy import PolicyBundle, PolicyResult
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
    transactions, parsed docs, metrics, findings, objections, proposals". Everything except
    `proposals` is implemented (see module docstring)."""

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


class AgentWriter(Protocol):
    """Typed, idempotent write facade. Rejects a record whose `agent` differs from the writer's
    own, and an unknown code. architecture.md 5.7. `write_risk_assessment` (decisions E2) stamps
    `case_id`/`run_no`/`agent` and rejects a `RiskAssessment` whose `agent` is not
    `CREDIT_RISK` — automatic, since `RiskAssessment` itself fixes that field."""

    def write_finding(self, finding: Finding) -> None: ...

    def write_metric(self, metric: Metric) -> None: ...

    def write_objection(self, objection: Objection) -> None: ...

    def write_message(self, message: AgentMessage) -> None: ...

    def write_risk_assessment(self, risk_assessment: RiskAssessment) -> None: ...


class LLMPort(Protocol):
    """The only way an agent calls an LLM. `None` for non-LLM agents (architecture.md 5.7:
    Policy gets no LLM). master.md 7.2 #20 (exact method shapes)."""

    def generate_text(
        self, prompt_id: str, variables: Mapping[str, str], ev_ids: tuple[EvidenceId, ...]
    ) -> LLMResult: ...

    def generate_structured(
        self, prompt_id: str, variables: Mapping[str, str], schema_name: str
    ) -> dict[str, object]: ...


class PolicyEnginePort(Protocol):
    """Evaluates a policy bundle against case facts. master.md 7.2 #20."""

    def evaluate(
        self, bundle: PolicyBundle, facts: Mapping[str, str | int | bool]
    ) -> tuple[PolicyResult, ...]: ...


class FormulaPort(Protocol):
    """Pure numeric formula evaluation. Supersedes the master's `compute(formula_id, inputs) ->
    Metric` (DECISIONS_LOG 2026-12-01) with CCR-003 item 9's typed shape (decisions A9,
    formulas.py): no evidence requirement — the caller cites the evidence of its own inputs in
    its own records."""

    def calc(self, request: FormulaRequest) -> FormulaResult: ...


AgentFn = Callable[[AgentContext, AgentInput], AgentOutput]
"""The shape every agent implementation has. master.md 7.2 #20."""
