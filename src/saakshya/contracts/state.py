"""CaseState: the orchestrator's graph state. master.md 7.2 #18.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

Ids and counters only, never big blobs — all data is read from the store by id. `current_node`
is a plain `str`, not `AgentName`: orchestrator-only nodes (e.g. `human_review`, `finalize`) are
not agents. `errors` is `tuple[AgentError, ...]` ("summaries" in the master's prose); the master
lists `policy_hash` without a `?`, so it is required here too, though in practice an early-run
state (before the Policy node has executed) will not yet have one — flagged in DECISIONS_LOG
2026-12-01 as friction for whoever builds the orchestrator (W1-09), not silently resolved here.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from saakshya.contracts.agent_io import AgentError
from saakshya.contracts.enums import AgentName, CaseStatus
from saakshya.contracts.ids import CaseId, MsgId, RunId


class CaseState(BaseModel):
    """The LangGraph state for one case run. Producer/consumer: the orchestrator only."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    case_id: CaseId
    run_id: RunId
    run_no: int = Field(ge=1)
    status: CaseStatus
    current_node: str = Field(min_length=1)
    reroute_counts: dict[AgentName, int] = Field(default_factory=dict)
    challenger_rounds: int = Field(ge=0)
    policy_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    errors: tuple[AgentError, ...] = ()
    pending_messages: tuple[MsgId, ...] = ()
