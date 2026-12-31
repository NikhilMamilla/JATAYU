"""T-CAM-150..: the real CAM Writer through the real graph (W2-SK-05 part 4). A, B and C each get
one `CamVersion` with the real agents and the real Policy; zero model calls; replay writes nothing
new; changed facts get the next version number."""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterator
from typing import Any, cast

import pytest
from synthetic.generator.cli import _BUILDERS
from tests.finance.store_case import ExplodingLLM
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle
from tests.policy.test_policy_agent import _bundle

from saakshya.agents.cam_writer import agent as cam_agent
from saakshya.agents.cam_writer.verifier import PLACEHOLDER_RE
from saakshya.contracts.agent_io import AgentContext, AgentInput, Budget
from saakshya.contracts.cam import compute_cam_hash
from saakshya.contracts.enums import AgentName, AgentStatus, CaseStatus
from saakshya.contracts.state import CaseState
from saakshya.kernel.finance.registry import KernelFormulaPort
from saakshya.orchestrator import graph
from saakshya.store import db, lifecycle
from saakshya.store.agent_writer import StoreAgentWriter
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.db import connect_and_migrate
from saakshya.store.repos import cases
from saakshya.store.repos.evidence import StoreEvidenceResolver

pytestmark = pytest.mark.unit

SCENARIOS = ["A_clean", "B_circular", "C_hidden_instruction"]


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


def _run_graph(conn: sqlite3.Connection, clock: FakeClock, name: str) -> tuple[str, CaseState]:
    bundle, _label = _BUILDERS[name](1)
    case_id = seed_case_from_bundle(conn, clock, bundle)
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
    return case_id, state


def _call_agent(conn: sqlite3.Connection, clock: FakeClock, case_id: str):  # type: ignore[no-untyped-def]
    """Call the agent directly with a context whose `llm` fails the test if it is touched."""
    resolver = StoreEvidenceResolver(conn)
    ctx = AgentContext(
        case=StoreCaseReader(conn, case_id=case_id, run_no=1),
        out=StoreAgentWriter(
            conn, clock, resolver, case_id=case_id, run_no=1, agent=AgentName.CAM_WRITER
        ),
        clock=clock,
        budget=Budget(max_tokens=0, max_llm_calls=0, max_wall_s=60),
        llm=cast(Any, ExplodingLLM()),
        resolver=resolver,
        formulas=KernelFormulaPort(),
        policy=cast(Any, object()),
    )
    inp = AgentInput(
        case_id=case_id,
        run_id=f"RUN-{case_id}-0001",
        run_no=1,
        agent=AgentName.CAM_WRITER,
        correlation_id="corr-2",
        policy_hash="a" * 64,
        budget=Budget(max_tokens=0, max_llm_calls=0, max_wall_s=60),
        attempt=1,
    )
    return cam_agent.run(ctx, inp)


def test_t_cam_150_the_agent_is_real_and_marked_so() -> None:
    assert cam_agent.IS_STUB is False and cam_agent.AGENT is AgentName.CAM_WRITER


@pytest.mark.parametrize("name", SCENARIOS)
def test_t_cam_151_each_scenario_gets_one_verified_cam_through_the_real_graph(
    conn: sqlite3.Connection, name: str
) -> None:
    clock = FakeClock()
    case_id, state = _run_graph(conn, clock, name)
    assert state.status == CaseStatus.AWAITING_APPROVAL and state.errors == ()
    versions = StoreCaseReader(conn, case_id=case_id, run_no=1).cam_versions()
    assert len(versions) == 1
    cam = versions[0]
    assert cam.version_no == 1 and cam.sentences and cam.cam_hash == compute_cam_hash(cam)
    assert cam.fallback_used is False and cam.deleted_count == 0
    for sentence in cam.sentences:
        assert "{" not in sentence.rendered_text
        assert not re.search(r"\d", PLACEHOLDER_RE.sub("", sentence.template))  # no stray figure


def test_t_cam_152_the_same_case_twice_gives_the_same_cam_hash() -> None:
    hashes = []
    for _ in range(2):
        connection = connect_and_migrate(":memory:")
        try:
            case_id, _state = _run_graph(connection, FakeClock(), "B_circular")
            (cam,) = StoreCaseReader(connection, case_id=case_id, run_no=1).cam_versions()
            hashes.append(cam.cam_hash)
        finally:
            connection.close()
    assert hashes[0] == hashes[1]


def test_t_cam_153_a_rerun_on_unchanged_facts_writes_nothing_and_never_uses_the_model(
    conn: sqlite3.Connection,
) -> None:
    clock = FakeClock()
    case_id, _state = _run_graph(conn, clock, "A_clean")
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    before = reader.cam_versions()
    out = _call_agent(conn, clock, case_id)  # ctx.llm explodes if touched
    assert out.status == AgentStatus.OK and out.errors == ()
    assert reader.cam_versions() == before  # replay: nothing new


def test_t_cam_154_changed_facts_write_the_next_version(conn: sqlite3.Connection) -> None:
    clock = FakeClock()
    case_id, _state = _run_graph(conn, clock, "B_circular")
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    (first,) = reader.cam_versions()
    # a HARD objection can never be cleared by an answer, so take an overridable one
    objection = next(o for o in reader.objections() if o.blocker_class.value == "OVERRIDABLE")
    lifecycle.answer_objection(  # the officer answers one objection: the facts change
        conn,
        clock,
        objection_id=objection.objection_id,
        answer_text="Checked with the borrower.",
        answered_by="officer-1",
        request_id="req-9",
    )
    at = clock.now()
    with db.transaction(conn):  # only a running run may write a memo, so the run is running again
        cases.update_run_status(conn, case_id=case_id, run_no=1, status="RUNNING", at=at)
        cases.update_case_status(
            conn, case_id=case_id, status=CaseStatus.RUNNING, current_run_no=1, at=at
        )
    out = _call_agent(conn, clock, case_id)
    assert out.status == AgentStatus.OK
    versions = reader.cam_versions()
    assert [v.version_no for v in versions] == [1, 2]
    assert versions[1].cam_hash != first.cam_hash
    assert any(
        "Answered in writing by the officer" in s.rendered_text for s in versions[1].sentences
    )
