"""The budgeted `LLMPort`: one instance per agent call, bound to that agent's `Budget`.

Owner: Saket. Allowed imports: standard library and contracts. Status: IMPLEMENTED (Week 3,
W3-SK-04). No network, no model: the model sits behind `LlmEngine`, which the Ollama client
(W2-SK-07) implements. Tests use a scripted engine.

Pipeline (design section 3, steps 1, 4, 9, 10):
1. `engine.prepare` renders the prompt and fixes tier, token limit, schema, options and digest.
2. Cache lookup. A hit returns `cached=True` and uses no budget (no model ran), so replay still
   works after the budget is spent.
3. Replay-only mode: a miss is FAILED `E-LLM-001` (no model is available), never a model call.
4. Budget check. Calls, tokens or wall time used up: FAILED `E-LLM-005`, no model call.
5. `engine.run` with the token limit clamped to what is left of the budget.
6. Only an OK result is cached. A cache that raises is ignored: caching is an optimisation.
7. Every call, including a refusal, is written to the call log: ids, sizes, digest, hashes and
   status only, never prompt text.

Rules: a model failure comes back as a value, never an exception. An engine that raises becomes
FAILED `E-LLM-001` and its message is dropped (it may hold document text). A failed call still
counts against the call budget. The last call may overshoot the token budget by its own answer,
because the answer size is only known afterwards; the next call is then refused.
"""

from __future__ import annotations

import contextlib
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Protocol

from saakshya.contracts.agent_io import Budget
from saakshya.contracts.llm import (
    CachedResponse,
    LLMCallRecord,
    LLMRequest,
    LLMResult,
    LLMStatus,
    ModelTier,
)
from saakshya.contracts.ports import Clock, LLMCachePort, LLMCallLogPort
from saakshya.llm.error_codes import (
    E_LLM_OVER_BUDGET,
    E_LLM_PROMPT_INVALID,
    E_LLM_UNREACHABLE,
)
from saakshya.llm.keys import cache_key


@dataclass(frozen=True)
class Prepared:
    """A request after the registry decided everything the model call and the cache key need."""

    prompt_text: str
    prompt_hash: str
    schema: Mapping[str, object] | None
    options: Mapping[str, str | int | bool]
    model_digest: str
    max_tokens: int
    tier: ModelTier
    prompt_id: str = ""
    prompt_version: int = 0


class LlmEngine(Protocol):
    """Renders prompts and talks to the model. Implemented by the Ollama client (W2-SK-07)."""

    def prepare(self, req: LLMRequest, *, structured: bool) -> Prepared | LLMResult:
        """The prepared call, or a FAILED result (unknown prompt, input too long...).

        Must do no I/O: no network, no file or database access. Replay mode calls it too, and
        replay must work with no model and no server running.
        """
        ...

    def run(self, prepared: Prepared) -> LLMResult:
        """Call the model, validate, re-ask once. Failures are values, not exceptions."""
        ...


def _failed(code: str) -> LLMResult:
    return LLMResult(status=LLMStatus.FAILED, error_code=code)


class BudgetedLLM:
    """`LLMPort` over an engine, a cache and a call log, bound to one agent's budget."""

    def __init__(
        self,
        engine: LlmEngine,
        budget: Budget,
        cache: LLMCachePort,
        log: LLMCallLogPort,
        clock: Clock,
        *,
        replay_only: bool = False,
    ) -> None:
        self._engine = engine
        self._budget = budget
        self._cache = cache
        self._log = log
        self._clock = clock
        self._replay_only = replay_only
        self._started: datetime = clock.now()
        self._calls_used = 0
        self._tokens_used = 0
        self._records: list[LLMCallRecord] = []

    @property
    def calls(self) -> tuple[LLMCallRecord, ...]:
        """Every call made through this port, in order (for `AgentOutput.llm_calls`)."""
        return tuple(self._records)

    def generate_text(self, req: LLMRequest) -> LLMResult:
        return self._call(req, structured=False)

    def generate_structured(self, req: LLMRequest) -> LLMResult:
        return self._call(req, structured=True)

    def _over_budget(self) -> bool:
        elapsed = (self._clock.now() - self._started).total_seconds()
        return (
            self._calls_used >= self._budget.max_llm_calls
            or self._tokens_used >= self._budget.max_tokens
            or elapsed >= self._budget.max_wall_s
        )

    def _finish(self, req: LLMRequest, result: LLMResult, *, cached: bool = False) -> LLMResult:
        record = LLMCallRecord(
            prompt_id=req.prompt_id,
            prompt_version=req.prompt_version,
            model_digest=result.model_digest,
            prompt_hash=result.prompt_hash,
            status=result.status,
            cached=cached,
            tokens_in=0 if cached else result.tokens_in,
            tokens_out=0 if cached else result.tokens_out,
            duration_ms=result.duration_ms,
            error_code=result.error_code,
        )
        self._records.append(record)
        with contextlib.suppress(Exception):  # the call log must never break an agent
            self._log.record(record)
        return result

    def _call(self, req: LLMRequest, *, structured: bool) -> LLMResult:
        try:
            prepared = self._engine.prepare(req, structured=structured)
        except Exception:  # prepare does no I/O, so this is never "server unreachable"
            return self._finish(req, _failed(E_LLM_PROMPT_INVALID))
        if isinstance(prepared, LLMResult):
            return self._finish(req, prepared)

        key = cache_key(
            prepared.model_digest,
            prepared.prompt_text,
            prepared.schema,
            prepared.options,
            prompt_id=prepared.prompt_id,
            prompt_version=prepared.prompt_version,
        )
        hit = self._lookup(key)
        if hit is not None:
            result = LLMResult(
                status=LLMStatus.OK,
                text=hit.text,
                parsed_json=hit.parsed_json,
                model_digest=hit.model_digest,
                prompt_hash=hit.prompt_hash,
                cached=True,
                tokens_in=hit.tokens_in,
                tokens_out=hit.tokens_out,
                duration_ms=0,
            )
            return self._finish(req, result, cached=True)
        if self._replay_only:
            return self._finish(req, _failed(E_LLM_UNREACHABLE))
        if self._over_budget():
            return self._finish(req, _failed(E_LLM_OVER_BUDGET))

        remaining = self._budget.max_tokens - self._tokens_used
        prepared = replace(prepared, max_tokens=min(prepared.max_tokens, remaining))
        self._calls_used += 1
        try:
            result = self._engine.run(prepared)
        except Exception:
            return self._finish(req, _failed(E_LLM_UNREACHABLE))
        self._tokens_used += result.tokens_in + result.tokens_out
        if result.status is LLMStatus.OK:
            self._store(key, result, prepared.prompt_hash)
        return self._finish(req, result)

    def _lookup(self, key: str) -> CachedResponse | None:
        try:
            return self._cache.get(key)
        except Exception:
            return None

    def _store(self, key: str, result: LLMResult, prompt_hash: str) -> None:
        try:
            self._cache.put(
                key,
                CachedResponse(
                    text=result.text,
                    parsed_json=result.parsed_json,
                    model_digest=result.model_digest,
                    prompt_hash=result.prompt_hash or prompt_hash,
                    tokens_in=result.tokens_in,
                    tokens_out=result.tokens_out,
                ),
            )
        except Exception:
            return
