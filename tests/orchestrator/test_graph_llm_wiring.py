"""T-ORC-LLM-01..: W3-SK-04, the model path in the graph. OFF by default.

`graph.run_once` takes two optional arguments, `llm_for` (a function from an agent name to an
`LLMPort`) and `challenger_critique` (default False). A model reaches the Challenger only when
BOTH are given; no other agent ever gets one; with neither, `ctx.llm` is None for every agent, as
before. The model is advisory: whatever it says, the case reaches the same state and the rule
objections are the same. Only fake clients are used here and a socket guard proves no network."""

from __future__ import annotations

import inspect
import json
import socket
import sqlite3
from datetime import UTC, datetime
from typing import Any

import pytest
from synthetic.generator.cli import _BUILDERS
from tests.llm.replay_corpus import record
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle
from tests.orchestrator.scripted import NON_ORCHESTRATOR, Call, scripted
from tests.policy.test_policy_agent import _bundle

from saakshya.agents.challenger import agent as challenger_agent
from saakshya.agents.challenger import critique
from saakshya.contracts.agent_io import Budget
from saakshya.contracts.enums import AgentName, CaseStatus, ObjectionStatus
from saakshya.contracts.llm import CachedResponse
from saakshya.contracts.review import objection_blocks_approval
from saakshya.llm.budgeted import BudgetedLLM
from saakshya.llm.fakes import FakeLLM, FakeLLMCache, FakeLLMCallLog, failed, ok_json
from saakshya.orchestrator import graph
from saakshya.store import lifecycle
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.db import connect_and_migrate

pytestmark = pytest.mark.unit


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_a: object, **_k: object) -> None:
        raise AssertionError("the graph tests must not open a socket")

    monkeypatch.setattr(socket.socket, "connect", refuse)


def _start(conn: sqlite3.Connection, clock: FakeClock, name: str) -> str:
    bundle, _ = _BUILDERS[name](1)
    case_id = seed_case_from_bundle(conn, clock, bundle)
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    return case_id


def _run(conn: sqlite3.Connection, clock: FakeClock, case_id: str, **kw: Any) -> Any:
    return graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1",
        **kw,
    )


def _spies(seen: list[tuple[AgentName, Any]]) -> dict[AgentName, Any]:
    calls: list[Call] = []
    return {
        a: scripted(a, calls, act=lambda ctx, inp, n, a=a: seen.append((a, ctx.llm)))
        for a in NON_ORCHESTRATOR
    }


def test_t_orc_llm_01_by_default_no_agent_gets_a_model_and_the_arguments_default_off() -> None:
    params = inspect.signature(graph.run_once).parameters
    assert params["llm_for"].default is None and params["challenger_critique"].default is False
    assert "ollama" not in inspect.getsource(graph).lower()  # the graph never builds an engine


def test_t_orc_llm_02_with_no_wiring_every_agent_context_has_llm_none(
    conn: sqlite3.Connection,
) -> None:
    clock, seen = FakeClock(), []
    case_id = _start(conn, clock, "A_clean")
    _run(conn, clock, case_id, agents=_spies(seen))
    assert seen and all(llm is None for _, llm in seen)


@pytest.mark.parametrize("which", ["factory_only", "switch_only"])
def test_t_orc_llm_03_one_half_of_the_wiring_is_not_enough(
    conn: sqlite3.Connection, which: str
) -> None:
    clock, seen, asked = FakeClock(), [], []

    def factory(agent: AgentName) -> Any:
        asked.append(agent)
        return FakeLLM([])

    case_id = _start(conn, clock, "A_clean")
    kw = {"llm_for": factory} if which == "factory_only" else {"challenger_critique": True}
    _run(conn, clock, case_id, agents=_spies(seen), **kw)
    assert all(llm is None for _, llm in seen) and asked == []


def test_t_orc_llm_04_only_the_challenger_gets_a_model_and_one_port_per_call(
    conn: sqlite3.Connection,
) -> None:
    clock, seen, asked = FakeClock(), [], []
    ports: list[FakeLLM] = []

    def factory(agent: AgentName) -> Any:
        asked.append(agent)
        ports.append(FakeLLM([]))
        return ports[-1]

    case_id = _start(conn, clock, "A_clean")
    _run(conn, clock, case_id, agents=_spies(seen), llm_for=factory, challenger_critique=True)
    by_agent = dict(seen)
    assert by_agent[AgentName.CHALLENGER] is ports[0]
    assert all(llm is None for a, llm in seen if a is not AgentName.CHALLENGER)
    assert asked == [AgentName.CHALLENGER] * len(ports) and len(ports) >= 1


def _layer1_ids(conn: sqlite3.Connection, case_id: str) -> list[str]:
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    return sorted(o.objection_id for o in reader.objections() if o.origin == "RULE")


def _model_rows(conn: sqlite3.Connection, case_id: str) -> list[Any]:
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    return [o for o in reader.objections() if o.origin == "LLM"]


def _real_run(conn: sqlite3.Connection, name: str, **kw: Any) -> tuple[str, Any]:
    clock = FakeClock()
    case_id = _start(conn, clock, name)
    state = _run(conn, clock, case_id, policy_bundle=_bundle(), **kw)
    return case_id, state


