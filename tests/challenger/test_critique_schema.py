"""T-CHL-140..: hardening item 20. The `ChallengerCritique` schema the critique prompt names, and a
replay test: a recorded model answer, with no network, becomes the same objections every time.

The schema is the shape of the model's JSON only. What the items may say is still decided by
`critique.py` (code allowlist, evidence ids, severity cap, text checks)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import ValidationError

from saakshya.agents.challenger import critique
from saakshya.contracts.llm import LLMRequest, LLMResult, LLMStatus, ModelTier
from saakshya.llm.ollama_client import ModelSpec, OllamaConfig, OllamaEngine
from saakshya.llm.registry import load_registry

pytestmark = pytest.mark.unit

RECORDED = Path(__file__).parent / "recorded" / "critique_round_1.json"
EV_1 = "ev:3A9F1C:F:p001:r001"
EV_2 = "ev:3A9F1C:F:p001:r002"
DIGEST = "sha256:" + "ab" * 32
CASE = "CASE-CHL-0001"


def _schema() -> Any:
    return critique.ChallengerCritique


def _good() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(RECORDED.read_text())
    return data


def test_t_chl_140_the_schema_is_named_as_the_prompt_names_it() -> None:
    assert critique.SCHEMA_NAME == "ChallengerCritique" == _schema().__name__
    assert {"ChallengerCritique": critique.ChallengerCritique} == critique.SCHEMAS
    spec = load_registry().get(critique.PROMPT_ID, critique.PROMPT_VERSION)
    assert spec.schema_name == critique.SCHEMA_NAME


def test_t_chl_141_the_recorded_answer_validates_strictly() -> None:
    parsed = _schema().model_validate(_good(), strict=True)
    assert [i.code for i in parsed.items] == ["LLM_ADVISORY", "LLM_ADVISORY"]
    assert parsed.model_dump(mode="json") == _good()


def test_t_chl_142_the_classes_are_frozen() -> None:
    parsed = _schema().model_validate(_good(), strict=True)
    with pytest.raises(ValidationError):
        parsed.items = []
    with pytest.raises(ValidationError):
        parsed.items[0].code = "OTHER"


def test_t_chl_143_unknown_fields_are_refused_at_both_levels() -> None:
    top = {**_good(), "decision": "approve"}
    item = _good()
    item["items"][0]["amount"] = 5
    for bad in (top, item):
        with pytest.raises(ValidationError):
            _schema().model_validate(bad, strict=True)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d.pop("items"),
        lambda d: d["items"][0].pop("text"),
        lambda d: d["items"][0].pop("ev_ids"),
        lambda d: d["items"][0].update(ev_ids=EV_1),  # a string, not a list
        lambda d: d["items"][0].update(severity=2),
        lambda d: d["items"][0].update(text=None),
        lambda d: d.update(items="none"),
    ],
)
def test_t_chl_144_a_wrong_shape_is_refused(mutate: Any) -> None:
    data = _good()
    mutate(data)
    with pytest.raises(ValidationError):
        _schema().model_validate(data, strict=True)


def test_t_chl_145_an_empty_list_is_a_valid_answer() -> None:
    assert _schema().model_validate({"items": []}, strict=True).items == []


def test_t_chl_146_the_json_schema_the_engine_sends_is_closed_and_complete() -> None:
    js = _schema().model_json_schema()
    assert js["additionalProperties"] is False and set(js["properties"]) == {"items"}
    item = js["$defs"]["CritiqueItem"]
    assert item["additionalProperties"] is False
    assert set(item["properties"]) == {"code", "severity", "ev_ids", "text"}
    assert set(item["required"]) == {"code", "severity", "ev_ids", "text"}


# --- replay: recorded output, no network ----------------------------------------------------


class _Server:
    """Serves the recorded text as the model's reply; any other URL is a test failure."""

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
            load_registry(), cfg, critique.SCHEMAS, transport=httpx.MockTransport(server)
        )

    def generate_structured(self, req: LLMRequest) -> LLMResult:
        prepared = self._engine.prepare(req, structured=True)
        assert not isinstance(prepared, LLMResult), prepared
        return self._engine.run(prepared)


def _replay() -> Any:
    server = _Server(RECORDED.read_text())
    out = critique.critique_objections(
        _EngineLLM(server),  # type: ignore[arg-type]
        case_id=CASE,
        run_no=1,
        claims_block="FINDING X",
        allowed_ev_ids=frozenset({EV_1, EV_2}),
        ev_owner={},
        checklist=(),
    )
    assert server.chats == 1
    return out


def test_t_chl_147_a_recorded_answer_replays_to_identical_objections() -> None:
    first, second = _replay(), _replay()
    assert first.status == critique.STATUS_OK and len(first.objections) == 2
    assert first.objections == second.objections
    assert [o.model_dump_json() for o in first.objections] == [
        o.model_dump_json() for o in second.objections
    ]
    assert {o.code for o in first.objections} == {critique.ADVISORY_CODE}
    assert [o.severity.value for o in first.objections] == ["MEDIUM", "LOW"]
    assert all(o.origin == "LLM" and o.phase == "PRE_CAM" for o in first.objections)


def test_t_chl_148_a_recorded_answer_with_an_unknown_field_is_unusable_not_partial() -> None:
    data = _good()
    data["items"][0]["amount"] = 5
    server = _Server(json.dumps(data))
    out = critique.critique_objections(
        _EngineLLM(server),  # type: ignore[arg-type]
        case_id=CASE,
        run_no=1,
        claims_block="FINDING X",
        allowed_ev_ids=frozenset({EV_1, EV_2}),
        ev_owner={},
        checklist=(),
    )
    assert out.status == critique.STATUS_UNAVAILABLE and out.objections == ()


def test_t_chl_149_the_engine_result_is_the_schema_dump_and_status_ok() -> None:
    req = LLMRequest(
        prompt_id=critique.PROMPT_ID,
        prompt_version=critique.PROMPT_VERSION,
        variables={"claims_block": "FINDING X"},
        tier=ModelTier.LARGE,
        schema_name=critique.SCHEMA_NAME,
        max_tokens=critique.MAX_TOKENS,
    )
    result = _EngineLLM(_Server(RECORDED.read_text())).generate_structured(req)
    assert result.status is LLMStatus.OK and result.parsed_json == _good()
