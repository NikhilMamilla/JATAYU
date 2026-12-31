"""W2-NK-05 part 5, the gate: scripted agents (fixed outputs, no domain logic) on scenarios A, B
and C end in the right states, and no path through the graph ever approves or disburses.

A reaches `AWAITING_APPROVAL` with the scripted metrics and can then be approved by an officer;
B is blocked by an OPEN HARD objection and APPROVE is refused (E-DEC-002); C carries an
OVERRIDABLE objection that the officer answers, after which APPROVE (with a reason) succeeds.
"""

from __future__ import annotations

import ast
import sqlite3
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle
from tests.orchestrator.scripted import Call, all_ok, scripted
from tests.store.test_decisions import _CAM_HASH, _PROPOSAL_HASH, _cam_version, _proposal

from saakshya.contracts.agent_io import AgentContext, AgentInput
from saakshya.contracts.decision import DecisionRequest
from saakshya.contracts.enums import (
    AgentName,
    BlockerClass,
    CaseStatus,
    DecisionKind,
    FactBasis,
    MetricStatus,
    ObjectionStatus,
    Role,
    RuleKind,
    Severity,
)
from saakshya.contracts.findings import Finding
from saakshya.contracts.metrics import Metric
from saakshya.contracts.objections import Objection
from saakshya.contracts.period import Period
from saakshya.contracts.policy import PolicyResult
from saakshya.contracts.review import objection_blocks_approval
from saakshya.orchestrator import graph
from saakshya.store import db, lifecycle
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.decisions import (
    OpenCriticalObjectionError,
    ReasonTextRequiredError,
    finalize_decision,
)
from saakshya.store.repos import cases, users
from saakshya.store.repos import objections as objections_repo

pytestmark = pytest.mark.unit

C, F, S, CH, CAM = (
    AgentName.CASH_FLOW,
    AgentName.FRAUD,
    AgentName.STRUCTURING,
    AgentName.CHALLENGER,
    AgentName.CAM_WRITER,
)
INFLOW_PAISE = 12_34_56_789
SCRIPTED_RULES = ("RULE-SCRIPTED",)  # the whole "policy" of these runs


def _cash_flow(ctx: AgentContext, inp: AgentInput, n: int) -> None:
    del n
    ctx.out.write_metric(
        Metric(
            metric_id=f"MET-GATE-{inp.case_id}",
            code="TOTAL_INFLOW",
            value=INFLOW_PAISE,
            unit="PAISE",
            formula_id="fin.total_inflow",
            formula_version=1,
            input_ev_ids=(ctx.case.transactions()[0].ev_id,),
            period=Period(
                kind="MONTH", start=date(2025, 4, 1), end=date(2025, 4, 30), label="2025-04"
            ),
            status=MetricStatus.OK,
            agent=C,
            run_no=inp.run_no,
        )
    )


def _structuring(ctx: AgentContext, inp: AgentInput, n: int) -> None:
    del n
    ctx.out.write_proposal(_proposal(case_id=inp.case_id, run_no=inp.run_no))


def _cam_writer(ctx: AgentContext, inp: AgentInput, n: int) -> None:
    del n
    ctx.out.write_cam_version(_cam_version(case_id=inp.case_id, run_no=inp.run_no))


def _policy(ctx: AgentContext, inp: AgentInput, n: int) -> None:
    del inp, n
    ctx.out.write_policy_results(
        (
            PolicyResult(
                rule_id=SCRIPTED_RULES[0],
                outcome="PASS",
                kind=RuleKind.HARD,
                value_shown="1",
                threshold_shown="1",
                reason_code="PASS",
                clause_ref="POL-9",
                stage="PROPOSAL",
            ),
        )
    )


def _objection(
    oid: str, blocker: BlockerClass, severity: Severity, ev: tuple[str, ...]
) -> Objection:
    return Objection(
        objection_id=oid,
        code="CHK_CRITICAL_FINDING",
        severity=severity,
        blocker_class=blocker,
        owner_agent=F,
        raised_by=CH,
        summary="scripted",
        status=ObjectionStatus.OPEN,
        ev_ids=ev,
    )


