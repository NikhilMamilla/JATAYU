"""T-LLM-60..: the budgeted port: budget, cache, call log, replay. No model, no network."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from saakshya.contracts.agent_io import Budget
from saakshya.contracts.llm import LLMRequest, LLMResult, LLMStatus, ModelTier
from saakshya.contracts.ports import LLMPort
from saakshya.llm import fakes
from saakshya.llm.budgeted import BudgetedLLM, Prepared
from saakshya.llm.error_codes import (
    E_LLM_INPUT_TOO_LONG,
    E_LLM_OVER_BUDGET,
    E_LLM_PROMPT_INVALID,
    E_LLM_UNREACHABLE,
)
from saakshya.llm.fakes import FakeLLMCache, FakeLLMCallLog, make_request

pytestmark = pytest.mark.unit
DIGEST = "sha256:test-digest"
T0 = datetime(2026, 12, 16, 9, 0, 0, tzinfo=UTC)


class Clock:
    def __init__(self) -> None:
        self.t = T0

    def now(self) -> datetime:
        return self.t

    def advance(self, seconds: int) -> None:
        self.t += timedelta(seconds=seconds)


class Engine:
    """Scripted `LlmEngine`: counts how often the model really runs."""

    def __init__(
        self,
        results: list[LLMResult] | None = None,
        *,
        prepare_error: str | None = None,
        digest: str = DIGEST,
    ) -> None:
        self.results = results if results is not None else []
        self.prepare_error = prepare_error
        self.digest = digest
        self.runs = 0
        self.max_tokens_seen: list[int] = []

    def prepare(self, req: LLMRequest, *, structured: bool) -> Prepared | LLMResult:
        if self.prepare_error is not None:
            return fakes.failed(self.prepare_error)
        return Prepared(
            prompt_text=f"prompt for {req.prompt_id} {sorted(req.variables.items())}",
            prompt_hash="a" * 64,
            schema={"name": req.schema_name} if structured else None,
            options={"temperature": 0, "seed": 42},
            model_digest=self.digest,
            max_tokens=req.max_tokens,
            tier=req.tier,
        )

    def run(self, prepared: Prepared) -> LLMResult:
        self.runs += 1
        self.max_tokens_seen.append(prepared.max_tokens)
        return self.results.pop(0) if self.results else fakes.ok_text("answer", tokens_out=20)


def make(
    engine: Engine | None = None,
    *,
    calls: int = 5,
    tokens: int = 1000,
    wall: int = 60,
    replay: bool = False,
    cache: FakeLLMCache | None = None,
) -> tuple[BudgetedLLM, Engine, FakeLLMCache, FakeLLMCallLog, Clock]:
    engine = engine or Engine()
    cache = cache if cache is not None else FakeLLMCache()
    log = FakeLLMCallLog()
    clock = Clock()
    port = BudgetedLLM(
        engine,
        Budget(max_tokens=tokens, max_llm_calls=calls, max_wall_s=wall),
        cache,
        log,
        clock,
        replay_only=replay,
    )
    return port, engine, cache, log, clock


def ask(port: LLMPort, **variables: str | int) -> LLMResult:
    return port.generate_text(make_request("cam_reword", variables or None))


def test_t_llm_60_a_normal_call_runs_the_model_logs_and_caches() -> None:
    port, engine, cache, log, _ = make()
    result = ask(port)
    assert result.status is LLMStatus.OK and result.cached is False
    assert engine.runs == 1 and cache.puts == 1
    assert [c.status for c in log.calls] == [LLMStatus.OK]
    assert log.calls[0].prompt_id == "cam_reword" and log.calls[0].cached is False
    assert port.calls == tuple(log.calls)  # the agent can copy these into AgentOutput.llm_calls


def test_t_llm_61_the_same_request_is_served_from_the_cache_without_the_model() -> None:
    port, engine, _, log, _ = make()
    first, second = ask(port, section="A"), ask(port, section="A")
    assert engine.runs == 1
    assert second.cached is True and second.text == first.text
    assert second.model_digest == first.model_digest and second.prompt_hash == first.prompt_hash
    assert [c.cached for c in log.calls] == [False, True]


def test_t_llm_62_a_different_request_is_a_cache_miss() -> None:
    port, engine, _, _, _ = make()
    ask(port, section="A")
    ask(port, section="B")
    assert engine.runs == 2


def test_t_llm_63_the_call_budget_is_enforced_before_any_model_call() -> None:
    port, engine, _, log, _ = make(calls=2)
    ask(port, n=1)
    ask(port, n=2)
    third = ask(port, n=3)
    assert third.status is LLMStatus.FAILED and third.error_code == E_LLM_OVER_BUDGET
    assert engine.runs == 2
    assert log.calls[-1].error_code == E_LLM_OVER_BUDGET  # the refusal is logged too


def test_t_llm_64_a_cache_hit_does_not_use_the_call_budget() -> None:
    port, engine, _, _, _ = make(calls=1)
    ask(port, n=1)
    for _ in range(3):
        assert ask(port, n=1).cached is True
    assert engine.runs == 1


def test_t_llm_65_the_token_budget_clamps_the_last_call_and_then_refuses() -> None:
    port, engine, _, _, _ = make(tokens=100)
    # each answer costs 10 in + 20 out = 30 tokens
    for n in range(1, 5):
        assert ask(port, n=n).status is LLMStatus.OK
    assert engine.max_tokens_seen == [100, 70, 40, 10]  # clamped to what was left each time
    fifth = ask(port, n=5)  # 120 used, over the budget
    assert fifth.error_code == E_LLM_OVER_BUDGET and engine.runs == 4


def test_t_llm_66_the_wall_clock_budget_is_enforced() -> None:
    port, engine, _, _, clock = make(wall=30)
    assert ask(port, n=1).status is LLMStatus.OK
    clock.advance(31)
    late = ask(port, n=2)
    assert late.error_code == E_LLM_OVER_BUDGET and engine.runs == 1


@pytest.mark.parametrize(("calls", "tokens", "wall"), [(0, 100, 10), (1, 0, 10), (1, 100, 0)])
def test_t_llm_67_a_zero_budget_means_no_model_call(calls: int, tokens: int, wall: int) -> None:
    port, engine, _, _, _ = make(calls=calls, tokens=tokens, wall=wall)
    assert ask(port).error_code == E_LLM_OVER_BUDGET and engine.runs == 0


def test_t_llm_68_a_failed_call_still_counts_against_the_budget_and_is_not_cached() -> None:
    engine = Engine([fakes.failed(E_LLM_UNREACHABLE), fakes.failed(E_LLM_UNREACHABLE)])
    port, _, cache, _, _ = make(engine, calls=2)
    assert ask(port, n=1).error_code == E_LLM_UNREACHABLE
    assert ask(port, n=2).error_code == E_LLM_UNREACHABLE
    assert ask(port, n=3).error_code == E_LLM_OVER_BUDGET
    assert cache.puts == 0  # only OK results are cached


def test_t_llm_69_a_fallback_result_is_not_cached() -> None:
    port, _, cache, _, _ = make(Engine([fakes.fallback()]))
    assert ask(port).status is LLMStatus.FALLBACK
    assert cache.puts == 0


def test_t_llm_70_an_engine_that_raises_gives_a_failed_value_never_an_exception() -> None:
    class Boom(Engine):
        def run(self, prepared: Prepared) -> LLMResult:
            raise RuntimeError("secret document text must not leak")

    port, _, _, log, _ = make(Boom())
    result = ask(port)
    assert result.status is LLMStatus.FAILED and result.error_code == E_LLM_UNREACHABLE
    assert "secret" not in repr(log.calls) and "secret" not in repr(result)


def test_t_llm_70b_a_prepare_that_raises_is_a_failed_value_and_never_an_exception() -> None:
    class Boom(Engine):
        def prepare(self, req: Any, *, structured: bool) -> Any:
            raise RuntimeError("secret document text must not leak")

    port, engine, _, log, _ = make(Boom())
    result = ask(port)
    assert result.status is LLMStatus.FAILED and result.error_code == E_LLM_PROMPT_INVALID
    assert engine.runs == 0 and len(log.calls) == 1
    assert "secret" not in repr(log.calls) and "secret" not in repr(result)


def test_t_llm_71_a_prepare_failure_is_returned_and_logged_without_a_model_call() -> None:
    port, engine, _, log, _ = make(Engine(prepare_error=E_LLM_INPUT_TOO_LONG))
    result = ask(port)
    assert result.error_code == E_LLM_INPUT_TOO_LONG and engine.runs == 0
    assert log.calls[-1].error_code == E_LLM_INPUT_TOO_LONG


def test_t_llm_72_replay_mode_serves_the_cache_and_never_runs_the_model() -> None:
    cache = FakeLLMCache()
    recorder, _, _, _, _ = make(cache=cache)
    recorded = ask(recorder, section="A")
    replayer, engine, _, log, _ = make(replay=True, cache=cache)
    replayed = ask(replayer, section="A")
    assert replayed.text == recorded.text and replayed.cached is True
    miss = ask(replayer, section="NEW")
    assert miss.status is LLMStatus.FAILED and engine.runs == 0
    assert miss.error_code == E_LLM_UNREACHABLE  # no model in replay mode
    assert [c.cached for c in log.calls] == [True, False]


def test_t_llm_73_a_broken_cache_never_breaks_the_call() -> None:
    class BrokenCache(FakeLLMCache):
        def get(self, key: str) -> None:
            raise OSError("db locked")

        def put(self, key: str, response: object) -> None:  # type: ignore[override]
            raise OSError("db locked")

    port, engine, _, _, _ = make(cache=BrokenCache())
    assert ask(port).status is LLMStatus.OK and engine.runs == 1


def test_t_llm_74_structured_calls_use_a_key_that_differs_from_text_calls() -> None:
    port, engine, _, _, _ = make()
    req = make_request("cam_reword", None, schema_name="S")
    port.generate_text(req)
    port.generate_structured(req)
    assert engine.runs == 2


def test_t_llm_75_the_log_never_holds_prompt_text() -> None:
    port, _, _, log, _ = make()
    ask(port, secret_name="Ravi Kumar")
    dumped = " ".join(c.model_dump_json() for c in log.calls)
    assert "Ravi" not in dumped and "prompt for" not in dumped


def test_t_llm_76_the_port_satisfies_the_contract_protocol_and_tier_is_untouched() -> None:
    port, _, _, _, _ = make()
    typed: LLMPort = port
    assert typed.generate_text(make_request(tier=ModelTier.LARGE)).status is LLMStatus.OK
