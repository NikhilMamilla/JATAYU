"""T-INT-90..94: the Intake stub, run against a real in-memory store through the real writer and
reader. It must do nothing visible (no invented document, finding, metric or evidence id), never use
`ctx.llm` or `ctx.ingest`, never raise, and leave the store untouched. Numbers below 90 are reserved
for the real Intake (Week 2)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator

import pytest
from tests.finance import store_case
from tests.store.conftest import FakeClock

from saakshya.agents.intake import agent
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


def test_t_int_90_stub_is_inconclusive_and_writes_nothing(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    store_case.seed(conn, clock)
    out = agent.run(
        store_case.context(conn, clock, AgentName.INTAKE),
        store_case.agent_input(AgentName.INTAKE),
    )
    assert out.agent is AgentName.INTAKE
    assert out.status is AgentStatus.INCONCLUSIVE
    assert out.missing == ("AGENT_STUB",)
    assert out.errors == ()
    assert out.findings == ()
    store_case.assert_nothing_written(conn, out)


def test_t_int_91_is_marked_a_stub() -> None:
    assert agent.IS_STUB is True
    assert "STUB" in (agent.__doc__ or "")


def test_t_int_92_never_raises_on_an_empty_case(conn: sqlite3.Connection, clock: FakeClock) -> None:
    # Nothing seeded: no case, no documents. The stub reads nothing, so it still answers honestly.
    out = agent.run(
        store_case.context(conn, clock, AgentName.INTAKE),
        store_case.agent_input(AgentName.INTAKE),
    )
    assert out.status is AgentStatus.INCONCLUSIVE
    assert out.missing == ("AGENT_STUB",)
    assert out.findings == () and out.metrics == () and out.messages == ()


def test_t_int_93_stub_is_deterministic_and_never_touches_the_llm(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    store_case.seed(conn, clock)
    ctx = store_case.context(conn, clock, AgentName.INTAKE)  # ctx.llm raises if used
    inp = store_case.agent_input(AgentName.INTAKE)
    assert agent.run(ctx, inp) == agent.run(ctx, inp)


def test_t_int_94_the_registry_resolves_intake_to_this_run() -> None:
    from saakshya.orchestrator import registry

    assert registry.resolve(AgentName.INTAKE) is agent.run
