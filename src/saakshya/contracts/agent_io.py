"""Budget, the agent I/O envelope, per-run error representation, the LLM call record, and the
per-agent-call context aggregate.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

`max_wall_s` is `int` seconds, not `float`: test_no_float.py forbids `float` anywhere in this
package, not only in money fields (architecture.md 5.6 is a blanket rule).

`AgentContext` is a stdlib `dataclass`, not a pydantic `BaseModel`: it aggregates `Protocol`
instances (ports.py), which are structural/behavioural, not data to validate or serialise — the
same pattern `kernel/finance/_temp_types.py` uses for its own aggregate types. "pydantic and the
standard library only" permits this; `dataclasses` is stdlib.

`AgentFn` lives in `ports.py` (master.md 7.2 #20), not here. The cycle that would otherwise
create (`ports.AgentFn` needs this module's `AgentContext`/`AgentInput`/`AgentOutput`; this
module's `AgentContext` needs `ports`'s Protocols) is broken one-directionally: this module
imports `ports` only under `TYPE_CHECKING` (never needed at runtime, since `AgentContext`'s field
types are never introspected here), so `ports.py` can import this module for real. See
DECISIONS_LOG 2026-12-01.

Complete as of this module: `Budget`, `AgentError`, `LLMCallRecord`, `AgentInput`, `LLMResult`,
`AgentOutput`, `AgentContext` — everything master.md 7.2 #12 names.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from saakshya.contracts.enums import AgentName, AgentStatus
from saakshya.contracts.findings import Finding
from saakshya.contracts.ids import CaseId, RunId
from saakshya.contracts.messages import AgentMessage
from saakshya.contracts.metrics import Metric
from saakshya.contracts.objections import Objection
from saakshya.contracts.risk import RiskAssessment

if TYPE_CHECKING:
    from saakshya.contracts.ports import (
        AgentWriter,
        CaseReader,
        Clock,
        EvidenceResolver,
        FormulaPort,
        IngestionPort,
        LLMPort,
        PolicyEnginePort,
    )


class Budget(BaseModel):
    """A bound on one agent run's resource use. architecture.md 5.7."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    max_tokens: int = Field(ge=0)
    max_llm_calls: int = Field(ge=0)
    max_wall_s: int = Field(ge=0)


class AgentError(BaseModel):
    """One error an agent run reported. master.md 7.2 #12: (code, message, retryable)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    code: str = Field(min_length=1)
    message: str
    retryable: bool


class LLMCallRecord(BaseModel):
    """One LLM call made during an agent run, for cost/replay accounting. No exact field list is
    given anywhere in the architecture or master prompt beyond naming this type; these fields
    are the minimal set the project's own stated goals require (deterministic replay via pinned
    model digests, token/cost accounting) — PROVISIONAL, logged in DECISIONS_LOG 2026-12-01."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    prompt_id: str = Field(min_length=1)
    model_digest: str = Field(min_length=1)
    tokens_in: int = Field(ge=0)
    tokens_out: int = Field(ge=0)
    duration_ms: int = Field(ge=0)


class AgentInput(BaseModel):
    """The orchestrator's call envelope to one agent. architecture.md 5.8 (exact field list)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    case_id: CaseId
    run_id: RunId
    run_no: int = Field(ge=1)
    agent: AgentName
    correlation_id: str = Field(min_length=1)
    policy_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    inputs_ref: Mapping[str, str] = Field(default_factory=dict)
    budget: Budget
    attempt: int = Field(ge=1)


class LLMResult(BaseModel):
    """The result of one `LLMPort.generate_text` call. No field list is given anywhere beyond
    the method's name and return type (master.md 7.2 #20); this is a minimal, PROVISIONAL
    implementation pairing the generated text with its accounting record, logged in
    DECISIONS_LOG 2026-12-01."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    text: str
    call: LLMCallRecord


class AgentOutput(BaseModel):
    """One agent run's complete result. architecture.md 5.8 (exact field list)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    case_id: CaseId
    run_id: RunId
    agent: AgentName
    status: AgentStatus
    findings: tuple[Finding, ...] = ()
    metrics: tuple[Metric, ...] = ()
    objections: tuple[Objection, ...] = ()
    messages: tuple[AgentMessage, ...] = ()
    missing: tuple[str, ...] = ()
    errors: tuple[AgentError, ...] = ()
    llm_calls: tuple[LLMCallRecord, ...] = ()
    duration_ms: int = Field(ge=0)
    risk_assessment: RiskAssessment | None = None

    @model_validator(mode="after")
    def _risk_assessment_only_for_credit_risk(self) -> Self:
        if self.risk_assessment is not None and self.agent != AgentName.CREDIT_RISK:
            raise ValueError("risk_assessment is set only when agent is CREDIT_RISK")
        return self


@dataclass(frozen=True)
class AgentContext:
    """Everything one agent call receives to do its work. master.md 7.2 #12. A stdlib
    `dataclass`, not a pydantic model — see module docstring."""

    case: CaseReader
    out: AgentWriter
    clock: Clock
    budget: Budget
    llm: LLMPort | None
    resolver: EvidenceResolver
    formulas: FormulaPort
    policy: PolicyEnginePort
    ingest: IngestionPort | None = None
    """CCR-001 item 11 (Q9): the orchestrator wires the real ingestion service for Intake only
    and `None` for every other agent, the same pattern as `llm`."""
