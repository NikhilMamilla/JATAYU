"""Test doubles for the LLM port: `FakeLLM`, `FakeLLMCache`, `FakeLLMCallLog`.

Owner: Saket. Allowed imports: standard library and `draft_types`. Status: IMPLEMENTED (Week 1).

Use these in any agent test so nobody needs Ollama or a GPU. See
docs/architecture/llm/using_fake_llm.md for a copy-paste example.
"""

from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Mapping, Sequence

from pydantic import JsonValue

from saakshya.llm.draft_types import (
    E_LLM_TIMEOUT,
    E_LLM_UNREACHABLE,
    CachedResponse,
    LLMCallRecord,
    LLMRequest,
    LLMResult,
    LLMStatus,
)

FAKE_DIGEST = "sha256:fake-model-digest"
FAKE_PROMPT_HASH = "0" * 64


def ok_text(text: str, *, tokens_out: int = 10) -> LLMResult:
    """A successful text result."""
    return LLMResult(
        status=LLMStatus.OK,
        text=text,
        model_digest=FAKE_DIGEST,
        prompt_hash=FAKE_PROMPT_HASH,
        tokens_in=10,
        tokens_out=tokens_out,
        duration_ms=1,
    )


def ok_json(data: dict[str, JsonValue]) -> LLMResult:
    """A successful structured result."""
    return LLMResult(
        status=LLMStatus.OK,
        parsed_json=data,
        model_digest=FAKE_DIGEST,
        prompt_hash=FAKE_PROMPT_HASH,
        tokens_in=10,
        tokens_out=10,
        duration_ms=1,
    )


def failed(error_code: str = E_LLM_UNREACHABLE) -> LLMResult:
    """The model could not be used at all (server down, model missing...)."""
    return LLMResult(status=LLMStatus.FAILED, error_code=error_code)


def fallback(error_code: str = E_LLM_TIMEOUT) -> LLMResult:
    """The call degraded; the caller must use its deterministic fallback."""
    return LLMResult(status=LLMStatus.FALLBACK, error_code=error_code)


class FakeLLM:
    """Scripted `LLMPort`. Returns queued results in order and counts every call.

    `script` is used for any prompt; `by_prompt` maps a prompt id to its own queue and wins over
    `script`. When a queue is empty it returns `failed()` (like a dead server), so a test that
    forgets to script a call fails loudly instead of silently passing.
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
        self.requests: list[LLMRequest] = []

    @property
    def call_count(self) -> int:
        return len(self.requests)

    def _next(self, req: LLMRequest) -> LLMResult:
        self.requests.append(req)
        queue = self._by_prompt.get(req.prompt_id)
        if queue:
            return queue.popleft()
        if self._script:
            return self._script.popleft()
        return failed()

    def generate_text(self, req: LLMRequest) -> LLMResult:
        return self._next(req)

    def generate_structured(self, req: LLMRequest) -> LLMResult:
        return self._next(req)


class FakeLLMCache:
    """In-memory `LLMCachePort`."""

    def __init__(self) -> None:
        self.store: dict[str, CachedResponse] = {}
        self.gets = 0
        self.puts = 0

    def get(self, key: str) -> CachedResponse | None:
        self.gets += 1
        return self.store.get(key)

    def put(self, key: str, response: CachedResponse) -> None:
        self.puts += 1
        self.store[key] = response


class FakeLLMCallLog:
    """In-memory `LLMCallLogPort`."""

    def __init__(self) -> None:
        self.calls: list[LLMCallRecord] = []

    def record(self, call: LLMCallRecord) -> None:
        self.calls.append(call)