def _allowed_ev(conn: sqlite3.Connection, case_id: str) -> list[str]:
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    claims = critique.build_claims(
        findings=reader.findings(),
        metrics=reader.metrics(),
        policy_results=reader.policy_results(),
        objections=[o for o in reader.objections() if o.origin == "RULE"],
    )
    return sorted(claims.allowed_ev_ids)


def test_t_orc_llm_05_a_scripted_model_adds_advisory_objections_and_changes_nothing_else() -> None:
    off, on = connect_and_migrate(":memory:"), connect_and_migrate(":memory:")
    try:
        off_id, off_state = _real_run(off, "A_clean")
        # find a cited evidence id from the OFF run's claims: same case, same ids
        ev = _allowed_ev(off, off_id)[0]
        answer = {
            "items": [
                {
                    "code": critique.ADVISORY_CODE,
                    "severity": "MEDIUM",
                    "ev_ids": [ev],
                    "text": "The cited records look thin for the claim made.",
                }
            ]
        }
        ports: list[FakeLLM] = []

        def factory(_a: AgentName) -> Any:
            ports.append(FakeLLM([ok_json(answer)] * 3))
            return ports[-1]

        on_id, on_state = _real_run(on, "A_clean", llm_for=factory, challenger_critique=True)
        assert (on_state.status, on_state.errors) == (off_state.status, off_state.errors)
        assert on_state.status is CaseStatus.AWAITING_APPROVAL
        assert _layer1_ids(on, on_id) == _layer1_ids(off, off_id)
        assert _model_rows(off, off_id) == []
        rows = _model_rows(on, on_id)
        assert len(rows) == 1 and rows[0].code == critique.ADVISORY_CODE
        assert rows[0].status is ObjectionStatus.OPEN and not objection_blocks_approval(rows[0])
    finally:
        off.close()
        on.close()


def test_t_orc_llm_06_a_dead_model_leaves_the_run_and_the_rule_objections_unchanged() -> None:
    off, on = connect_and_migrate(":memory:"), connect_and_migrate(":memory:")
    try:
        off_id, off_state = _real_run(off, "B_circular")
        on_id, on_state = _real_run(
            on,
            "B_circular",
            llm_for=lambda _a: FakeLLM([failed()] * 5),
            challenger_critique=True,
        )
        assert (on_state.status, on_state.errors) == (off_state.status, off_state.errors)
        assert _layer1_ids(on, on_id) == _layer1_ids(off, off_id)
        assert _model_rows(on, on_id) == []
    finally:
        off.close()
        on.close()


def test_t_orc_llm_07_a_factory_that_raises_cannot_fail_the_run() -> None:
    off, on = connect_and_migrate(":memory:"), connect_and_migrate(":memory:")

    def broken(_a: AgentName) -> Any:
        raise RuntimeError("no engine")

    try:
        off_id, off_state = _real_run(off, "A_clean")
        on_id, on_state = _real_run(on, "A_clean", llm_for=broken, challenger_critique=True)
        assert (on_state.status, on_state.errors) == (off_state.status, off_state.errors)
        assert _layer1_ids(on, on_id) == _layer1_ids(off, off_id)
    finally:
        off.close()
        on.close()


def _replay_port(_agent: AgentName) -> BudgetedLLM:
    cache = FakeLLMCache()
    for entry in json.loads(record.CORPUS_PATH.read_text(encoding="utf-8"))["entries"]:
        cache.store[entry["key"]] = CachedResponse.model_validate(entry["response"])

    class _Clock:
        def now(self) -> datetime:
            return datetime(2026, 12, 22, 9, 0, tzinfo=UTC)

    return BudgetedLLM(
        record.NoRunEngine(),
        Budget(max_tokens=0, max_llm_calls=0, max_wall_s=60),
        cache,
        FakeLLMCallLog(),
        _Clock(),
        replay_only=True,
    )


def test_t_orc_llm_08_the_recorded_corpus_replays_through_the_whole_graph_with_no_model() -> None:
    """Scenario A through the real graph, the replay-only port from the CI corpus (W2-SK-08)."""
    first, second = connect_and_migrate(":memory:"), connect_and_migrate(":memory:")
    try:
        id_1, _ = _real_run(first, "A_clean", llm_for=_replay_port, challenger_critique=True)
        id_2, _ = _real_run(second, "A_clean", llm_for=_replay_port, challenger_critique=True)
        rows_1, rows_2 = _model_rows(first, id_1), _model_rows(second, id_2)
        assert len(rows_1) == 1 and [o.model_dump_json() for o in rows_1] == [
            o.model_dump_json() for o in rows_2
        ]
        entry = next(
            e
            for e in json.loads(record.CORPUS_PATH.read_text())["entries"]
            if e["scenario"] == "A_clean"
        )
        assert [o.objection_id for o in rows_1] == entry["objection_ids"]
    finally:
        first.close()
        second.close()


def test_t_orc_llm_09_the_challenger_factory_honours_the_off_switch() -> None:
    """`make_run(critique=False)` is what the graph builds unless the switch is on."""
    assert inspect.signature(challenger_agent.make_run).parameters["critique"].default is False
