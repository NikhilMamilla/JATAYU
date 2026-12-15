"""T-INT-30..: the `ctx.ingest` hook in the graph (W3 Row 3a, R-HK-01).

The orchestrator hands the ingestion port to the Intake node only; every other agent gets `None`
(CCR-001 item 11, Q9). The port here is a fake that records its calls: it proves the wiring, not the
real ingestion service (that comes with the store-backed ports)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator

import pytest
from synthetic.scenarios import build_scenario_a
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle

from saakshya.contracts.agent_io import AgentContext, AgentInput, AgentOutput
from saakshya.contracts.enums import AgentName, AgentStatus
from saakshya.contracts.ports import AgentFn, IngestionPort, IngestionReport
from saakshya.orchestrator import graph, registry
from saakshya.store import lifecycle
from saakshya.store.db import connect_and_migrate

pytestmark = pytest.mark.unit


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


class RecordingIngest:
    """An `IngestionPort` that records its calls and answers with an empty report."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, int]] = []

    def ingest_case(self, case_id: str, run_no: int) -> IngestionReport:
        self.calls.append((case_id, run_no))
        return IngestionReport(case_id=case_id, run_no=run_no, documents=(), signals=(), quality=())


def make_spy(name: AgentName, real: AgentFn, seen: dict[AgentName, object]) -> AgentFn:
    """Record the `ctx.ingest` this agent is given. Intake is replaced by a probe that calls the port if
    it has one and answers `ok`; every other agent is the registry's own, so the run behaves as today."""

    def spy(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
        seen[name] = ctx.ingest
        if name is not AgentName.INTAKE:
            return real(ctx, inp)
        if ctx.ingest is not None:
            ctx.ingest.ingest_case(inp.case_id, inp.run_no)
        return AgentOutput(
            case_id=inp.case_id,
            run_id=inp.run_id,
            agent=name,
            status=AgentStatus.OK,
            duration_ms=0,
        )

    return spy


def run_with_spies(
    conn: sqlite3.Connection, **graph_kwargs: object
) -> tuple[dict[AgentName, object], str]:
    """Run scenario A with every agent wrapped so it records the `ctx.ingest` it was given."""
    seen: dict[AgentName, object] = {}
    agents: dict[AgentName, AgentFn] = {
        name: make_spy(name, registry.resolve(name), seen)
        for name in AgentName
        if name is not AgentName.ORCHESTRATOR
    }
    clock = FakeClock()
    bundle, _label = build_scenario_a(1)
    case_id = seed_case_from_bundle(conn, clock, bundle)
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1",
        agents=agents,
        **graph_kwargs,  # type: ignore[arg-type]
    )
    return seen, case_id


def test_int_30_only_the_intake_node_gets_the_ingestion_port(conn: sqlite3.Connection) -> None:
    port = RecordingIngest()
    typed: IngestionPort = port  # mypy checks that the fake satisfies the port
    assert typed is port
    seen, case_id = run_with_spies(conn, ingest=port)
    assert seen[AgentName.INTAKE] is port
    others = {name: value for name, value in seen.items() if name is not AgentName.INTAKE}
    assert others, "the other agents must have run, or this test proves nothing"
    assert all(value is None for value in others.values()), others
    assert port.calls == [(case_id, 1)]  # once, for this case and this run


def test_int_31_without_a_port_intake_gets_none_as_before(conn: sqlite3.Connection) -> None:
    seen, _case_id = run_with_spies(conn)
    assert seen[AgentName.INTAKE] is None
    assert all(value is None for value in seen.values())
