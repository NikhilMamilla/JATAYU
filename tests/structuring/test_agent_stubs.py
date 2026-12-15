"""T-AGS-01..: the Structuring, Challenger and CAM Writer stubs, run against a real in-memory store
through the real writer and reader. They must do nothing visible (no fabricated output), never use
`ctx.llm`, never raise, and leave the store untouched."""

from __future__ import annotations

import importlib
import sqlite3
from collections.abc import Iterator

import pytest
from tests.finance import store_case
from tests.store.conftest import FakeClock

from saakshya.contracts.enums import AgentName, AgentStatus
from saakshya.store.db import connect_and_migrate

pytestmark = pytest.mark.unit


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


CASES = [
    ("structuring", AgentName.STRUCTURING),
    # CAM Writer is real since W2-SK-05; see T-CAM-150 and T-CAM-153
]


@pytest.mark.parametrize(("pkg", "agent"), CASES)
def test_t_ags_01_stub_is_inconclusive_and_writes_nothing(
    conn: sqlite3.Connection, clock: FakeClock, pkg: str, agent: AgentName
) -> None:
    module = importlib.import_module(f"saakshya.agents.{pkg}.agent")
    store_case.seed(conn, clock)
    out = module.run(store_case.context(conn, clock, agent), store_case.agent_input(agent))
    assert module.IS_STUB is True
    assert out.agent is agent
    assert out.status is AgentStatus.INCONCLUSIVE
    assert out.missing == ("AGENT_STUB",)
    assert out.errors == ()
    store_case.assert_nothing_written(conn, out)


def test_t_ags_03_the_bundle_stub_factory_run_behaves_as_the_stub(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    from saakshya.agents.structuring.agent import make_stub_run
    from saakshya.orchestrator import policy_wiring

    store_case.seed(conn, clock)
    run = make_stub_run(policy_wiring.load_active_bundle())
    out = run(
        store_case.context(conn, clock, AgentName.STRUCTURING),
        store_case.agent_input(AgentName.STRUCTURING),
    )
    assert out.agent is AgentName.STRUCTURING
    assert out.status is AgentStatus.INCONCLUSIVE
    assert out.missing == ("AGENT_STUB",)
    assert out.errors == ()
    store_case.assert_nothing_written(conn, out)


@pytest.mark.parametrize(("pkg", "agent"), CASES)
def test_t_ags_02_stub_is_deterministic_and_never_touches_the_llm(
    conn: sqlite3.Connection, clock: FakeClock, pkg: str, agent: AgentName
) -> None:
    module = importlib.import_module(f"saakshya.agents.{pkg}.agent")
    store_case.seed(conn, clock)
    ctx = store_case.context(conn, clock, agent)  # ctx.llm raises AssertionError if used
    inp = store_case.agent_input(agent)
    assert module.run(ctx, inp) == module.run(ctx, inp)
