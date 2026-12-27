"""The orchestrator's graph: the W1-09 walking skeleton (ADR 0003/D9: LangGraph kept).

Owner: Nikhil. Allowed imports: contracts, store, llm, kernel, ingestion, agents.

Nodes run in the order architecture.md section 6/7 gives for the agents (Intake, Cash-Flow,
Fraud, Credit-Risk, Policy pass 1, Structuring, Policy pass 2, Challenger, CAM Writer), each wrapped by `guarded.py`
so an exception never kills the run. Routing after each node reads only `GraphState`'s typed
fields (`failed_agent`) — never an agent's free text. A `FAILED` node short-circuits straight to
`fail_run` (the HARD `AGENT_FAILED` objection, architecture.md line 167); every other outcome
(`OK`/`FALLBACK`/`INCONCLUSIVE`) continues to the next node. The graph never creates a ledger
draft and never calls `finalize_decision` — it stops at `reach_human_gate` (`AWAITING_APPROVAL`)
and returns.

No checkpointer is wired here: this build's test list (W1-09 brief) has no mid-graph pause and
resume across a crash — only across the JOB queue, which already requeues from the top on a
crash (jobs.sweep_abandoned, idempotent writes make replaying safe, D9 condition 2). Wiring a
real `SqliteSaver` for a future interrupt()-based human loop (ADR 0003's still-open items) is
explicitly deferred, not fabricated as done — see `STATUS.md`.
"""

from __future__ import annotations

import hashlib
import itertools
import sqlite3
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, cast

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from saakshya.agents.challenger.agent import make_run as make_challenger_run
from saakshya.agents.credit_risk import agent as credit_risk_agent
from saakshya.agents.credit_risk.agent import SCORECARD_V1_HASH
from saakshya.agents.credit_risk.agent import make_run_from_text as make_credit_risk_run_from_text
from saakshya.agents.policy.agent import make_run as make_policy_run
from saakshya.agents.structuring.agent import make_run as make_structuring_run
from saakshya.agents.structuring.planner import plan as structuring_plan
from saakshya.contracts.agent_io import AgentContext, AgentInput, Budget
from saakshya.contracts.enums import AgentName, AgentStatus
from saakshya.contracts.ports import AgentFn, Clock, IngestionPort, LLMPort
from saakshya.contracts.state import CaseState
from saakshya.kernel.finance.registry import KernelFormulaPort
from saakshya.kernel.policy import PolicyBundle
from saakshya.kernel.policy.contract_adapter import KernelPolicyEngine
from saakshya.kernel.policy.schema import PolicyStage
from saakshya.kernel.scoring import ScorecardHashMismatch, ScorecardInvalid
from saakshya.orchestrator import guarded, loop, registry, scorecard_wiring
from saakshya.orchestrator.ports_stub import NotWiredPolicyEnginePort
from saakshya.orchestrator.state import GraphState
from saakshya.store import lifecycle
from saakshya.store.agent_writer import StoreAgentWriter
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.repos import cases
from saakshya.store.repos.evidence import StoreEvidenceResolver


@dataclass(frozen=True, slots=True)
class Node:
    """One agent step. ``stage`` is set only for the two Policy nodes: the graph passes it in
    (``inputs_ref["stage"]``), the Policy agent never infers it from the store (decision 47 d)."""

    name: str
    agent: AgentName
    stage: PolicyStage | None = None


NODES: tuple[Node, ...] = (
    Node("intake", AgentName.INTAKE),
    Node("cash_flow", AgentName.CASH_FLOW),
    Node("fraud", AgentName.FRAUD),
    Node("credit_risk", AgentName.CREDIT_RISK),
    Node("policy_pass1", AgentName.POLICY, PolicyStage.PRE_STRUCTURING),
    Node("structuring", AgentName.STRUCTURING),
    Node("policy_pass2", AgentName.POLICY, PolicyStage.PROPOSAL),
    Node("challenger", AgentName.CHALLENGER),
    Node("cam_writer", AgentName.CAM_WRITER),
)
"""architecture.md section 6/7's agent order with Policy twice (decision 47 a2): pass 1 before
Structuring, pass 2 after it. The non-agent steps (claim builder, ledger draft, officer decision)
are not graph nodes in this build."""

