"""T-LLM-160..: the replay corpus for CI (W2-SK-08). A recorded Challenger critique answer, one per
scenario A, B and C, is kept in `tests/llm/replay_corpus/critique_replay_v1.json` keyed by the real
cache key. A replay-only `BudgetedLLM` over the real prompt registry answers from it: no model call,
no network, no budget, identical objections every time.

What the corpus is: the answers are SCRIPTED (synthetic, see the file's `source` field), not a real
model's output. The replay mechanism is what is proved here; recording a real model with the same
recorder is PLANNED. If a prompt, the claims format or a scenario changes, the key changes, the
replay misses (E-LLM-001, never a silent model call) and `test_t_llm_165` says to re-record:
`python -m tests.llm.replay_corpus.record`."""

from __future__ import annotations

import json
import re
import socket
import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from tests.llm.replay_corpus import record

from saakshya.agents.challenger import critique
from saakshya.agents.challenger.critique_schema import ChallengerCritique
from saakshya.contracts.agent_io import Budget
from saakshya.contracts.llm import CachedResponse, LLMStatus
from saakshya.llm.budgeted import BudgetedLLM
from saakshya.llm.error_codes import E_LLM_UNREACHABLE
from saakshya.llm.fakes import FakeLLMCache, FakeLLMCallLog
from saakshya.store.db import connect_and_migrate

pytestmark = pytest.mark.unit


class _Clock:
    def now(self) -> datetime:
        return datetime(2026, 12, 22, 9, 0, tzinfo=UTC)


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_a: object, **_k: object) -> None:
        raise AssertionError("replay must not open a socket")

    monkeypatch.setattr(socket.socket, "connect", refuse)


def _corpus() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(record.CORPUS_PATH.read_text(encoding="utf-8"))
    return data


def _replay_port(*, calls: int = 1, tokens: int = 2000) -> tuple[BudgetedLLM, FakeLLMCallLog, Any]:
    cache = FakeLLMCache()
    for entry in _corpus()["entries"]:
        cache.store[entry["key"]] = CachedResponse.model_validate(entry["response"])
    engine = record.NoRunEngine()
    log = FakeLLMCallLog()
    budget = Budget(max_tokens=tokens, max_llm_calls=calls, max_wall_s=60)
    return BudgetedLLM(engine, budget, cache, log, _Clock(), replay_only=True), log, engine


def _ask(port: BudgetedLLM, inputs: record.Inputs) -> critique.CritiqueOutcome:
    return critique.run_critique(
        port,
        case_id=inputs.case_id,
        run_no=1,
        findings=inputs.findings,
        metrics=inputs.metrics,
        policy_results=inputs.policy_results,
        checklist=inputs.checklist,
    )


def test_t_llm_160_the_corpus_has_one_well_formed_entry_per_scenario() -> None:
    corpus = _corpus()
    assert corpus["format"] == 1 and "scripted" in corpus["source"]
    assert [e["scenario"] for e in corpus["entries"]] == list(record.SCENARIOS)
    for entry in corpus["entries"]:
        assert re.fullmatch(r"[0-9a-f]{64}", entry["key"])
        answer = CachedResponse.model_validate(entry["response"]).parsed_json
        ChallengerCritique.model_validate(answer, strict=True)  # a valid critique answer
    assert len({e["key"] for e in corpus["entries"]}) == 3


@pytest.mark.parametrize("scenario", record.SCENARIOS)
def test_t_llm_161_a_recorded_run_replays_to_the_recorded_objections_with_no_model_call(
    conn: sqlite3.Connection, scenario: str
) -> None:
    entry = next(e for e in _corpus()["entries"] if e["scenario"] == scenario)
    inputs = record.scenario_inputs(conn, scenario)
    port, log, engine = _replay_port()
    outcome = _ask(port, inputs)
    assert outcome.status == critique.STATUS_OK
    assert [o.objection_id for o in outcome.objections] == entry["objection_ids"]
    assert engine.runs == 0
    assert [c.cached for c in port.calls] == [True] and port.calls[0].status is LLMStatus.OK
    assert port.calls[0].tokens_in == 0 and port.calls[0].tokens_out == 0
    assert len(log.calls) == 1


@pytest.mark.parametrize("scenario", record.SCENARIOS)
def test_t_llm_162_replaying_twice_gives_byte_identical_objections(
    conn: sqlite3.Connection, scenario: str
) -> None:
    inputs = record.scenario_inputs(conn, scenario)
    first = _ask(_replay_port()[0], inputs)
    second = _ask(_replay_port()[0], inputs)
    assert [o.model_dump_json() for o in first.objections] == [
        o.model_dump_json() for o in second.objections
    ]
    assert (first.status, first.dropped, first.replaced) == (
        second.status,
        second.dropped,
        second.replaced,
    )


def test_t_llm_163_a_replay_needs_no_budget_because_no_model_runs(
    conn: sqlite3.Connection,
) -> None:
    inputs = record.scenario_inputs(conn, "A_clean")
    port, _, engine = _replay_port(calls=0, tokens=0)
    outcome = _ask(port, inputs)
    assert outcome.status == critique.STATUS_OK and outcome.objections and engine.runs == 0


def test_t_llm_164_a_changed_case_misses_the_corpus_and_never_reaches_a_model(
    conn: sqlite3.Connection,
) -> None:
    inputs = record.scenario_inputs(conn, "A_clean")
    changed = inputs.without_first_finding()
    port, log, engine = _replay_port()
    outcome = _ask(port, changed)
    assert outcome.status == critique.STATUS_UNAVAILABLE and outcome.objections == ()
    assert engine.runs == 0
    assert (
        port.calls[0].status is LLMStatus.FAILED and port.calls[0].error_code == E_LLM_UNREACHABLE
    )
    assert port.calls[0].cached is False and len(log.calls) == 1


def test_t_llm_165_the_corpus_file_is_exactly_what_the_recorder_produces(
    conn: sqlite3.Connection,
) -> None:
    """If this fails, a prompt, the claims format or a scenario changed: run
    `python -m tests.llm.replay_corpus.record` and commit the new file."""
    assert record.build_corpus() == record.CORPUS_PATH.read_text(encoding="utf-8")
