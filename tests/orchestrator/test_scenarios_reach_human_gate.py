"""T-ORC: synthetic scenarios A, B and C run through the real graph against the real store
(in-memory SQLite) and reach `AWAITING_APPROVAL`, with every audit event present and the hash
chain verifying."""

from __future__ import annotations

import sqlite3

import pytest
from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle

from saakshya.contracts.enums import CaseStatus
from saakshya.orchestrator import graph
from saakshya.store import lifecycle

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "builder",
    [build_scenario_a, build_scenario_b, build_scenario_c],
    ids=["A_clean", "B_circular", "C_hidden_instruction"],
)
def test_scenario_reaches_awaiting_approval(
    conn: sqlite3.Connection, clock: FakeClock, builder: object
) -> None:
    bundle, _label = builder(1)  # type: ignore[operator]
    case_id = seed_case_from_bundle(conn, clock, bundle)
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    state = graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1",
    )
    assert state.status == CaseStatus.AWAITING_APPROVAL
    assert state.current_node == graph.NODE_HUMAN_GATE

    events = lifecycle.list_audit(conn, case_id)
    actions = [e.action.value for e in events]
    assert "RUN_COMPLETED" in actions
    assert "CASE_STATUS_CHANGED" in actions
    assert "RUN_STARTED" in actions
    assert lifecycle.verify_audit_chain(conn) is None
