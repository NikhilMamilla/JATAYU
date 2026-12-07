"""T-CR-50..53: the Credit-Risk agent is registered in the graph with the pinned scorecard (decision j, DECISIONS_LOG
47; each owner registers their own agent, D-8). Rishith. All data is synthetic, scenarios exactly as generated.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from synthetic.generator.bundle import CaseBundle
from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c
from tests.credit_risk.agent_helpers import FakeReader, RecordingWriter, agent_input, context
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle

from saakshya.agents.credit_risk import agent
from saakshya.contracts.enums import AgentName, AgentStatus
from saakshya.contracts.ports import AgentFn
from saakshya.orchestrator import graph, registry, scorecard_wiring, stub_agents
from saakshya.orchestrator import lifecycle as orch_lifecycle
from saakshya.store.db import connect_and_migrate
from saakshya.store.repos import risk_assessments

pytestmark = pytest.mark.unit

Builder = Callable[[int], tuple[CaseBundle, object]]


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


@pytest.mark.parametrize(
    "builder", [build_scenario_a, build_scenario_b, build_scenario_c], ids=["A", "B", "C"]
)
def test_t_cr_50_a_graph_run_writes_a_risk_assessment_pinned_to_the_scorecard(
    conn: sqlite3.Connection, builder: Builder
) -> None:
    """Before the registration the graph called the default `run`, which never writes a `RiskAssessment`."""
    clock = FakeClock()
    case_id = seed_case_from_bundle(conn, clock, builder(1)[0])
    orch_lifecycle.start_and_run(conn, clock, case_id, request_id="req-cr-50")
    assessment = risk_assessments.get_risk_assessment(conn, case_id, 1)
    assert assessment is not None
    assert assessment.scorecard_hash == agent.SCORECARD_V1_HASH
    assert (assessment.scorecard_id, assessment.scorecard_version) == ("SAAKSHYA_MSME", "1.1.0")


def test_t_cr_51_the_graph_resolves_the_scored_agent_not_the_default_run() -> None:
    fn = graph._credit_risk_run()
    assert fn is not agent.run
    out = fn(context(FakeReader(), RecordingWriter()), agent_input("CASE-X050"))
    assert "SCORECARD_NOT_WIRED" not in out.missing


@pytest.mark.parametrize(
    "content", [None, "factors: [unclosed", "CHANGED"], ids=["missing", "invalid", "changed"]
)
def test_t_cr_52_a_scorecard_that_cannot_be_pinned_fails_closed_inside_the_node(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, content: str | None
) -> None:
    path = tmp_path / "scorecard.yaml"
    if content == "CHANGED":
        real_text = scorecard_wiring.SCORECARD_PATH.read_text(encoding="utf-8")
        path.write_text(real_text.replace("min_scored_weight_pct: 80", "min_scored_weight_pct: 70"))
    elif content is not None:
        path.write_text(content, encoding="utf-8")
    monkeypatch.setattr(scorecard_wiring, "SCORECARD_PATH", path)
    writer = RecordingWriter()
    out = graph._credit_risk_run()(context(FakeReader(), writer), agent_input("CASE-X051"))
    assert out.status == AgentStatus.FAILED
    assert [e.code for e in out.errors] == ["SCORECARD_INVALID"]
    assert writer.findings == [] and writer.metrics == [] and writer.assessments == []


def test_t_cr_53_the_registry_is_asked_first_and_only_its_default_run_is_swapped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """After #107 the node selects through `graph._resolve`. The registry is still asked for Credit Risk, so a hook on
    `registry.resolve` (the kill-9 tests' kill point) fires; a caller's override still wins first."""
    default = graph._resolve(AgentName.CREDIT_RISK, None, None)
    assert default is not agent.run
    out = default(context(FakeReader(), RecordingWriter()), agent_input("CASE-X053"))
    assert "SCORECARD_NOT_WIRED" not in out.missing

    asked: list[AgentName] = []
    hook_fn = stub_agents.generic_fallback(AgentName.CREDIT_RISK)

    def hooked(name: AgentName) -> AgentFn:
        asked.append(name)
        return hook_fn

    monkeypatch.setattr(registry, "resolve", hooked)
    assert graph._resolve(AgentName.CREDIT_RISK, None, None) is hook_fn
    assert asked == [AgentName.CREDIT_RISK]

    override = stub_agents.generic_fallback(AgentName.CREDIT_RISK)
    assert (
        graph._resolve(AgentName.CREDIT_RISK, None, {AgentName.CREDIT_RISK: override}) is override
    )
    assert asked == [AgentName.CREDIT_RISK]  # the override is used without asking the registry
