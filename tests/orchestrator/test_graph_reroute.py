"""W2-NK-05 part 3: Fraud's REQUEST_RECHECK re-routes through Cash-Flow back to Fraud, at most
`max_reroutes_to_fraud` times; past the limit the run goes to the human gate with the
objection still open."""

from __future__ import annotations

import sqlite3
from typing import Any

import pytest
from synthetic.scenarios import build_scenario_a
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle
from tests.orchestrator.scripted import Call, all_ok, scripted

from saakshya.contracts.agent_io import AgentContext, AgentInput
from saakshya.contracts.audit import AuditAction
from saakshya.contracts.enums import (
    AgentName,
    AgentStatus,
    BlockerClass,
    CaseStatus,
    FactBasis,
    MessageKind,
    ObjectionStatus,
    Severity,
)
from saakshya.contracts.findings import Finding
from saakshya.contracts.messages import AgentMessage
from saakshya.contracts.objections import Objection
from saakshya.contracts.state import CaseState
from saakshya.orchestrator import graph
from saakshya.store import lifecycle
from saakshya.store.repos import audit_log
from saakshya.store.repos import objections as objections_repo

pytestmark = pytest.mark.unit

EV_1 = "ev:0000AA:T:p001:r001"
EV_2 = "ev:0000AA:T:p001:r002"

C, F, CR, P, S, CH, CAM, INTAKE = (
    AgentName.CASH_FLOW,
    AgentName.FRAUD,
    AgentName.CREDIT_RISK,
    AgentName.POLICY,
    AgentName.STRUCTURING,
    AgentName.CHALLENGER,
    AgentName.CAM_WRITER,
    AgentName.INTAKE,
)
AFTER_FRAUD = [CR, P, S, P, CH, CAM]


def _request(n: int) -> tuple[AgentMessage, ...]:
    return (
        AgentMessage(
            msg_id=f"MSG-{n}",
            run_id="RUN-1",
            frm=F,
            to=C,
            kind=MessageKind.REQUEST_RECHECK,
            severity=Severity.INFO,
            code="RECHECK_INFLOW_EXCLUDING",
            text="",
            ev_ids=(EV_1, EV_2),
        ),
    )


def _run(conn: sqlite3.Connection, clock: FakeClock, **kw: Any) -> tuple[str, CaseState]:
    case_id = seed_case_from_bundle(conn, clock, build_scenario_a(1)[0])
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    state = graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1",
        **kw,
    )
    return case_id, state


def _agents(calls: list[Call], requests: int, **fraud: Any) -> dict[AgentName, Any]:
    agents = all_ok(calls)
    agents[F] = scripted(F, calls, messages=lambda n: _request(n) if n <= requests else (), **fraud)
    return agents


def test_no_request_means_no_rerun(conn: sqlite3.Connection, clock: FakeClock) -> None:
    calls: list[Call] = []
    _, state = _run(conn, clock, agents=_agents(calls, 0))
    assert [a for a, _ in calls] == [INTAKE, C, F, *AFTER_FRAUD]
    assert state.reroute_counts == {} and state.pending_messages == ()


