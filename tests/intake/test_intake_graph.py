"""T-INT-20..: the real Intake agent inside the real graph and store (W2-HK-06 part 5).

Scenarios A, B and C still reach the human gate with the real Intake registered. The one thing this file
cannot fix is routing: a case with no applicant bank statement must never reach AWAITING_APPROVAL, and
today the graph does not stop it (R-HK-07, Nikhil owns the orchestrator). That expectation is written
as a strict expected failure, so the day the routing exists the test flips and must be turned into a
normal test."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator

import pytest
from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle

from saakshya.agents.intake import agent
from saakshya.contracts.enums import AgentName, CaseStatus
from saakshya.orchestrator import graph, registry
from saakshya.store import lifecycle
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.db import connect_and_migrate

pytestmark = pytest.mark.unit


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


def run_graph(conn: sqlite3.Connection, builder: object, *, drop_statements: bool = False):  # type: ignore[no-untyped-def]
    clock = FakeClock()
    bundle, _label = builder(1)  # type: ignore[operator]
    if drop_statements:
        bundle.bank_statements.clear()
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
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    intake = [f for f in reader.findings() if f.agent is AgentName.INTAKE]
    return state, intake


def test_int_20_the_registry_runs_the_real_intake_agent() -> None:
    assert registry.resolve(AgentName.INTAKE) is agent.run and agent.IS_STUB is False


@pytest.mark.parametrize(
    "builder",
    [build_scenario_a, build_scenario_b, build_scenario_c],
    ids=["A_clean", "B_circular", "C_hidden_instruction"],
)
def test_int_21_scenarios_a_b_c_still_reach_the_human_gate_and_intake_finds_the_statement(
    conn: sqlite3.Connection, builder: object
) -> None:
    state, intake = run_graph(conn, builder)
    assert state.status == CaseStatus.AWAITING_APPROVAL
    assert [
        f for f in intake if f.code == "DOC_MISSING"
    ] == []  # each scenario has an applicant statement


def test_int_22_a_case_with_no_applicant_statement_gets_a_high_doc_missing_finding_in_the_real_graph(
    conn: sqlite3.Connection,
) -> None:
    _state, intake = run_graph(conn, build_scenario_a, drop_statements=True)
    (finding,) = [f for f in intake if f.code == "DOC_MISSING"]
    assert finding.severity.value == "HIGH" and finding.basis.value == "MISSING"


@pytest.mark.xfail(
    strict=True,
    reason="R-HK-07: the graph does not route a case with a HIGH MISSING Intake finding to NEEDS_DOCS, "
    "so it still reaches AWAITING_APPROVAL (orchestrator, Nikhil)",
)
def test_int_23_a_case_with_no_applicant_statement_never_reaches_awaiting_approval(
    conn: sqlite3.Connection,
) -> None:
    state, _intake = run_graph(conn, build_scenario_a, drop_statements=True)
    assert state.status != CaseStatus.AWAITING_APPROVAL
