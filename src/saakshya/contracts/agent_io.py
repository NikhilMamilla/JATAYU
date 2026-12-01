"""Budget, the agent-input envelope, per-run error representation, and the LLM call record.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

`AgentOutput` and `AgentContext` are NOT implemented in this module yet (see DECISIONS_LOG
2026-12-01): `AgentOutput` needs `Finding`/`Metric`/`Objection`/`AgentMessage`, and `AgentContext`
aggregates `ports.py` Protocols (`CaseReader`, `AgentWriter`, `FormulaPort`, `PolicyEnginePort`)
that need the same types — none of which exist yet in the approved build order (they come later,
in "the rest"). What has no such forward dependency is implemented here now.

`max_wall_s` is `int` seconds, not `float`: test_no_float.py forbids `float` anywhere in this
package, not only in money fields (architecture.md 5.6 is a blanket rule).
"""

from __future__ import annotations

from collections.abc import Mapping

from pydantic import BaseModel, ConfigDict, Field

from saakshya.contracts.enums import AgentName
from saakshya.contracts.ids import CaseId, RunId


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