RECHECK_NODE = Node("cash_flow_recheck", AgentName.CASH_FLOW)
"""Cash-Flow run again on Fraud's REQUEST_RECHECK (decision 47 c); it is followed by Fraud."""
RECURSION_LIMIT = 60
"""`config/app.yaml` `graph.recursion_limit`. The worst case (every limit reached) is 21 steps."""
NODE_FRAUD = "fraud"
NODE_CHALLENGER = "challenger"
NODE_CAM_WRITER = "cam_writer"
ANSWER_NODE: dict[AgentName, str] = {
    AgentName.CASH_FLOW: "cash_flow",
    AgentName.FRAUD: NODE_FRAUD,
    AgentName.CREDIT_RISK: "credit_risk",
    AgentName.POLICY: "policy_pass1",
    AgentName.STRUCTURING: "structuring",
}
"""Where the run goes back to when the Challenger objects to an agent: the first node of that
agent, and every node after it runs again (decision 47 a2: a re-route re-runs Credit Risk,
Policy and Structuring)."""
NODE_RUN_FAILED = "run_failed"
NODE_HUMAN_GATE = "human_gate"
NODE_NEEDS_DOCS = "needs_docs"
MISSING_DOCUMENT_CODES: frozenset[str] = frozenset({"APPLICANT_BANK_STATEMENT"})
"""The codes in Intake's `missing` that mean a REQUIRED document type is not there (R-HK-07;
ingestion.md: if a required document type is missing, the case goes to `NEEDS_DOCS`). Codes,
never text. Other gaps (`DOCUMENT_NOT_READ:<id>`, `INGESTION_NOT_WIRED`, `UNHANDLED_ISSUE:...`)
stay visible to the officer and do not stop the run."""
NO_LOAN_APPLICATION = "MISSING_SOURCE:LOAN_APPLICATION"
"""Structuring's code for a case with no loan application it can read. Such a run leaves no loan and no memo,
so at the human gate an officer could neither approve, reject nor send back. It ends at `NEEDS_DOCS`
instead, where the paper can be added and the analysis started again."""

_DEFAULT_AGENT_TIMEOUT_S = 30
"""Fallback when `config/app.yaml`'s `agents_timeout_s` has no entry for an agent (it is
missing `challenger` as of this session — a real gap, not invented away)."""

PROVISIONAL_POLICY_HASH = hashlib.sha256(b"saakshya-no-policy-bundle-yet-v0").hexdigest()
"""Placeholder for `AgentInput.policy_hash`/`CaseState.policy_hash` (both required, no `?`,
DECISIONS_LOG 2026-12-01 entry 25) until Saket's `kernel/policy` + `config/policy/` exist to
pin a real bundle hash. The `runs.policy_hash` DB column stores exactly this value for now
(`lifecycle.begin_run`) — never confused with a real pinned policy, and trivially replaced by
whatever the real Policy node computes once it exists, with no other code changing."""


LlmFor = Callable[[AgentName], LLMPort]
"""W3-SK-04: a function from an agent to the `LLMPort` for ONE call of that agent (a fresh
budgeted port each time). Only the Challenger is ever asked, and only when `challenger_critique`
is also on. Nothing in the product path passes one (the worker does not), so every `ctx.llm` is
None unless a caller wires a client in: a fake in tests, an engine only at a composition root."""


def _critique_on(llm_for: LlmFor | None, challenger_critique: bool) -> bool:
    """The model path needs BOTH a way to get a port and the switch; either alone is off."""
    return llm_for is not None and challenger_critique


def _resolve(
    agent: AgentName,
    policy_bundle: PolicyBundle | None,
    agents: Mapping[AgentName, AgentFn] | None,
    critique: bool = False,
) -> AgentFn:
    """A caller's override first (scripted agents in tests), then the real Policy, Challenger and
    Structuring factories when a bundle is wired, then the registry. For Credit Risk the registry is still asked first (so a
    hook on `registry.resolve`, such as the kill-9 tests' kill point, still fires); only its
    default `run` is swapped for the agent with the pinned scorecard (decision j)."""
    if agents is not None and agent in agents:
        return agents[agent]
    if agent == AgentName.POLICY and policy_bundle is not None:
        return make_policy_run(policy_bundle)
    if agent == AgentName.CHALLENGER and policy_bundle is not None:
        # The checklist needs the bundle (limits, near-limit share). Its agent statuses come from
        # `_inputs_ref`, so the checklist never reports AGENT_STATUS_SOURCE as missing.
        if critique:  # the call is unchanged when the model path is off (the default)
            return make_challenger_run(policy_bundle, critique=True)
        return make_challenger_run(policy_bundle)
    if agent == AgentName.STRUCTURING and policy_bundle is not None:
        return make_structuring_run(policy_bundle, structuring_plan)
    resolved = registry.resolve(agent)
    if agent == AgentName.CREDIT_RISK and resolved is credit_risk_agent.run:
        return _credit_risk_run()
    return resolved


