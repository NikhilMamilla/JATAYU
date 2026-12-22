"""T-CHL-120..: cases that the item 19 and item 20 tests (T-CHL-100..115) do not cover.

Item 19, through the real store: a point the model raises again after the officer cleared it or
after it was retired, a store refusal while retiring, and a round with no items. Item 20: the empty
answer, the JSON schema the engine sends, and a recorded answer replayed through the real Ollama
engine over a fake HTTP layer (no network). Layer 2 stays off by default and advisory only."""

from __future__ import annotations

import dataclasses
import json
import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import pytest
from tests.challenger.test_challenger_retire import _contradiction, _two_evs
from tests.challenger.test_checklist import _bundle
from tests.challenger.test_critique import _critique, _item
from tests.orchestrator.conftest import FakeClock

from saakshya.agents.challenger import agent as challenger_agent
from saakshya.agents.challenger import critique
from saakshya.agents.challenger.critique_schema import CRITIQUE_SCHEMAS, ChallengerCritique
from saakshya.contracts.enums import AgentStatus, ObjectionStatus
from saakshya.contracts.llm import LLMRequest, LLMResult, ModelTier
from saakshya.contracts.objections import Objection
from saakshya.contracts.review import objection_blocks_approval
from saakshya.llm.fakes import FakeLLM
from saakshya.llm.ollama_client import ModelSpec, OllamaConfig, OllamaEngine
from saakshya.llm.registry import load_registry
from saakshya.store.db import connect_and_migrate
from saakshya.store.repos import objections as objection_repo

pytestmark = pytest.mark.unit

RECORDED = Path(__file__).parent / "recorded" / "critique_round_1.json"
EV_1 = "ev:3A9F1C:F:p001:r001"
EV_2 = "ev:3A9F1C:F:p001:r002"
DIGEST = "sha256:" + "ab" * 32
CASE = "CASE-CHL-0001"


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


def _second(ev: str) -> Any:
    first = _contradiction(ev)
    return first.model_copy(update={"finding_id": "F-CON-2"})


class Case:
    """One real-store case with two cited evidence ids, run through several Challenger rounds."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.ctx, self.inp, self.ev1, self.ev2, self.reader = _two_evs(conn, FakeClock())
        self.reader._kw["findings"] = (_contradiction(self.ev1), _second(self.ev2))
        self.conn = conn
        self.run = challenger_agent.make_run(_bundle(), critique=True)

    def round(self, llm: Any, ctx: Any = None) -> Any:
        return self.run(dataclasses.replace(ctx or self.ctx, llm=llm), self.inp)

    def say(self, *ev: str) -> Any:
        return self.round(FakeLLM([_critique(*(_item(ev_ids=(e,)) for e in ev))]))

    def model_rows(self) -> list[Objection]:
        return [o for o in self.reader.objections() if o.origin == "LLM"]


def _open(rows: list[Objection]) -> list[Objection]:
    return [o for o in rows if o.status is ObjectionStatus.OPEN]


def test_t_chl_120_a_round_with_no_items_retires_everything_raised_before(
    conn: sqlite3.Connection,
) -> None:
    case = Case(conn)
    case.say(case.ev1, case.ev2)
    assert len(_open(case.model_rows())) == 2
    out = case.round(FakeLLM([_critique()]))
    assert out.status is AgentStatus.OK and challenger_agent.MISSING_CRITIQUE not in out.missing
    assert _open(case.model_rows()) == []
    assert len(case.model_rows()) == 2  # kept as SUPERSEDED, not deleted


def test_t_chl_121_a_point_cleared_by_the_officer_and_raised_again_is_not_a_failure(
    conn: sqlite3.Connection,
) -> None:
    case = Case(conn)
    case.say(case.ev1)
    (row,) = case.model_rows()
    cleared = row.model_copy(
        update={
            "status": ObjectionStatus.CLEARED,
            "answer_text": "Reviewed with the applicant.",
            "answered_by": "officer-1",
            "answered_at": datetime(2026, 12, 22, tzinfo=UTC),
        }
    )
    objection_repo.replace_objection(conn, cleared, at=datetime(2026, 12, 22, tzinfo=UTC))
    out = case.say(case.ev1)  # the model raises the cleared point again
    assert out.status is AgentStatus.OK and out.errors == ()
    assert challenger_agent.MISSING_CRITIQUE not in out.missing
    assert {o.objection_id: o.status for o in case.model_rows()}[row.objection_id] is (
        ObjectionStatus.CLEARED
    )


def test_t_chl_122_a_retired_point_raised_again_is_not_a_failure(
    conn: sqlite3.Connection,
) -> None:
    case = Case(conn)
    case.say(case.ev1)
    (first,) = case.model_rows()
    case.say(case.ev2)  # retires the first
    out = case.say(case.ev1)  # the first point comes back
    assert out.status is AgentStatus.OK and out.errors == ()
    assert challenger_agent.MISSING_CRITIQUE not in out.missing
    assert not any(objection_blocks_approval(o) for o in case.model_rows())
    assert first.objection_id in {o.objection_id for o in case.model_rows()}


def test_t_chl_123_a_store_refusal_while_retiring_keeps_the_checklist_and_says_so(
    conn: sqlite3.Connection,
) -> None:
    case = Case(conn)
    case.say(case.ev1)
    real = case.ctx.out

    class Refuse:
        def write_objection(self, o: Objection) -> None:
            if o.status is ObjectionStatus.SUPERSEDED and o.origin == "LLM":
                raise RuntimeError("store said no")
            real.write_objection(o)

    out = case.round(
        FakeLLM([_critique(_item(ev_ids=(case.ev2,)))]), dataclasses.replace(case.ctx, out=Refuse())
    )
    assert out.status is AgentStatus.OK and out.errors == ()
    assert challenger_agent.MISSING_CRITIQUE in out.missing
    assert [o for o in out.objections if o.origin == "RULE"]  # the checklist stands


# --- item 20 --------------------------------------------------------------------------------


def _good() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(RECORDED.read_text())
    return data


def test_t_chl_124_an_empty_answer_is_valid() -> None:
    assert ChallengerCritique.model_validate({"items": []}, strict=True).items == []


def test_t_chl_125_the_json_schema_the_engine_sends_is_closed_and_complete() -> None:
    js = ChallengerCritique.model_json_schema()
    assert js["additionalProperties"] is False and set(js["properties"]) == {"items"}
    item = js["$defs"]["CritiqueItem"]
    assert item["additionalProperties"] is False
    assert (
        set(item["properties"]) == set(item["required"]) == {"code", "severity", "ev_ids", "text"}
    )


class _Server:
    """Serves the recorded text as the model's reply; the only URLs allowed are the two Ollama ones."""

    def __init__(self, content: str) -> None:
        self.content, self.chats = content, 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(
                200,
                json={"models": [{"name": "large:8b", "digest": DIGEST.removeprefix("sha256:")}]},
            )
        assert request.url.path == "/api/chat"
        self.chats += 1
        return httpx.Response(
            200,
            json={"message": {"content": self.content}, "prompt_eval_count": 5, "eval_count": 5},
        )