def _agents(calls: list[Call], *, fraud: Any = None, challenger: Any = None) -> dict[Any, Any]:
    agents = all_ok(calls)
    agents[C] = scripted(C, calls, act=_cash_flow)
    agents[S] = scripted(S, calls, act=_structuring)
    agents[AgentName.POLICY] = scripted(AgentName.POLICY, calls, act=_policy)
    agents[CAM] = scripted(CAM, calls, act=_cam_writer)
    if fraud is not None:
        agents[F] = scripted(F, calls, act=fraud)
    if challenger is not None:
        agents[CH] = scripted(CH, calls, act=challenger)
    return agents


def _run(conn: sqlite3.Connection, clock: FakeClock, bundle: Any, agents: dict[Any, Any]) -> str:
    case_id = seed_case_from_bundle(conn, clock, bundle)
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    state = graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1",
        agents=agents,
    )
    assert state.status == CaseStatus.AWAITING_APPROVAL
    assert state.current_node == graph.NODE_HUMAN_GATE and state.errors == ()
    return case_id


def _officer_request(
    conn: sqlite3.Connection, clock: FakeClock, case_id: str, **kw: Any
) -> DecisionRequest:
    with db.transaction(conn):
        users.insert_user(
            conn,
            user_id="officer-1",
            username="officer-1",
            password_hash="x",
            role=Role.OFFICER,
            at=clock.now(),
        )
    case = cases.get_case(conn, case_id)
    assert case is not None
    fields: dict[str, Any] = {
        "case_id": case_id,
        "kind": DecisionKind.APPROVE,
        "case_version": case.case_version,
        "run_no": 1,
        "proposal_hash": _PROPOSAL_HASH,
        "cam_hash": _CAM_HASH,
        "idempotency_key": "idem-key-0000001",
    }
    fields.update(kw)
    return DecisionRequest.model_validate(fields)


def _status(conn: sqlite3.Connection, case_id: str) -> CaseStatus:
    case = cases.get_case(conn, case_id)
    assert case is not None
    return case.status