def _inputs_ref(node: Node, state: GraphState) -> dict[str, str]:
    """What the graph tells an agent beyond the case: the Policy stage, the Challenger's round and the
    other agents' statuses, the recheck, or the message the agent has to answer."""
    if node.stage is not None:
        return {loop.STAGE_KEY: node.stage.value}
    if node.name == NODE_CHALLENGER:
        statuses = {
            AgentName(agent): AgentStatus(result["status"])
            for agent, result in state.get("agent_status", {}).items()
            if agent != AgentName.CHALLENGER.value  # it does not grade itself in a second round
        }
        return {
            loop.AGENT_STATUSES_KEY: loop.agent_statuses_ref(statuses),
            loop.CHALLENGER_ROUND_KEY: str(state.get("challenger_rounds", 0) + 1),
        }
    if node.agent == AgentName.STRUCTURING:
        challenge = state.get("challenge")
        if challenge is not None and challenge.target == AgentName.STRUCTURING:
            return {loop.CHALLENGE_MESSAGE_ID_KEY: challenge.msg_id}
        return {}
    if node.name == RECHECK_NODE.name:
        recheck = state.get("recheck")
        assert recheck is not None  # only reached through the "recheck" routing branch
        return {**loop.recheck_refs(recheck), **state.get("row_doubt", {})}
    if node.agent == AgentName.CASH_FLOW:
        return dict(state.get("row_doubt", {}))
    return {}


def _node_timeout_s(agent: AgentName, agents_timeout_s: dict[str, int]) -> int:
    return agents_timeout_s.get(agent.value, _DEFAULT_AGENT_TIMEOUT_S)


def _credit_risk_run() -> AgentFn:
    """The Credit-Risk agent with the pinned scorecard (decision j, DECISIONS_LOG 47; registered
    by its owner, Rishith, decision D-8). `start_and_run` already refused to start on a bad
    scorecard; if the file still cannot be loaded here, the agent fails closed (FAILED,
    `SCORECARD_INVALID`, nothing written) instead of the node raising."""
    try:
        active = scorecard_wiring.load_scorecard()
    except (ScorecardInvalid, ScorecardHashMismatch):
        return make_credit_risk_run_from_text("", pinned_hash=SCORECARD_V1_HASH)
    return make_credit_risk_run_from_text(active.text, pinned_hash=SCORECARD_V1_HASH)


def _port_for(agent: AgentName, llm_for: LlmFor | None) -> LLMPort | None:
    """The port for one call, or None if the factory fails: a model that cannot be had is the same
    as no model (the checklist stands alone), never a failed node."""
    if llm_for is None:
        return None
    try:
        return llm_for(agent)
    except Exception:
        return None


