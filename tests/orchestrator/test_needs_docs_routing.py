"""R-HK-07: a case whose Intake says a required document is missing stops at NEEDS_DOCS, and never
reaches the human gate. The route reads typed state only: the codes in Intake's `missing`, never a
finding's text.

Intake here is scripted (the real one is Hansika's #131 and says `APPLICANT_BANK_STATEMENT` in
`missing` when no applicant bank statement is stored). Every other agent is scripted too, so this file
proves the routing alone; test_int_23 in tests/intake/test_intake_graph.py proves it with the real
Intake once both are on integration."""

from __future__ import annotations

import sqlite3

import pytest
from synthetic.scenarios import build_scenario_a
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle
from tests.orchestrator.scripted import Call, all_ok

from saakshya.agents.structuring.agent import MISSING_LOAN_APPLICATION
from saakshya.contracts.agent_io import AgentContext, AgentInput, AgentOutput
from saakshya.contracts.enums import AgentName, AgentStatus, CaseStatus
from saakshya.contracts.ports import AgentFn
from saakshya.contracts.state import CaseState
from saakshya.orchestrator import graph
from saakshya.store import lifecycle
from saakshya.store.repos import cases

pytestmark = pytest.mark.unit

APPLICANT_STATEMENT = "APPLICANT_BANK_STATEMENT"


def _intake(calls: list[Call], missing: tuple[str, ...]) -> AgentFn:
    def _run(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
        del ctx
        calls.append((AgentName.INTAKE, dict(inp.inputs_ref)))
        return AgentOutput(
            case_id=inp.case_id,
            run_id=inp.run_id,
            agent=AgentName.INTAKE,
            status=AgentStatus.INCONCLUSIVE if missing else AgentStatus.OK,
            missing=missing,
            duration_ms=0,
        )

    return _run


def _run(
    conn: sqlite3.Connection, clock: FakeClock, intake_missing: tuple[str, ...], calls: list[Call]
) -> tuple[str, CaseState]:
    bundle, _ = build_scenario_a(1)
    case_id = seed_case_from_bundle(conn, clock, bundle)
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    agents = all_ok(calls)
    agents[AgentName.INTAKE] = _intake(calls, intake_missing)
    state = graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1",
        agents=agents,
    )
    return case_id, state


def test_a_missing_applicant_statement_stops_the_run_at_needs_docs(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    calls: list[Call] = []
    case_id, state = _run(conn, clock, (APPLICANT_STATEMENT,), calls)
    assert state.status == CaseStatus.NEEDS_DOCS != CaseStatus.AWAITING_APPROVAL
    assert state.current_node == graph.NODE_NEEDS_DOCS
    assert [agent for agent, _ in calls] == [AgentName.INTAKE]  # nothing after Intake ran
    run = cases.get_run(conn, case_id, 1)
    assert run is not None and run.status == "SUCCEEDED"  # the run ended; it did not fail
    assert lifecycle.verify_audit_chain(conn) is None
    actions = [(e.action.value, e.subject_ref) for e in lifecycle.list_audit(conn, case_id)]
    assert ("RUN_COMPLETED", "NEEDS_DOCS") in actions
    assert "RUN_FAILED" not in [a for a, _ in actions]


def test_a_run_without_a_readable_loan_application_ends_at_needs_docs_not_at_the_gate(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """Without a loan application there is no loan and no memo: at the gate the officer could do nothing with
    the case. The agents still finish, and the paper can be added afterwards."""
    assert graph.NO_LOAN_APPLICATION == MISSING_LOAN_APPLICATION
    case_id = seed_case_from_bundle(conn, clock, build_scenario_a(1)[0])
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    calls: list[Call] = []
    agents = all_ok(calls)
    done = agents[AgentName.STRUCTURING]
    agents[AgentName.STRUCTURING] = lambda ctx, inp: done(ctx, inp).model_copy(
        update={"status": AgentStatus.INCONCLUSIVE, "missing": (MISSING_LOAN_APPLICATION,)}
    )
    state = graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1",
        agents=agents,
    )
    assert state.status == CaseStatus.NEEDS_DOCS
    assert state.current_node == graph.NODE_NEEDS_DOCS
    assert AgentName.CAM_WRITER in [agent for agent, _ in calls]
    lifecycle.start_run(conn, clock, case_id, request_id="req-2")  # and it can start again


def test_the_stopped_case_can_start_a_new_run_once_the_document_is_there(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case_id, _ = _run(conn, clock, (APPLICANT_STATEMENT,), [])
    lifecycle.start_run(conn, clock, case_id, request_id="req-2")  # NEEDS_DOCS is startable
    calls: list[Call] = []
    agents = all_ok(calls)
    state = graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=2,
        run_id=f"RUN-{case_id}-0002",
        correlation_id="corr-2",
        agents=agents,
    )
    assert (
        state.status == CaseStatus.AWAITING_APPROVAL
    )  # Intake (scripted OK) found nothing missing


@pytest.mark.parametrize(
    "missing",
    [
        (),
        ("DOCUMENT_NOT_READ:DOC-1",),  # an unreadable document is named, but is not a missing type
        ("INGESTION_NOT_WIRED",),
        ("UNHANDLED_ISSUE:SOMETHING",),
    ],
)
def test_other_intake_gaps_do_not_stop_the_run(
    conn: sqlite3.Connection, clock: FakeClock, missing: tuple[str, ...]
) -> None:
    calls: list[Call] = []
    _, state = _run(conn, clock, missing, calls)
    assert state.status == CaseStatus.AWAITING_APPROVAL
    assert AgentName.CASH_FLOW in [agent for agent, _ in calls]


def test_a_failed_intake_goes_to_run_failed_not_to_needs_docs(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    calls: list[Call] = []
    bundle, _ = build_scenario_a(1)
    case_id = seed_case_from_bundle(conn, clock, bundle)
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    agents = all_ok(calls)

    def _failing(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
        del ctx
        return AgentOutput(
            case_id=inp.case_id,
            run_id=inp.run_id,
            agent=AgentName.INTAKE,
            status=AgentStatus.FAILED,
            missing=(APPLICANT_STATEMENT,),  # a failed run's `missing` never routes
            duration_ms=0,
        )

    agents[AgentName.INTAKE] = _failing
    state = graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1",
        agents=agents,
    )
    assert state.status == CaseStatus.AGENT_FAILED
