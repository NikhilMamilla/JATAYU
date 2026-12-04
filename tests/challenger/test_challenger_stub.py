"""T-CHL-90..92: the Challenger stub, run against a real in-memory store through the real writer
and reader. It must do nothing visible (no fabricated objection), never use `ctx.llm`, never raise,
and leave the store untouched. Numbers T-CHL-01..11 are reserved for the checklist rows."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator

import pytest
from tests.finance import store_case
from tests.store.conftest import FakeClock

from saakshya.agents.challenger import agent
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


def test_t_chl_90_stub_is_inconclusive_and_writes_nothing(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    store_case.seed(conn, clock)
    out = agent.run(
        store_case.context(conn, clock, AgentName.CHALLENGER),
        store_case.agent_input(AgentName.CHALLENGER),
    )
    assert agent.IS_STUB is True
    assert out.agent is AgentName.CHALLENGER
    assert out.status is AgentStatus.INCONCLUSIVE
    assert out.missing == ("AGENT_STUB",)
    assert out.errors == ()
    assert out.llm_calls == ()
    store_case.assert_nothing_written(conn, out)


def test_t_chl_91_stub_is_deterministic_and_never_touches_the_llm(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    store_case.seed(conn, clock)
    ctx = store_case.context(conn, clock, AgentName.CHALLENGER)  # ctx.llm raises if used
    inp = store_case.agent_input(AgentName.CHALLENGER)
    assert agent.run(ctx, inp) == agent.run(ctx, inp)


def test_t_chl_92_the_registry_resolves_the_challenger_to_this_run() -> None:
    from saakshya.orchestrator import registry

    assert registry.resolve(AgentName.CHALLENGER) is agent.run