def test_one_request_gives_exactly_one_cash_flow_recheck_and_one_fraud_rerun(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    calls: list[Call] = []
    _, state = _run(conn, clock, agents=_agents(calls, 1))
    # Credit Risk, both Policy passes and Structuring run once, after the last Fraud run.
    assert [a for a, _ in calls] == [INTAKE, C, F, C, F, *AFTER_FRAUD]
    cash_flow_refs = [refs for a, refs in calls if a is C]
    assert cash_flow_refs == [
        {},
        {"recheck_message_id": "MSG-1", "recheck_ev_ids": f"{EV_1},{EV_2}"},
    ]
    assert state.status == CaseStatus.AWAITING_APPROVAL
    assert state.reroute_counts == {F: 1} and state.pending_messages == ()


def test_a_request_that_never_stops_ends_at_the_human_gate_after_the_limit(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    calls: list[Call] = []
    _, state = _run(conn, clock, agents=_agents(calls, 99))
    assert [a for a, _ in calls].count(F) == 3 and [a for a, _ in calls].count(C) == 3
    assert [a for a, _ in calls][-len(AFTER_FRAUD) :] == AFTER_FRAUD
    assert state.status == CaseStatus.AWAITING_APPROVAL
    assert state.current_node == graph.NODE_HUMAN_GATE
    assert state.reroute_counts == {F: 2}
    assert state.pending_messages == ("MSG-3",)  # the request nobody answered


def test_an_unanswered_request_stays_pending_when_a_later_fraud_run_sends_nothing(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    # Fraud asks on runs 1 to 3 (the third is past the limit and goes unanswered), then nothing.
    # A Challenger objection to FRAUD sends the run back to Fraud, whose 4th run sends nothing.
    calls: list[Call] = []
    agents = _agents(calls, 3)
    agents[CH] = scripted(
        CH,
        calls,
        messages=lambda n: (
            (
                AgentMessage(
                    msg_id="MSG-CH1",
                    run_id="RUN-1",
                    frm=CH,
                    to=F,
                    kind=MessageKind.OBJECTION,
                    severity=Severity.HIGH,
                    code="CHK_CONTRADICTION",
                    text="",
                ),
            )
            if n == 1
            else ()
        ),
    )
    _, state = _run(conn, clock, agents=agents)
    assert [a for a, _ in calls].count(F) == 4
    assert [refs for a, refs in calls if a is C].count({}) == 1  # only the first plain run
    assert state.status == CaseStatus.AWAITING_APPROVAL
    assert state.reroute_counts == {F: 2}
    assert state.pending_messages == ("MSG-3",)


def _objection() -> Objection:
    return Objection(
        objection_id="OBJ-FRAUD-1",
        code="AGENT_FAILED",
        severity=Severity.HIGH,
        blocker_class=BlockerClass.OVERRIDABLE,
        owner_agent=F,
        raised_by=F,
        summary="recheck not settled",
        status=ObjectionStatus.OPEN,
    )


def test_the_objection_is_still_open_at_the_gate(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    def raise_it(ctx: AgentContext, inp: AgentInput, n: int) -> None:
        del inp, n
        ctx.out.write_objection(_objection())

    calls: list[Call] = []
    case_id, state = _run(conn, clock, agents=_agents(calls, 99, act=raise_it))
    assert state.status == CaseStatus.AWAITING_APPROVAL
    (stored,) = objections_repo.list_objections(conn, case_id, 1)
    assert stored.status == ObjectionStatus.OPEN


def test_a_replaced_finding_writes_one_record_replaced_event(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    holder: dict[str, str] = {}

    def write(ctx: AgentContext, inp: AgentInput, n: int) -> None:
        del inp
        ev = ctx.case.transactions()[0].ev_id
        holder["ev"] = ev
        ctx.out.write_finding(
            Finding(
                finding_id="FINDING-RR1",
                code="BALANCE_BREAK",
                severity=Severity.HIGH,
                basis=FactBasis.CONTRADICTION,
                agent=F,
                run_no=1,
                summary="test",
                params={
                    "break_kind": "ROW",
                    "stated_paise": 100,
                    "computed_paise": 100 + n,  # the second run changes the figure
                    "diff_paise": n,
                },
                ev_ids=(ev,),
            )
        )

    calls: list[Call] = []
    _run(conn, clock, agents=_agents(calls, 1, act=write))
    events = [
        r for r in audit_log.all_rows_in_order(conn) if r["action"] == AuditAction.RECORD_REPLACED
    ]
    assert len(events) == 1


def test_a_failed_recheck_ends_the_run_in_agent_failed(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    calls: list[Call] = []
    agents = _agents(calls, 1)
    ok_cash_flow = agents[C]

    def cash_flow(ctx: AgentContext, inp: AgentInput) -> Any:
        if "recheck_message_id" in inp.inputs_ref:
            return scripted(C, calls, status=AgentStatus.FAILED)(ctx, inp)
        return ok_cash_flow(ctx, inp)

    agents[C] = cash_flow
    _, state = _run(conn, clock, agents=agents)
    assert state.status == CaseStatus.AGENT_FAILED
    assert state.current_node == graph.NODE_RUN_FAILED
    assert [a for a, _ in calls].count(F) == 1