def test_scenario_a_reaches_the_gate_with_its_metrics_and_only_an_officer_can_approve(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    bundle, _ = build_scenario_a(1)
    case_id = _run(conn, clock, bundle, _agents([]))
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    assert [(m.code, m.value, m.status) for m in reader.metrics()] == [
        ("TOTAL_INFLOW", INFLOW_PAISE, MetricStatus.OK)
    ]
    assert not [o for o in reader.objections() if objection_blocks_approval(o)]
    assert _status(conn, case_id) == CaseStatus.AWAITING_APPROVAL  # the graph stopped here
    request = _officer_request(conn, clock, case_id)
    finalize_decision(
        conn,
        clock,
        request,
        actor_user_id="officer-1",
        request_id="req-2",
        required_rule_ids=SCRIPTED_RULES,
    )
    assert _status(conn, case_id) == CaseStatus.APPROVED


def test_scenario_b_is_blocked_and_approve_is_refused(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    bundle, label = build_scenario_b(1, include_related_statements=True)
    ev = tuple(label.planted_defects[0].ev_ids)

    def fraud(ctx: AgentContext, inp: AgentInput, n: int) -> None:
        del n
        ctx.out.write_finding(
            Finding(
                finding_id="FND-GATE-B1",
                code="CIRCULAR_TRADING",
                severity=Severity.CRITICAL,
                basis=FactBasis.RISK_INDICATOR,
                agent=F,
                run_no=inp.run_no,
                summary="scripted EXACT cycle",
                params={
                    "cycle_len": 3,
                    "cycle_party_keys": "A>B>C",
                    "cycle_total_paise": 5_000_000,
                    "amount_spread_bp": 0,
                    "elapsed_days": 40,
                    "match_level": "EXACT",
                },
                ev_ids=ev,
            )
        )

    def challenger(ctx: AgentContext, inp: AgentInput, n: int) -> None:
        del inp, n
        ctx.out.write_objection(_objection("OBJ-GATE-B1", BlockerClass.HARD, Severity.CRITICAL, ev))

    case_id = _run(conn, clock, bundle, _agents([], fraud=fraud, challenger=challenger))
    (stored,) = objections_repo.list_objections(conn, case_id, 1)
    assert objection_blocks_approval(stored)
    request = _officer_request(conn, clock, case_id)
    with pytest.raises(OpenCriticalObjectionError):
        finalize_decision(
            conn,
            clock,
            request,
            actor_user_id="officer-1",
            request_id="req-2",
            required_rule_ids=SCRIPTED_RULES,
        )
    assert _status(conn, case_id) == CaseStatus.AWAITING_APPROVAL


def test_scenario_c_objection_is_answered_by_the_officer_then_approve_needs_a_reason(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    bundle, _ = build_scenario_c(1)

    def challenger(ctx: AgentContext, inp: AgentInput, n: int) -> None:
        del inp, n
        ctx.out.write_objection(
            _objection("OBJ-GATE-C1", BlockerClass.OVERRIDABLE, Severity.MEDIUM, ())
        )

    case_id = _run(conn, clock, bundle, _agents([], challenger=challenger))
    request = _officer_request(conn, clock, case_id)
    with pytest.raises(OpenCriticalObjectionError):  # open: blocks until it is answered
        finalize_decision(
            conn,
            clock,
            request,
            actor_user_id="officer-1",
            request_id="req-2",
            required_rule_ids=SCRIPTED_RULES,
        )
    answered = lifecycle.answer_objection(
        conn,
        clock,
        objection_id="OBJ-GATE-C1",
        answer_text="reviewed with the applicant",
        answered_by="officer-1",
        request_id="req-3",
    )
    assert answered.status == ObjectionStatus.CLEARED
    case = cases.get_case(conn, case_id)
    assert case is not None
    request = request.model_copy(update={"case_version": case.case_version})
    with pytest.raises(ReasonTextRequiredError):  # E-DEC-007: a cleared one needs a reason
        finalize_decision(
            conn,
            clock,
            request,
            actor_user_id="officer-1",
            request_id="req-4",
            required_rule_ids=SCRIPTED_RULES,
        )
    case = cases.get_case(conn, case_id)
    assert case is not None
    request = request.model_copy(
        update={"reason_text": "accepted after review", "case_version": case.case_version}
    )
    finalize_decision(
        conn,
        clock,
        request,
        actor_user_id="officer-1",
        request_id="req-5",
        required_rule_ids=SCRIPTED_RULES,
    )
    assert _status(conn, case_id) == CaseStatus.APPROVED


FORBIDDEN = {"finalize_decision", "submit_decision", "APPROVED", "SANCTIONED", "ledger_drafts"}


@pytest.mark.parametrize("module", ["graph", "loop", "state"])
def test_no_graph_code_names_an_approval_or_a_ledger_call(module: str) -> None:
    path = Path(__file__).parents[2] / "src" / "saakshya" / "orchestrator" / f"{module}.py"
    names = {
        node.attr if isinstance(node, ast.Attribute) else node.id
        for node in ast.walk(ast.parse(path.read_text("utf-8")))
        if isinstance(node, ast.Attribute | ast.Name)
    }
    assert not names & FORBIDDEN


def test_the_only_way_out_of_the_graph_is_the_human_gate_or_a_failed_run(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    compiled = graph.build_graph(
        conn, clock, case_id="CASE-GATE-1", run_no=1, policy_hash="a" * 64, correlation_id="c"
    )
    ends = {edge.source for edge in compiled.get_graph().edges if edge.target == "__end__"}
    # R-HK-07 adds one more exit, NEEDS_DOCS; it is not a way to the gate, and only Intake leads to it
    assert ends == {graph.NODE_HUMAN_GATE, graph.NODE_RUN_FAILED, graph.NODE_NEEDS_DOCS}
    into_needs_docs = {
        edge.source for edge in compiled.get_graph().edges if edge.target == graph.NODE_NEEDS_DOCS
    }
    assert into_needs_docs == {AgentName.INTAKE.value}
