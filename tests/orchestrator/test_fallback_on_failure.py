"""T-ORC: a forced agent failure routes to the documented fallback (architecture.md line 167's
`guarded()` -> `AGENT_FAILED`), never a silent pass through to the human gate."""

from __future__ import annotations

import sqlite3

import pytest
from synthetic.scenarios import build_scenario_a
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle

from saakshya.contracts.enums import AgentName, BlockerClass, CaseStatus, ObjectionStatus
from saakshya.orchestrator import graph, registry
from saakshya.store import lifecycle
from saakshya.store.repos import objections as objections_repo

pytestmark = pytest.mark.unit


def _broken_agent(ctx: object, inp: object) -> None:
    raise RuntimeError("boom")


def test_forced_failure_writes_agent_failed_objection_and_stops_the_run(
    conn: sqlite3.Connection, clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_resolve = registry.resolve
    monkeypatch.setattr(
        registry,
        "resolve",
        lambda agent: _broken_agent if agent == AgentName.CASH_FLOW else real_resolve(agent),
    )
    # A case with its documents (scenario A has the applicant's bank statement): the real Intake
    # (Hansika, #131) stops a case without one at NEEDS_DOCS (R-HK-07), before Cash-Flow runs, and
    # this test is about a Cash-Flow failure.
    bundle, _ = build_scenario_a(1)
    case_id = seed_case_from_bundle(conn, clock, bundle)
    lifecycle.start_run(conn, clock, case_id, request_id="req-2")
    state = graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        run_id="RUN-forced-fail-0001",
        correlation_id="corr-1",
    )
    assert state.status == CaseStatus.AGENT_FAILED
    assert state.current_node == graph.NODE_RUN_FAILED

    final_case = lifecycle.get_status(conn, case_id)
    assert final_case is not None
    assert final_case.status == CaseStatus.AGENT_FAILED

    objection = objections_repo.get_objection(
        conn, f"OBJ-AGENT-FAILED-{case_id}-1-{AgentName.CASH_FLOW.value}"
    )
    assert objection is not None
    assert objection.blocker_class == BlockerClass.HARD
    assert objection.status == ObjectionStatus.OPEN
    assert objection.raised_by == AgentName.ORCHESTRATOR
    assert objection.owner_agent == AgentName.CASH_FLOW

    # Never a silent pass: the run stopped at the failure node, not at the human gate.
    assert state.current_node != graph.NODE_HUMAN_GATE
    events = lifecycle.list_audit(conn, case_id)
    assert events[0].action.value == "RUN_FAILED"