class _EngineLLM:
    """The real Ollama engine over a fake HTTP layer, shaped as the port the critique calls."""

    def __init__(self, server: _Server) -> None:
        spec = ModelSpec(name="large:8b", digest=DIGEST)
        cfg = OllamaConfig(
            base_url="http://ollama:11434", models={ModelTier.LARGE: spec, ModelTier.SMALL: spec}
        )
        self._engine = OllamaEngine(
            load_registry(), cfg, CRITIQUE_SCHEMAS, transport=httpx.MockTransport(server)
        )

    def generate_structured(self, req: LLMRequest) -> LLMResult:
        prepared = self._engine.prepare(req, structured=True)
        assert not isinstance(prepared, LLMResult), prepared
        return self._engine.run(prepared)


def _through_engine(content: str) -> tuple[Any, _Server]:
    server = _Server(content)
    out = critique.critique_objections(
        _EngineLLM(server),  # type: ignore[arg-type]
        case_id=CASE,
        run_no=1,
        claims_block="FINDING X",
        allowed_ev_ids=frozenset({EV_1, EV_2}),
        ev_owner={},
        checklist=(),
    )
    return out, server


def test_t_chl_126_a_recorded_answer_through_the_real_engine_replays_identically() -> None:
    (first, s1), (second, s2) = (
        _through_engine(RECORDED.read_text()),
        _through_engine(RECORDED.read_text()),
    )
    assert s1.chats == s2.chats == 1
    assert first.status == critique.STATUS_OK and len(first.objections) == 2
    assert [o.model_dump_json() for o in first.objections] == [
        o.model_dump_json() for o in second.objections
    ]
    assert [o.severity.value for o in first.objections] == ["MEDIUM", "LOW"]
    assert {o.code for o in first.objections} == {critique.ADVISORY_CODE}


def test_t_chl_127_an_answer_with_an_unknown_field_is_unusable_as_a_whole() -> None:
    data = _good()
    data["items"][0]["amount"] = 5
    out, _ = _through_engine(json.dumps(data))
    assert out.status == critique.STATUS_UNAVAILABLE and out.objections == ()


def test_t_chl_128_a_cleared_point_raised_again_does_not_stop_a_new_point_in_the_same_round(
    conn: sqlite3.Connection,
) -> None:
    case = Case(conn)
    case.say(case.ev1)
    (row,) = case.model_rows()
    cleared = row.model_copy(
        update={
            "status": ObjectionStatus.CLEARED,
            "answer_text": "Reviewed with the applicant.",
            "answered_by": "officer-1",
            "answered_at": datetime(2026, 12, 22, tzinfo=UTC),
        }
    )
    objection_repo.replace_objection(conn, cleared, at=datetime(2026, 12, 22, tzinfo=UTC))
    out = case.say(case.ev1, case.ev2)  # the cleared point again, and a new one
    assert out.status is AgentStatus.OK and challenger_agent.MISSING_CRITIQUE not in out.missing
    by_ev = {o.ev_ids: o.status for o in case.model_rows()}
    assert by_ev[(case.ev1,)] is ObjectionStatus.CLEARED  # the officer's answer stands
    assert by_ev[(case.ev2,)] is ObjectionStatus.OPEN  # the new point is still raised
    assert all(o.ev_ids == (case.ev2,) for o in out.objections if o.origin == "LLM")


def test_t_chl_129_the_same_open_point_raised_again_is_still_a_silent_no_op(
    conn: sqlite3.Connection,
) -> None:
    case = Case(conn)
    case.say(case.ev1)
    before = {o.objection_id: o for o in case.model_rows()}
    out = case.say(case.ev1)
    assert out.status is AgentStatus.OK and challenger_agent.MISSING_CRITIQUE not in out.missing
    assert {o.objection_id: o for o in case.model_rows()} == before
