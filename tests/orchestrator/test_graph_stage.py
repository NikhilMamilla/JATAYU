"""W2-NK-05 part 2: two Policy nodes, the stage is passed in by the graph (decision 47 d)."""

from __future__ import annotations

import sqlite3
from typing import Any

import pytest
from synthetic.scenarios import build_scenario_a
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle
from tests.orchestrator.scripted import Call, all_ok
from tests.store.test_decisions import _proposal

from saakshya.agents.policy import agent as policy_agent
from saakshya.contracts.enums import AgentName, CaseStatus
from saakshya.contracts.state import CaseState
from saakshya.orchestrator import graph, loop, policy_wiring
from saakshya.store import db, lifecycle
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.repos import proposals

pytestmark = pytest.mark.unit


def _start(conn: sqlite3.Connection, clock: FakeClock) -> str:
    case_id = seed_case_from_bundle(conn, clock, build_scenario_a(1)[0])
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    return case_id


def _run(conn: sqlite3.Connection, clock: FakeClock, case_id: str, **kw: Any) -> CaseState:
    return graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1",
        **kw,
    )


def test_stage_key_is_the_one_the_policy_agent_reads() -> None:
    assert loop.STAGE_KEY == policy_agent.INPUT_STAGE_KEY


def test_the_graph_runs_policy_twice_and_passes_each_its_stage(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    calls: list[Call] = []
    case_id = _start(conn, clock)
    state = _run(conn, clock, case_id, agents=all_ok(calls))
    assert state.status == CaseStatus.AWAITING_APPROVAL
    assert [a for a, _ in calls] == [
        AgentName.INTAKE,
        AgentName.CASH_FLOW,
        AgentName.FRAUD,
        AgentName.CREDIT_RISK,
        AgentName.POLICY,
        AgentName.STRUCTURING,
        AgentName.POLICY,
        AgentName.CHALLENGER,
        AgentName.CAM_WRITER,
    ]
    stages = [refs.get("stage") for agent, refs in calls if agent is AgentName.POLICY]
    assert stages == ["PRE_STRUCTURING", "PROPOSAL"]
    assert all("stage" not in refs for agent, refs in calls if agent is not AgentName.POLICY)


def test_pass_one_stays_pass_one_when_an_old_proposal_is_in_the_store(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """After a Fraud re-route the previous proposal is still stored; the stage must not be
    read from it."""
    policy = policy_wiring.load_active_bundle()
    case_id = _start(conn, clock)
    with db.transaction(conn):
        proposals.insert_proposal(conn, _proposal(case_id=case_id), at=clock.now())
    calls: list[Call] = []
    agents = {a: f for a, f in all_ok(calls).items() if a is not AgentName.POLICY}
    state = _run(conn, clock, case_id, policy_bundle=policy, agents=agents)
    assert state.status == CaseStatus.AWAITING_APPROVAL
    results = StoreCaseReader(conn, case_id=case_id, run_no=1).policy_results()
    assert {r.rule_id for r in results} == {r.rule_id for r in policy.rules}
