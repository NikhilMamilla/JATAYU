"""W2-NK-05 part 4: agent statuses reach the Challenger, and a Challenger objection sends the
run back to the agent that must answer, at most `max_challenger_rounds` Challenger runs."""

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
    MessageKind,
    ObjectionStatus,
    Severity,
)
from saakshya.contracts.messages import AgentMessage
from saakshya.contracts.objections import Objection
from saakshya.contracts.state import CaseState
from saakshya.orchestrator import graph
from saakshya.store import lifecycle
from saakshya.store.repos import audit_log
from saakshya.store.repos import objections as objections_repo

pytestmark = pytest.mark.unit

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


def _challenge(n: int, to: AgentName) -> tuple[AgentMessage, ...]:
    return (
        AgentMessage(
            msg_id=f"MSG-CH{n}",
            run_id="RUN-1",
            frm=CH,
            to=to,
            kind=MessageKind.OBJECTION,
            severity=Severity.HIGH,
            code="CHK_CONTRADICTION",
            text="",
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


def test_the_challenger_gets_the_real_statuses_of_the_agents_that_ran(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    calls: list[Call] = []
    agents = all_ok(calls)
    agents[C] = scripted(C, calls, status=AgentStatus.INCONCLUSIVE)
    agents[F] = scripted(F, calls, status=AgentStatus.FALLBACK)
    _run(conn, clock, agents=agents)
    (refs,) = [refs for a, refs in calls if a is CH]
    assert refs == {
        "agent_statuses": (
            "CASH_FLOW=INCONCLUSIVE,CREDIT_RISK=OK,FRAUD=FALLBACK,INTAKE=OK,POLICY=OK,STRUCTURING=OK"
        ),
        "challenger_round": "1",
    }
    assert all("agent_statuses" not in refs for a, refs in calls if a is not CH)


def test_a_challenger_with_no_objection_runs_once(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    calls: list[Call] = []
    _, state = _run(conn, clock, agents=all_ok(calls))
    assert [a for a, _ in calls].count(CH) == 1
    assert state.challenger_rounds == 1 and state.status == CaseStatus.AWAITING_APPROVAL


def test_an_objection_to_credit_risk_reruns_it_and_everything_after_it_then_the_challenger(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    calls: list[Call] = []
    agents = all_ok(calls)
    agents[CH] = scripted(CH, calls, messages=lambda n: _challenge(n, CR) if n == 1 else ())
    _, state = _run(conn, clock, agents=agents)
    order = [a for a, _ in calls]
    assert order == [INTAKE, C, F, CR, P, S, P, CH, CR, P, S, P, CH, CAM]
    assert state.challenger_rounds == 2 and state.pending_messages == ()
    assert state.status == CaseStatus.AWAITING_APPROVAL


def test_the_second_round_is_told_that_it_is_the_second_and_does_not_grade_itself(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    calls: list[Call] = []
    agents = all_ok(calls)
    agents[CH] = scripted(CH, calls, messages=lambda n: _challenge(n, S) if n == 1 else ())
    _run(conn, clock, agents=agents)
    asked = [refs for a, refs in calls if a is CH]
    assert [refs["challenger_round"] for refs in asked] == ["1", "2"]
    assert all("CHALLENGER=" not in refs["agent_statuses"] for refs in asked)
    assert [refs for a, refs in calls if a is S] == [{}, {"challenge_message_id": "MSG-CH1"}]


def test_an_objection_to_policy_goes_back_to_pass_one(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    calls: list[Call] = []
    agents = all_ok(calls)
    agents[CH] = scripted(CH, calls, messages=lambda n: _challenge(n, P) if n == 1 else ())
    _run(conn, clock, agents=agents)
    stages = [refs.get("stage") for a, refs in calls if a is P]
    assert stages == ["PRE_STRUCTURING", "PROPOSAL", "PRE_STRUCTURING", "PROPOSAL"]


def test_a_challenger_that_never_stops_ends_at_the_gate_after_the_round_limit(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    def raise_open(ctx: AgentContext, inp: AgentInput, n: int) -> None:
        del inp, n
        ctx.out.write_objection(
            Objection(
                objection_id="OBJ-CH-1",
                code="CHK_CONTRADICTION",
                severity=Severity.HIGH,
                blocker_class=BlockerClass.OVERRIDABLE,
                owner_agent=F,
                raised_by=CH,
                summary="not answered",
                status=ObjectionStatus.OPEN,
            )
        )

    calls: list[Call] = []
    agents = all_ok(calls)
    agents[CH] = scripted(CH, calls, messages=lambda n: _challenge(n, F), act=raise_open)
    case_id, state = _run(conn, clock, agents=agents)
    assert [a for a, _ in calls].count(CH) == 2
    assert state.challenger_rounds == 2
    assert state.pending_messages == ("MSG-CH2",)
    assert state.status == CaseStatus.AWAITING_APPROVAL
    (stored,) = objections_repo.list_objections(conn, case_id, 1)
    assert stored.status == ObjectionStatus.OPEN  # never silently approved or cleared


def test_a_challenger_can_retire_its_own_stale_objection_in_a_later_round(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    def objection(status: ObjectionStatus) -> Objection:
        return Objection(
            objection_id="OBJ-CH-2",
            code="CHK_CONTRADICTION",
            severity=Severity.HIGH,
            blocker_class=BlockerClass.OVERRIDABLE,
            owner_agent=F,
            raised_by=CH,
            summary="stale after the rerun",
            status=status,
        )

    def act(ctx: AgentContext, inp: AgentInput, n: int) -> None:
        del inp
        ctx.out.write_objection(
            objection(ObjectionStatus.OPEN if n == 1 else ObjectionStatus.SUPERSEDED)
        )

    calls: list[Call] = []
    agents = all_ok(calls)
    agents[CH] = scripted(CH, calls, messages=lambda n: _challenge(n, F) if n == 1 else (), act=act)
    case_id, _ = _run(conn, clock, agents=agents)
    (stored,) = objections_repo.list_objections(conn, case_id, 1)
    assert stored.status == ObjectionStatus.SUPERSEDED
    replaced = [
        r for r in audit_log.all_rows_in_order(conn) if r["action"] == AuditAction.RECORD_REPLACED
    ]
    assert len(replaced) == 1


def test_every_limit_reached_at_once_still_ends_at_the_gate(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """Fraud always asks for a recheck and the Challenger always sends the run back to
    Cash-Flow: the longest possible run, 2 re-routes and 2 Challenger rounds."""
    from tests.orchestrator.test_graph_reroute import _request

    calls: list[Call] = []
    agents = all_ok(calls)
    agents[F] = scripted(F, calls, messages=_request)
    agents[CH] = scripted(CH, calls, messages=lambda n: _challenge(n, C))
    _, state = _run(conn, clock, agents=agents)
    assert state.status == CaseStatus.AWAITING_APPROVAL
    assert state.reroute_counts == {F: 2} and state.challenger_rounds == 2
    assert len(calls) <= 21
