"""Test doubles for the LLM port: `FakeLLM`, `FakeLLMCache`, `FakeLLMCallLog`.

Owner: Saket. Allowed imports: standard library and contracts. Status: IMPLEMENTED.

Use these in any agent test so nobody needs Ollama. See docs/architecture/llm/using_fake_llm.md.
They implement the contract ports (`contracts.ports.LLMPort`, `LLMCachePort`, `LLMCallLogPort`) and
build the contract types (`contracts.llm.LLMRequest`, `LLMResult`, `CachedResponse`,
`LLMCallRecord`); nothing in this module defines its own copy of a contract shape.
"""

from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from pydantic import JsonValue

from saakshya.contracts.ids import EvidenceId
from saakshya.contracts.llm import (
    CachedResponse,
    LLMCallRecord,
    LLMRequest,
    LLMResult,
    LLMStatus,
    ModelTier,
)
from saakshya.contracts.ports import LLMCachePort, LLMCallLogPort, LLMPort
from saakshya.llm.error_codes import E_LLM_TIMEOUT, E_LLM_UNREACHABLE

FAKE_DIGEST = "sha256:fake-model-digest"
FAKE_PROMPT_HASH = "0" * 64


def make_request(
    prompt_id: str = "fake",
    variables: Mapping[str, str | int] | None = None,
    *,
    evidence_ids: Sequence[EvidenceId] = (),
    tier: ModelTier = ModelTier.SMALL,
    schema_name: str | None = None,
    prompt_version: int = 1,
    max_tokens: int = 800,
) -> LLMRequest:
    """A valid `LLMRequest` with test defaults, so a test states only what it cares about."""
    return LLMRequest(
        prompt_id=prompt_id,
        prompt_version=prompt_version,
        variables=dict(variables or {}),
        evidence_ids=tuple(evidence_ids),
        tier=tier,
        schema_name=schema_name,
        max_tokens=max_tokens,
    )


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
    """The model could not be used at all (server down, model missing...): no digest."""
    return LLMResult(status=LLMStatus.FAILED, error_code=error_code, duration_ms=1)


def fallback(error_code: str = E_LLM_TIMEOUT) -> LLMResult:
    """The call degraded; the caller must use its deterministic fallback."""
    return LLMResult(
        status=LLMStatus.FALLBACK,
        error_code=error_code,
        model_digest=FAKE_DIGEST,
        prompt_hash=FAKE_PROMPT_HASH,
        duration_ms=1,
    )


@dataclass(frozen=True)
class FakeCall:
    """What the agent under test asked for (kept for assertions)."""

    method: str
    request: LLMRequest

    @property
    def prompt_id(self) -> str:
        return self.request.prompt_id

    @property
    def variables(self) -> dict[str, str | int]:
        return self.request.variables

    @property
    def evidence_ids(self) -> tuple[EvidenceId, ...]:
        return self.request.evidence_ids

    @property
    def schema_name(self) -> str | None:
        return self.request.schema_name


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
        return failed()

    def generate_text(self, req: LLMRequest) -> LLMResult:
        return self._next(FakeCall("generate_text", req))

    def generate_structured(self, req: LLMRequest) -> LLMResult:
        return self._next(FakeCall("generate_structured", req))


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


def _conforms_to_the_contract_ports(
    llm: FakeLLM, cache: FakeLLMCache, log: FakeLLMCallLog
) -> tuple[LLMPort, LLMCachePort, LLMCallLogPort]:
    """Never called. mypy checks that each fake satisfies its contract Protocol."""
    return llm, cache, log
