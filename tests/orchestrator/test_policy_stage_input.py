"""W2-NK-05 part 2: the Policy agent takes its stage from `inputs_ref["stage"]` when given."""

from __future__ import annotations

import sqlite3

import pytest
from synthetic.scenarios import build_scenario_a
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle
from tests.store.test_decisions import _proposal

from saakshya.agents.policy import agent as policy_agent
from saakshya.contracts.agent_io import AgentContext, AgentInput, Budget
from saakshya.contracts.enums import AgentName, AgentStatus
from saakshya.kernel.policy.contract_adapter import KernelPolicyEngine
from saakshya.orchestrator import policy_wiring
from saakshya.orchestrator.ports_stub import NotWiredFormulaPort
from saakshya.store import db, lifecycle
from saakshya.store.agent_writer import StoreAgentWriter
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.repos import proposals
from saakshya.store.repos.evidence import StoreEvidenceResolver

pytestmark = pytest.mark.unit


def _call(
    conn: sqlite3.Connection, clock: FakeClock, *, stage: str | None, with_proposal: bool
) -> tuple[AgentStatus, tuple[str, ...], frozenset[str]]:
    bundle = policy_wiring.load_active_bundle()
    case_id = seed_case_from_bundle(conn, clock, build_scenario_a(1)[0])
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    lifecycle.begin_run(conn, clock, case_id, 1, policy_hash=bundle.policy_hash, request_id="r")
    if with_proposal:
        with db.transaction(conn):
            proposals.insert_proposal(conn, _proposal(case_id=case_id), at=clock.now())
    resolver = StoreEvidenceResolver(conn)
    budget = Budget(max_tokens=0, max_llm_calls=0, max_wall_s=30)
    ctx = AgentContext(
        case=StoreCaseReader(conn, case_id=case_id, run_no=1),
        out=StoreAgentWriter(
            conn, clock, resolver, case_id=case_id, run_no=1, agent=AgentName.POLICY
        ),
        clock=clock,
        budget=budget,
        llm=None,
        resolver=resolver,
        formulas=NotWiredFormulaPort(),
        policy=KernelPolicyEngine(bundle),
    )
    inp = AgentInput(
        case_id=case_id,
        run_id=f"RUN-{case_id}-0001",
        run_no=1,
        agent=AgentName.POLICY,
        correlation_id="c",
        policy_hash=bundle.policy_hash,
        inputs_ref={} if stage is None else {"stage": stage},
        budget=budget,
        attempt=1,
    )
    out = policy_agent.make_run(bundle)(ctx, inp)
    written = frozenset(r.rule_id for r in ctx.case.policy_results())
    return out.status, out.missing, written


def _rules(stage: str) -> frozenset[str]:
    bundle = policy_wiring.load_active_bundle()
    return frozenset(r.rule_id for r in bundle.rules if r.stage.value == stage)


def test_a_given_pre_structuring_stage_beats_an_old_proposal(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    status, missing, written = _call(conn, clock, stage="PRE_STRUCTURING", with_proposal=True)
    assert status == AgentStatus.OK
    assert missing == (policy_agent.MISSING_PROPOSAL_STAGE,)
    assert written == _rules("PRE_STRUCTURING")


def test_a_given_proposal_stage_runs_pass_two_even_without_a_proposal(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    status, missing, written = _call(conn, clock, stage="PROPOSAL", with_proposal=False)
    assert status == AgentStatus.OK and missing == ()
    assert written == _rules("PROPOSAL")


@pytest.mark.parametrize(
    ("with_proposal", "expected"), [(False, "PRE_STRUCTURING"), (True, "PROPOSAL")]
)
def test_without_a_stage_it_is_still_read_from_the_store(
    conn: sqlite3.Connection, clock: FakeClock, with_proposal: bool, expected: str
) -> None:
    status, _, written = _call(conn, clock, stage=None, with_proposal=with_proposal)
    assert status == AgentStatus.OK and written == _rules(expected)


@pytest.mark.parametrize("bad", ["", "pass_2", "proposal", "PRE_STRUCTURING "])
def test_an_unknown_stage_fails_the_call_and_writes_nothing(
    conn: sqlite3.Connection, clock: FakeClock, bad: str
) -> None:
    status, _missing, written = _call(conn, clock, stage=bad, with_proposal=False)
    assert status == AgentStatus.FAILED and written == frozenset()
