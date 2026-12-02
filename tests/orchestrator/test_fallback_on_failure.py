"""T-ORC: a forced agent failure routes to the documented fallback (architecture.md line 167's
`guarded()` -> `AGENT_FAILED`), never a silent pass through to the human gate."""

from __future__ import annotations

import sqlite3

import pytest
from tests.orchestrator.conftest import FakeClock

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
    case = lifecycle.create_case(
        conn, clock, applicant_name="Forced Fail Co", created_by="user-1", request_id="req-1"
    )
    lifecycle.start_run(conn, clock, case.case_id, request_id="req-2")
    state = graph.run_once(
        conn,
        clock,
        case_id=case.case_id,
        run_no=1,
        run_id="RUN-forced-fail-0001",
        correlation_id="corr-1",
    )
    assert state.status == CaseStatus.AGENT_FAILED
    assert state.current_node == graph.NODE_RUN_FAILED

    final_case = lifecycle.get_status(conn, case.case_id)
    assert final_case is not None
    assert final_case.status == CaseStatus.AGENT_FAILED

    objection = objections_repo.get_objection(
        conn, f"OBJ-AGENT-FAILED-{case.case_id}-1-{AgentName.CASH_FLOW.value}"
    )
    assert objection is not None
    assert objection.blocker_class == BlockerClass.HARD
    assert objection.status == ObjectionStatus.OPEN
    assert objection.raised_by == AgentName.ORCHESTRATOR
    assert objection.owner_agent == AgentName.CASH_FLOW

    # Never a silent pass: the run stopped at the failure node, not at the human gate.
    assert state.current_node != graph.NODE_HUMAN_GATE
    events = lifecycle.list_audit(conn, case.case_id)
    assert events[0].action.value == "RUN_FAILED"
