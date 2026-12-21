"""T-CHL-110..: the `ChallengerCritique` schema class and a replay of a recorded model answer
(hardening item 20, W3-SK-01b). No network: a scripted engine stands in for the model."""

from __future__ import annotations

import socket
from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import ValidationError
from tests.challenger.test_critique import ALLOWED, CASE, _critique, _item

from saakshya.agents.challenger import critique
from saakshya.agents.challenger.critique_schema import CRITIQUE_SCHEMAS, ChallengerCritique
from saakshya.contracts.agent_io import Budget
from saakshya.contracts.llm import LLMResult
from saakshya.llm.budgeted import BudgetedLLM, Prepared
from saakshya.llm.fakes import FakeLLMCache, FakeLLMCallLog, failed
from saakshya.llm.registry import load_registry

pytestmark = pytest.mark.unit


def test_t_chl_110_the_shape_the_prompt_asks_for_validates() -> None:
    parsed = ChallengerCritique.model_validate(
        {"items": [_item(), _item(severity="LOW")]}, strict=True
    )
    assert [i.code for i in parsed.items] == [critique.ADVISORY_CODE] * 2
    assert (
        parsed.items[0].ev_ids and parsed.model_dump(mode="json")["items"][1]["severity"] == "LOW"
    )


def test_t_chl_111_unknown_fields_are_refused_at_both_levels() -> None:
    with pytest.raises(ValidationError):
        ChallengerCritique.model_validate({"items": [], "verdict": "APPROVE"}, strict=True)
    with pytest.raises(ValidationError):
        ChallengerCritique.model_validate({"items": [{**_item(), "amount": 5}]}, strict=True)


def test_t_chl_112_the_classes_are_frozen() -> None:
    parsed = ChallengerCritique.model_validate({"items": [_item()]}, strict=True)
    with pytest.raises(ValidationError):
        parsed.items = []
    with pytest.raises(ValidationError):
        parsed.items[0].code = "OTHER"


@pytest.mark.parametrize(
    "bad",
    [
        {},
        {"items": "none"},
        {"items": [{"code": "LLM_ADVISORY", "severity": "MEDIUM", "text": "x"}]},
        {"items": [{**_item(), "ev_ids": "ev:1"}]},
        {"items": [{**_item(), "severity": 3}]},
    ],
)
def test_t_chl_113_a_wrong_shape_is_refused(bad: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        ChallengerCritique.model_validate(bad, strict=True)


def test_t_chl_114_the_schema_is_registered_under_the_name_the_prompt_declares() -> None:
    assert {critique.SCHEMA_NAME: ChallengerCritique} == CRITIQUE_SCHEMAS
    spec = load_registry().get(critique.PROMPT_ID, critique.PROMPT_VERSION)
    assert spec.schema_name == critique.SCHEMA_NAME


class _RecordedEngine:
    """Answers with one recorded result; counts how often the 'model' really runs."""

    def __init__(self, result: LLMResult) -> None:
        self.result = result
        self.runs = 0

    def prepare(self, req: Any, *, structured: bool) -> Prepared:
        return Prepared(
            prompt_text=f"{req.prompt_id} {sorted(req.variables.items())}",
            prompt_hash="a" * 64,
            schema={"name": req.schema_name},
            options={"temperature": 0, "seed": 42},
            model_digest="sha256:recorded",
            max_tokens=req.max_tokens,
            tier=req.tier,
        )

    def run(self, prepared: Prepared) -> LLMResult:
        self.runs += 1
        return self.result


class _Clock:
    def now(self) -> datetime:
        return datetime(2026, 12, 21, 9, 0, tzinfo=UTC)


def _port(engine: _RecordedEngine, cache: FakeLLMCache, *, replay: bool) -> BudgetedLLM:
    return BudgetedLLM(
        engine,
        Budget(max_tokens=2000, max_llm_calls=3, max_wall_s=60),
        cache,
        FakeLLMCallLog(),
        _Clock(),
        replay_only=replay,
    )


def _ask(port: BudgetedLLM) -> critique.CritiqueOutcome:
    return critique.critique_objections(
        port,
        case_id=CASE,
        run_no=1,
        claims_block="FINDING X",
        allowed_ev_ids=ALLOWED,
        ev_owner={},
        checklist=(),
    )


def test_t_chl_115_a_recorded_answer_replays_to_identical_objections_with_no_network(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorded = _critique(_item(), _item(severity="LOW", ev_ids=("ev:ZZ",)))  # one is dropped
    # the recorded answer is itself valid under the schema
    ChallengerCritique.model_validate(recorded.parsed_json, strict=True)
    cache = FakeLLMCache()
    live = _RecordedEngine(recorded)
    first = _ask(_port(live, cache, replay=False))

    def no_network(*_a: object, **_k: object) -> None:
        raise AssertionError("replay must not open a socket")

    monkeypatch.setattr(socket.socket, "connect", no_network)
    dead = _RecordedEngine(failed())  # would fail if it ever ran
    again = _ask(_port(dead, cache, replay=True))

    assert live.runs == 1 and dead.runs == 0
    assert first.objections and again.objections == first.objections
    assert (again.status, again.dropped) == (first.status, first.dropped)