def _make_agent_node(
    node: Node,
    conn: sqlite3.Connection,
    clock: Clock,
    *,
    case_id: str,
    run_no: int,
    policy_hash: str,
    correlation_id: str,
    agents_timeout_s: dict[str, int],
    policy_bundle: PolicyBundle | None = None,
    agents: Mapping[AgentName, AgentFn] | None = None,
    ingest: IngestionPort | None = None,
    llm_for: LlmFor | None = None,
    challenger_critique: bool = False,
) -> Callable[[GraphState], dict[str, Any]]:
    agent = node.agent
    model_on = agent == AgentName.CHALLENGER and _critique_on(llm_for, challenger_critique)

    def _node(state: GraphState) -> dict[str, Any]:
        resolver = StoreEvidenceResolver(conn)
        writer = StoreAgentWriter(
            conn, clock, resolver, case_id=case_id, run_no=run_no, agent=agent
        )
        reader = StoreCaseReader(conn, case_id=case_id, run_no=run_no)
        ctx = AgentContext(
            case=reader,
            out=writer,
            clock=clock,
            budget=Budget(
                max_tokens=0, max_llm_calls=0, max_wall_s=_node_timeout_s(agent, agents_timeout_s)
            ),
            llm=_port_for(agent, llm_for) if model_on else None,
            resolver=resolver,
            formulas=KernelFormulaPort(),
            policy=KernelPolicyEngine(policy_bundle)
            if policy_bundle is not None
            else NotWiredPolicyEnginePort(),
            # Intake only (CCR-001 item 11, Q9): no other agent may reach ingestion
            ingest=ingest if agent == AgentName.INTAKE else None,
        )
        inp = AgentInput(
            case_id=case_id,
            run_id=state["run_id"],
            run_no=run_no,
            agent=agent,
            correlation_id=correlation_id,
            policy_hash=policy_hash,
            inputs_ref=_inputs_ref(node, state),
            budget=ctx.budget,
            attempt=1,
        )
        agent_fn = _resolve(agent, policy_bundle, agents, critique=model_on)
        output = guarded.call_agent(agent_fn, ctx, inp)
        agent_status = dict(state.get("agent_status", {}))
        agent_status[agent.value] = {
            "status": output.status.value,
            "missing": output.missing,
            "errors": output.errors,
        }
        update: dict[str, Any] = {"agent_status": agent_status}
        if output.status == AgentStatus.FAILED:
            update["failed_agent"] = agent.value
        if agent == AgentName.INTAKE:
            update["row_doubt"] = loop.row_doubt_refs(output.messages)
        reroutes = state.get("reroutes", 0)
        if node.name == RECHECK_NODE.name:
            update["reroutes"] = reroutes + 1
        elif node.name == NODE_FRAUD:
            recheck = loop.pick_recheck(output.messages)
            update["recheck"] = recheck
            # A request past the limit is not answered: it stays visible as pending. Re-routes
            # never reset, so a later Fraud run that sends nothing must not clear it.
            pending = state.get("pending_recheck", ())
            if (
                recheck is not None
                and not loop.may_reroute(reroutes)
                and recheck.msg_id not in pending
            ):
                pending = (*pending, recheck.msg_id)
            update["pending_recheck"] = pending
        elif node.name == NODE_CHALLENGER:
            rounds = state.get("challenger_rounds", 0) + 1
            challenge = loop.pick_challenge(output.messages)
            update["challenger_rounds"] = rounds
            update["challenge"] = challenge
            # No Challenger run follows the round limit, so this cannot overwrite a pending id.
            update["pending_challenge"] = (
                (challenge.msg_id,)
                if challenge is not None and not loop.may_run_challenger_again(rounds)
                else ()
            )
        return update

    return _node


def _run_failed_node(
    conn: sqlite3.Connection, clock: Clock, *, case_id: str, run_no: int, correlation_id: str
) -> Callable[[GraphState], dict[str, Any]]:
    def _node(state: GraphState) -> dict[str, Any]:
        failed = state["failed_agent"]
        assert failed is not None  # only reached via the "failed" routing branch
        lifecycle.fail_run(
            conn, clock, case_id, run_no, failed_agent=AgentName(failed), request_id=correlation_id
        )
        return {"terminal_node": NODE_RUN_FAILED}

    return _node


def _human_gate_node(
    conn: sqlite3.Connection, clock: Clock, *, case_id: str, run_no: int, correlation_id: str
) -> Callable[[GraphState], dict[str, Any]]:
    def _node(state: GraphState) -> dict[str, Any]:
        structuring = state.get("agent_status", {}).get(AgentName.STRUCTURING.value)
        if structuring is not None and NO_LOAN_APPLICATION in structuring["missing"]:
            lifecycle.stop_for_documents(conn, clock, case_id, run_no, request_id=correlation_id)
            return {"terminal_node": NODE_NEEDS_DOCS}
        lifecycle.reach_human_gate(conn, clock, case_id, run_no, request_id=correlation_id)
        return {"terminal_node": NODE_HUMAN_GATE}

    return _node


def _needs_docs_node(
    conn: sqlite3.Connection, clock: Clock, *, case_id: str, run_no: int, correlation_id: str
) -> Callable[[GraphState], dict[str, Any]]:
    def _node(state: GraphState) -> dict[str, Any]:
        del state
        lifecycle.stop_for_documents(conn, clock, case_id, run_no, request_id=correlation_id)
        return {"terminal_node": NODE_NEEDS_DOCS}

    return _node


def _route_after_intake(next_node: str) -> Callable[[GraphState], str]:
    """Typed state only: a failure first (a failed run's `missing` never routes), then a missing
    required document type, else the next agent."""

    def _route(state: GraphState) -> str:
        if state.get("failed_agent"):
            return NODE_RUN_FAILED
        intake = state.get("agent_status", {}).get(AgentName.INTAKE.value)
        if intake is not None and MISSING_DOCUMENT_CODES.intersection(intake["missing"]):
            return NODE_NEEDS_DOCS
        return next_node

    return _route


