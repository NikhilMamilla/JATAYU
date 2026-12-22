"""Records the Challenger critique replay corpus (W2-SK-08) and holds what the replay tests share.

Run `python -m tests.llm.replay_corpus.record` to rewrite `critique_replay_v1.json`. The recorder
runs scenarios A, B and C (seed 1) through the real graph, builds the real critique request, and
stores the answer under the real cache key. The answers are SCRIPTED here (synthetic: no model is
called, no network is used); a recording of a real model would use the same file format with a real
engine in place of `ScriptedEngine`. That second step is PLANNED, not done."""

from __future__ import annotations

import dataclasses
import json
import sqlite3
from pathlib import Path
from typing import Any

import httpx
from tests.cam.test_cam_agent import _run_graph
from tests.orchestrator.conftest import FakeClock

from saakshya.agents.challenger import critique
from saakshya.agents.challenger.critique_schema import CRITIQUE_SCHEMAS
from saakshya.contracts.agent_io import Budget
from saakshya.contracts.llm import LLMRequest, LLMResult, LLMStatus, ModelTier
from saakshya.llm.budgeted import BudgetedLLM, Prepared
from saakshya.llm.fakes import FakeLLMCache, FakeLLMCallLog
from saakshya.llm.ollama_client import ModelSpec, OllamaConfig, OllamaEngine
from saakshya.llm.registry import load_registry
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.db import connect_and_migrate

SCENARIOS = ("A_clean", "B_circular", "C_hidden_instruction")
CORPUS_PATH = Path(__file__).parent / "critique_replay_v1.json"
DIGEST = "sha256:" + "ab" * 32  # a synthetic model digest: no real model is behind this corpus
TEXT = "The cited records look thin for the claim made."


@dataclasses.dataclass(frozen=True)
class Inputs:
    case_id: str
    findings: tuple[Any, ...]
    metrics: tuple[Any, ...]
    policy_results: tuple[Any, ...]
    checklist: tuple[Any, ...]

    def without_first_finding(self) -> Inputs:
        return dataclasses.replace(self, findings=self.findings[1:])


def scenario_inputs(conn: sqlite3.Connection, scenario: str) -> Inputs:
    """The critique's inputs for one scenario, read from a real graph run (seed 1)."""
    case_id, _ = _run_graph(conn, FakeClock(), scenario)
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    checklist = tuple(o for o in reader.objections() if o.origin == "RULE" and o.phase == "PRE_CAM")
    return Inputs(case_id, reader.findings(), reader.metrics(), reader.policy_results(), checklist)


def real_engine() -> OllamaEngine:
    """The real engine over a transport that refuses everything: `prepare` needs no I/O."""

    def refuse(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"no network in the replay corpus: {request.url}")

    spec = ModelSpec(name="synthetic-large", digest=DIGEST)
    cfg = OllamaConfig(
        base_url="http://ollama:11434",
        models={ModelTier.LARGE: spec, ModelTier.SMALL: spec},
        num_ctx=32768,
    )
    return OllamaEngine(
        load_registry(), cfg, CRITIQUE_SCHEMAS, transport=httpx.MockTransport(refuse)
    )


class NoRunEngine:
    """The real engine's `prepare`, and a `run` that must never be reached."""

    def __init__(self) -> None:
        self._engine = real_engine()
        self.runs = 0

    def prepare(self, req: LLMRequest, *, structured: bool) -> Prepared | LLMResult:
        return self._engine.prepare(req, structured=structured)

    def run(self, prepared: Prepared) -> LLMResult:
        self.runs += 1
        raise AssertionError("the replay must not run a model")


class ScriptedEngine(NoRunEngine):
    """Recording stand-in: the real `prepare`, a scripted `run`. No model, no network."""

    def __init__(self, answer: dict[str, Any]) -> None:
        super().__init__()
        self._answer = answer

    def run(self, prepared: Prepared) -> LLMResult:
        self.runs += 1
        return LLMResult(
            status=LLMStatus.OK,
            parsed_json=self._answer,
            model_digest=prepared.model_digest,
            prompt_hash=prepared.prompt_hash,
            tokens_in=10,
            tokens_out=10,
            duration_ms=1,
        )


def _answer_for(scenario: str, inputs: Inputs) -> dict[str, Any]:
    claims = critique.build_claims(
        findings=inputs.findings,
        metrics=inputs.metrics,
        policy_results=inputs.policy_results,
        objections=inputs.checklist,
    )
    ev = sorted(claims.allowed_ev_ids)
    items: list[dict[str, Any]] = []
    if scenario == "A_clean" and ev:
        items = [_item("MEDIUM", ev[0])]
    if scenario == "B_circular" and len(ev) > 1:
        items = [_item("MEDIUM", ev[0]), _item("LOW", ev[1])]
    return {"items": items}  # C: the model has no concern


def _item(severity: str, ev_id: str) -> dict[str, Any]:
    return {"code": critique.ADVISORY_CODE, "severity": severity, "ev_ids": [ev_id], "text": TEXT}


def _record_one(scenario: str) -> dict[str, Any]:
    conn = connect_and_migrate(":memory:")
    try:
        inputs = scenario_inputs(conn, scenario)
    finally:
        conn.close()
    engine = ScriptedEngine(_answer_for(scenario, inputs))
    cache = FakeLLMCache()
    port = BudgetedLLM(
        engine,
        Budget(max_tokens=5000, max_llm_calls=1, max_wall_s=60),
        cache,
        FakeLLMCallLog(),
        FakeClock(),
        replay_only=False,
    )
    outcome = critique.run_critique(
        port,
        case_id=inputs.case_id,
        run_no=1,
        findings=inputs.findings,
        metrics=inputs.metrics,
        policy_results=inputs.policy_results,
        checklist=inputs.checklist,
    )
    assert outcome.status == critique.STATUS_OK and len(cache.store) == 1, scenario
    ((key, response),) = cache.store.items()
    return {
        "scenario": scenario,
        "key": key,
        "response": response.model_dump(mode="json"),
        "objection_ids": [o.objection_id for o in outcome.objections],
    }


def build_corpus() -> str:
    corpus = {
        "format": 1,
        "source": "scripted answers (synthetic); no model was called and no network was used",
        "prompt": f"{critique.PROMPT_ID}.v{critique.PROMPT_VERSION}",
        "model_digest": DIGEST,
        "entries": [_record_one(s) for s in SCENARIOS],
    }
    return json.dumps(corpus, indent=2, sort_keys=True) + "\n"


def main() -> None:
    CORPUS_PATH.write_text(build_corpus(), encoding="utf-8")
    print(f"wrote {CORPUS_PATH}")


if __name__ == "__main__":
    main()
