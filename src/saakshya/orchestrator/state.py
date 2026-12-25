"""The LangGraph state for one run (W1-09 walking skeleton).

Owner: Nikhil. Allowed imports: contracts, store, llm, kernel, ingestion, agents.

`GraphState` is orchestrator-internal engine state, not a shared contract type: routing reads
only its typed fields (`failed_agent`, each node's `AgentStatus` value) and never a document's
free text. `contracts.state.CaseState` (master.md 7.2 #18) is the contract-level snapshot a run
is reported as; `run_once` (`graph.py`) builds one from the final `GraphState` and returns it.
No float anywhere in either type.
"""

from __future__ import annotations

from typing import TypedDict

from saakshya.contracts.agent_io import AgentError
from saakshya.contracts.ids import CaseId, RunId
from saakshya.orchestrator.loop import Challenge, Recheck


class AgentStepResult(TypedDict):
    """One node's outcome, as much as routing and reporting need — never the agent's own
    findings/metrics/objections (those are already persisted by the agent's own writes)."""

    status: str  # AgentStatus value
    missing: tuple[str, ...]
    errors: tuple[AgentError, ...]


class GraphState(TypedDict, total=False):
    """LangGraph's state dict for one run. Every node reads/returns a partial update of this;
    LangGraph merges updates into the running state (no custom reducers needed: each key is
    either set once or fully replaced)."""

    case_id: CaseId
    run_id: RunId
    run_no: int
    policy_hash: str
    agent_status: dict[str, AgentStepResult]
    failed_agent: str | None
    reroutes: int
    """Fraud re-routes done so far (each is one Cash-Flow recheck then one Fraud run)."""
    recheck: Recheck | None
    """Fraud's latest REQUEST_RECHECK from its last run, or None."""
    challenger_rounds: int
    """Challenger runs so far."""
    challenge: Challenge | None
    """The Challenger's latest objection to an answering agent, or None."""
    row_doubt: dict[str, str]
    """What Cash-Flow is told about the rows Intake named (``loop.row_doubt_refs``), or empty."""
    pending_recheck: tuple[str, ...]
    """Fraud's request left unanswered because the re-route limit was reached."""
    pending_challenge: tuple[str, ...]
    """The Challenger's objection left unanswered because the round limit was reached."""
    terminal_node: str