def _route_after_fraud(next_node: str) -> Callable[[GraphState], str]:
    """Typed state only: a failure, else a pending recheck while re-routes are left."""

    def _route(state: GraphState) -> str:
        if state.get("failed_agent"):
            return NODE_RUN_FAILED
        if state.get("recheck") is not None and loop.may_reroute(state.get("reroutes", 0)):
            return RECHECK_NODE.name
        return next_node

    return _route


def _route_after_challenger(next_node: str) -> Callable[[GraphState], str]:
    """Typed state only: a failure, else the answering agent while Challenger rounds are left."""

    def _route(state: GraphState) -> str:
        if state.get("failed_agent"):
            return NODE_RUN_FAILED
        challenge = state.get("challenge")
        if challenge is not None and loop.may_run_challenger_again(
            state.get("challenger_rounds", 0)
        ):
            return ANSWER_NODE[challenge.target]
        return next_node

    return _route


def _route_after(next_node: str) -> Callable[[GraphState], str]:
    def _route(state: GraphState) -> str:
        return NODE_RUN_FAILED if state.get("failed_agent") else next_node

    return _route


def build_graph(
    conn: sqlite3.Connection,
    clock: Clock,
    *,
    case_id: str,
    run_no: int,
    policy_hash: str,
    correlation_id: str,
    agents_timeout_s: dict[str, int] | None = None,
    policy_bundle: PolicyBundle | None = None,
    agents: Mapping[AgentName, AgentFn] | None = None,
    ingest: IngestionPort | None = None,
    llm_for: LlmFor | None = None,
    challenger_critique: bool = False,
) -> CompiledStateGraph[GraphState, None, GraphState, GraphState]:
    """Compile one graph for this `(case_id, run_no)`. Cheap to call per run: nodes close over
    the real connection/clock, never over mutable module state."""
    timeouts = agents_timeout_s or {}
    builder = StateGraph(GraphState)
    for node in (*NODES, RECHECK_NODE):
        builder.add_node(
            node.name,
            _make_agent_node(
                node,
                conn,
                clock,
                case_id=case_id,
                run_no=run_no,
                policy_hash=policy_hash,
                correlation_id=correlation_id,
                agents_timeout_s=timeouts,
                policy_bundle=policy_bundle,
                agents=agents,
                ingest=ingest,
                llm_for=llm_for,
                challenger_critique=challenger_critique,
            ),
        )  # type: ignore[call-overload]  # langgraph's add_node overloads don't match a plain Callable cleanly
    builder.add_node(
        NODE_RUN_FAILED,
        _run_failed_node(
            conn, clock, case_id=case_id, run_no=run_no, correlation_id=correlation_id
        ),
    )  # type: ignore[call-overload]
    builder.add_node(
        NODE_HUMAN_GATE,
        _human_gate_node(
            conn, clock, case_id=case_id, run_no=run_no, correlation_id=correlation_id
        ),
    )  # type: ignore[call-overload]

    builder.add_node(
        NODE_NEEDS_DOCS,
        _needs_docs_node(
            conn, clock, case_id=case_id, run_no=run_no, correlation_id=correlation_id
        ),
    )  # type: ignore[call-overload]

    builder.add_edge(START, NODES[0].name)
    for current, nxt in itertools.pairwise(NODES):
        if current.agent == AgentName.INTAKE:
            builder.add_conditional_edges(
                current.name,
                _route_after_intake(nxt.name),
                {
                    nxt.name: nxt.name,
                    NODE_NEEDS_DOCS: NODE_NEEDS_DOCS,
                    NODE_RUN_FAILED: NODE_RUN_FAILED,
                },
            )
            continue
        if current.name == NODE_FRAUD:
            builder.add_conditional_edges(
                current.name,
                _route_after_fraud(nxt.name),
                {
                    nxt.name: nxt.name,
                    RECHECK_NODE.name: RECHECK_NODE.name,
                    NODE_RUN_FAILED: NODE_RUN_FAILED,
                },
            )
            continue
        if current.name == NODE_CHALLENGER:
            builder.add_conditional_edges(
                current.name,
                _route_after_challenger(nxt.name),
                {
                    nxt.name: nxt.name,
                    NODE_RUN_FAILED: NODE_RUN_FAILED,
                    **{name: name for name in ANSWER_NODE.values()},
                },
            )
            continue
        builder.add_conditional_edges(
            current.name,
            _route_after(nxt.name),
            {nxt.name: nxt.name, NODE_RUN_FAILED: NODE_RUN_FAILED},
        )
    builder.add_conditional_edges(
        RECHECK_NODE.name,
        _route_after(NODE_FRAUD),
        {NODE_FRAUD: NODE_FRAUD, NODE_RUN_FAILED: NODE_RUN_FAILED},
    )
    builder.add_conditional_edges(
        NODES[-1].name,
        _route_after(NODE_HUMAN_GATE),
        {NODE_HUMAN_GATE: NODE_HUMAN_GATE, NODE_RUN_FAILED: NODE_RUN_FAILED},
    )
    builder.add_edge(NODE_RUN_FAILED, END)
    builder.add_edge(NODE_HUMAN_GATE, END)
    builder.add_edge(NODE_NEEDS_DOCS, END)
    return builder.compile()


