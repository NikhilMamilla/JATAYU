"""W2-NK-06 (groundwork): the real Challenger is registered in the graph and gets its inputs.

A, B and C run through the real graph with the shipped SYNTHETIC policy bundle and the real agents
(Fraud, Cash-Flow, Policy, Credit Risk, Challenger). What is checked comes from the checklist
spec (`challenger_design.md`, one objection per failing or unknown HARD rule, one per open CRITICAL
finding), not from a pasted output:

- the Challenger node receives `inputs_ref["agent_statuses"]` from the graph, naming the agents
  that ran, so the checklist never reports `AGENT_STATUS_SOURCE` as missing;
- every HARD result that is FAIL or UNKNOWN has exactly one open `CHK_POLICY_HARD` objection
  citing that result's evidence, and no other HARD result has one;
- B has a `CHK_CRITICAL_FINDING` objection citing the `CIRCULAR_TRADING` finding's evidence; A
  and C have none (they have no open CRITICAL finding);
- every objection is rule-origin, so each one is allowed to block APPROVE;
- the run still ends at the human gate with no agent error and the Challenger never approves.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import Any

import pytest
from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle
from tests.policy.test_policy_agent import _bundle

from saakshya.agents.challenger import agent as challenger_agent
from saakshya.contracts.agent_io import AgentContext, AgentInput, AgentOutput
from saakshya.contracts.enums import AgentName, CaseStatus, RuleKind, Severity
from saakshya.kernel.policy import PolicyBundle
from saakshya.orchestrator import graph
from saakshya.store import lifecycle
from saakshya.store.case_reader import StoreCaseReader

pytestmark = pytest.mark.unit

SCENARIOS = [
    pytest.param(build_scenario_a, id="A"),
    pytest.param(build_scenario_b, id="B"),
    pytest.param(build_scenario_c, id="C"),
]


def _run_with_spy(
    conn: sqlite3.Connection,
    clock: FakeClock,
    builder: Callable[[int], Any],
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[str, list[dict[str, str]]]:
    """Run the scenario through the real graph; return the case id and what the Challenger node
    was given (`inputs_ref`, one entry per Challenger run)."""
    seen: list[dict[str, str]] = []
    real_make_run = challenger_agent.make_run

    def spy_make_run(bundle: PolicyBundle) -> Callable[[AgentContext, AgentInput], AgentOutput]:
        real = real_make_run(bundle)

        def run(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
            seen.append(dict(inp.inputs_ref))
            return real(ctx, inp)

        return run

    monkeypatch.setattr(graph, "make_challenger_run", spy_make_run)
    case_id = seed_case_from_bundle(conn, clock, builder(1)[0])
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    state = graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1",
        policy_bundle=_bundle(),
    )
    assert state.status == CaseStatus.AWAITING_APPROVAL
    assert state.current_node == graph.NODE_HUMAN_GATE and state.errors == ()
    return case_id, seen


@pytest.mark.parametrize("builder", SCENARIOS)
def test_the_challenger_gets_the_agent_statuses_from_the_graph(
    conn: sqlite3.Connection,
    clock: FakeClock,
    builder: Callable[[int], Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _case_id, seen = _run_with_spy(conn, clock, builder, monkeypatch)
    # B passes the cover rule close to its limit, so its Challenger asks once and runs again
    assert len(seen) == (2 if builder is build_scenario_b else 1)
    statuses, ignored = challenger_agent.parse_agent_statuses(seen[-1][challenger_agent.STATUS_KEY])
    assert ignored == 0
    assert {AgentName.CASH_FLOW, AgentName.FRAUD, AgentName.POLICY} <= set(statuses)
    assert AgentName.CHALLENGER not in statuses  # it does not grade itself


@pytest.mark.parametrize("builder", SCENARIOS)
def test_one_open_policy_objection_per_failing_or_unknown_hard_rule(
    conn: sqlite3.Connection,
    clock: FakeClock,
    builder: Callable[[int], Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case_id, _seen = _run_with_spy(conn, clock, builder, monkeypatch)
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    not_passing = {
        r.rule_id: r
        for r in reader.policy_results()
        if r.kind is RuleKind.HARD and r.outcome in ("FAIL", "UNKNOWN")
    }
    objections = [o for o in reader.objections() if o.code == "CHK_POLICY_HARD"]
    # "HARD policy rule <rule id> (<clause>) did not pass." is the checklist's own sentence
    by_rule = {o.summary.split()[3]: o for o in objections}
    assert len(objections) == len(by_rule)  # at most one objection per rule
    assert set(by_rule) == set(not_passing)
    for rule_id, objection in by_rule.items():
        assert set(objection.ev_ids) == set(not_passing[rule_id].input_ev_ids)
        assert objection.origin == "RULE"


@pytest.mark.parametrize("builder", SCENARIOS)
def test_critical_finding_objection_only_where_a_critical_finding_is_open(
    conn: sqlite3.Connection,
    clock: FakeClock,
    builder: Callable[[int], Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case_id, _seen = _run_with_spy(conn, clock, builder, monkeypatch)
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    critical = [
        f
        for f in reader.findings()
        if f.severity is Severity.CRITICAL and f.agent is not AgentName.POLICY
    ]
    raised = [o for o in reader.objections() if o.code == "CHK_CRITICAL_FINDING"]
    assert len(raised) == len(critical)
    assert {frozenset(o.ev_ids) for o in raised} == {frozenset(f.ev_ids) for f in critical}
    assert all(o.origin == "RULE" for o in reader.objections())


def test_scenario_b_critical_finding_is_the_circular_trading_cycle(
    conn: sqlite3.Connection, clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    case_id, _seen = _run_with_spy(conn, clock, build_scenario_b, monkeypatch)
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    (cycle,) = [f for f in reader.findings() if f.code == "CIRCULAR_TRADING"]
    (objection,) = [o for o in reader.objections() if o.code == "CHK_CRITICAL_FINDING"]
    assert objection.ev_ids == cycle.ev_ids and cycle.ev_ids  # cites the cycle's transactions
    assert objection.owner_agent is AgentName.FRAUD
    assert objection.raised_by is AgentName.CHALLENGER


@pytest.mark.parametrize("builder", [build_scenario_a, build_scenario_c], ids=["A", "C"])
def test_a_and_c_have_no_critical_finding_objection(
    conn: sqlite3.Connection,
    clock: FakeClock,
    builder: Callable[[int], Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case_id, _seen = _run_with_spy(conn, clock, builder, monkeypatch)
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    assert not [o for o in reader.objections() if o.code == "CHK_CRITICAL_FINDING"]
