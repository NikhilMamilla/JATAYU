"""Test doubles for the LLM port: `FakeLLM`, `FakeLLMCache`, `FakeLLMCallLog`.

Owner: Saket. Allowed imports: standard library and `draft_types`. Status: IMPLEMENTED (Week 1).

Use these in any agent test so nobody needs Ollama. See docs/architecture/llm/using_fake_llm.md.
They follow the port shape proposed in CCR-002; when the contracts adopt it, only the import path
changes.
"""

from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from pydantic import JsonValue

from saakshya.llm.draft_types import (
    E_LLM_TIMEOUT,
    E_LLM_UNREACHABLE,
    CachedLLMResponse,
    LLMCallRecord,
    LLMResult,
    LLMStatus,
)

FAKE_DIGEST = "sha256:fake-model-digest"
FAKE_PROMPT_HASH = "0" * 64


def _call(
    prompt_id: str, status: LLMStatus, error_code: str | None, tokens_out: int = 0
) -> LLMCallRecord:
    return LLMCallRecord(
        prompt_id=prompt_id,
        prompt_version=1,
        model_digest=FAKE_DIGEST if status is not LLMStatus.FAILED else "",
        prompt_hash=FAKE_PROMPT_HASH,
        status=status,
        tokens_in=10 if status is LLMStatus.OK else 0,
        tokens_out=tokens_out,
        duration_ms=1,
        error_code=error_code,
    )


def ok_text(text: str, *, prompt_id: str = "fake", tokens_out: int = 10) -> LLMResult:
    """A successful text result."""
    return LLMResult(
        status=LLMStatus.OK, text=text, call=_call(prompt_id, LLMStatus.OK, None, tokens_out)
    )


def ok_json(data: dict[str, JsonValue], *, prompt_id: str = "fake") -> LLMResult:
    """A successful structured result."""
    return LLMResult(
        status=LLMStatus.OK, parsed_json=data, call=_call(prompt_id, LLMStatus.OK, None, 10)
    )


def failed(error_code: str = E_LLM_UNREACHABLE, *, prompt_id: str = "fake") -> LLMResult:
    """The model could not be used at all (server down, model missing...)."""
    return LLMResult(
        status=LLMStatus.FAILED,
        error_code=error_code,
        call=_call(prompt_id, LLMStatus.FAILED, error_code),
    )


def fallback(error_code: str = E_LLM_TIMEOUT, *, prompt_id: str = "fake") -> LLMResult:
    """The call degraded; the caller must use its deterministic fallback."""
    return LLMResult(
        status=LLMStatus.FALLBACK,
        error_code=error_code,
        call=_call(prompt_id, LLMStatus.FALLBACK, error_code),
    )


@dataclass(frozen=True)
class FakeCall:
    """What the agent under test asked for (kept for assertions)."""

    method: str
    prompt_id: str
    variables: Mapping[str, str]
    ev_ids: tuple[str, ...]
    schema_name: str | None = None


class FakeLLM:
    """Scripted `LLMPort`. Returns queued results in order and records every call.

    `script` serves any prompt; `by_prompt` maps a prompt id to its own queue and wins over
    `script`. An empty queue behaves like a dead server (`failed()`), so a test that forgets to
    script a call fails loudly instead of passing silently.
    """

    def __init__(
        self,
        script: Sequence[LLMResult] = (),
        by_prompt: Mapping[str, Sequence[LLMResult]] | None = None,
    ) -> None:
        self._script: deque[LLMResult] = deque(script)
        self._by_prompt: dict[str, deque[LLMResult]] = defaultdict(deque)
        for prompt_id, results in (by_prompt or {}).items():
            self._by_prompt[prompt_id] = deque(results)
        self.calls: list[FakeCall] = []

    @property
    def call_count(self) -> int:
        return len(self.calls)

    def _next(self, call: FakeCall) -> LLMResult:
        self.calls.append(call)
        queue = self._by_prompt.get(call.prompt_id)
        if queue:
            return queue.popleft()
        if self._script:
            return self._script.popleft()
        return failed(prompt_id=call.prompt_id)

    def generate_text(
        self, prompt_id: str, variables: Mapping[str, str], ev_ids: tuple[str, ...]
    ) -> LLMResult:
        return self._next(FakeCall("generate_text", prompt_id, dict(variables), ev_ids))

    def generate_structured(
        self,
        prompt_id: str,
        variables: Mapping[str, str],
        schema_name: str,
        ev_ids: tuple[str, ...] = (),
    ) -> LLMResult:
        return self._next(
            FakeCall("generate_structured", prompt_id, dict(variables), ev_ids, schema_name)
        )


class FakeLLMCache:
    """In-memory `LLMCachePort`."""

    def __init__(self) -> None:
        self.store: dict[str, CachedLLMResponse] = {}
        self.gets = 0
        self.puts = 0

    def get(self, key: str) -> CachedLLMResponse | None:
        self.gets += 1
        return self.store.get(key)

    def put(self, key: str, response: CachedLLMResponse) -> None:
        self.puts += 1
        self.store[key] = response


class FakeLLMCallLog:
    """In-memory `LLMCallLogPort`."""

    def __init__(self) -> None:
        self.calls: list[LLMCallRecord] = []

    def record(self, call: LLMCallRecord) -> None:
        self.calls.append(call)