def run_once(
    conn: sqlite3.Connection,
    clock: Clock,
    *,
    case_id: str,
    run_no: int,
    run_id: str,
    correlation_id: str,
    agents_timeout_s: dict[str, int] | None = None,
    policy_bundle: PolicyBundle | None = None,
    agents: Mapping[AgentName, AgentFn] | None = None,
    ingest: IngestionPort | None = None,
    llm_for: LlmFor | None = None,
    challenger_critique: bool = False,
) -> CaseState:
    """Pin the run's policy hash, run the compiled graph to completion, and return the final
    `CaseState` snapshot. Never calls `finalize_decision`; never creates a ledger draft.

    The hash is the bundle's, pinned write-once on the first call for this run. A requeued run
    keeps its pinned hash, so every agent sees the hash the run was pinned to; if the worker now
    holds a different bundle, the Policy agent fails with `POLICY_HASH_MISMATCH` and the run ends
    in `AGENT_FAILED` (failure mode 5) rather than evaluating against the wrong policy. Without
    a bundle the run is pinned to `PROVISIONAL_POLICY_HASH` (no real Policy agent).

    `llm_for` and `challenger_critique` (W3-SK-04) are the only way a model reaches an agent: both
    default off, only the Challenger is ever given a port, and the worker passes neither, so
    `ctx.llm` is None everywhere in the product path."""
    run = cases.get_run(conn, case_id, run_no)
    policy_hash = (
        run.policy_hash
        if run is not None and run.policy_hash is not None
        else (policy_bundle.policy_hash if policy_bundle is not None else PROVISIONAL_POLICY_HASH)
    )
    lifecycle.begin_run(
        conn, clock, case_id, run_no, policy_hash=policy_hash, request_id=correlation_id
    )
    graph = build_graph(
        conn,
        clock,
        case_id=case_id,
        run_no=run_no,
        policy_hash=policy_hash,
        correlation_id=correlation_id,
        agents_timeout_s=agents_timeout_s,
        policy_bundle=policy_bundle,
        agents=agents,
        ingest=ingest,
        llm_for=llm_for,
        challenger_critique=challenger_critique,
    )
    initial: GraphState = {
        "case_id": case_id,
        "run_id": run_id,
        "run_no": run_no,
        "policy_hash": policy_hash,
        "agent_status": {},
        "failed_agent": None,
        "reroutes": 0,
        "recheck": None,
        "challenger_rounds": 0,
        "challenge": None,
        "row_doubt": {},
        "pending_recheck": (),
        "pending_challenge": (),
    }
    final = cast(GraphState, graph.invoke(initial, {"recursion_limit": RECURSION_LIMIT}))
    case = lifecycle.get_status(conn, case_id)
    assert case is not None
    errors = tuple(
        error for result in final.get("agent_status", {}).values() for error in result["errors"]
    )
    return CaseState(
        case_id=case_id,
        run_id=run_id,
        run_no=run_no,
        status=case.status,
        current_node=final.get("terminal_node", NODES[0].name),
        reroute_counts={AgentName.FRAUD: final["reroutes"]} if final.get("reroutes") else {},
        challenger_rounds=final.get("challenger_rounds", 0),
        pending_messages=(
            *final.get("pending_recheck", ()),
            *final.get("pending_challenge", ()),
        ),
        policy_hash=policy_hash,
        errors=errors,
    )
