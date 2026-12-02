"""DRAFT LLM port types proposed in CCR-002. Local until Nikhil adds them to `contracts`.

Owner: Saket. Allowed imports: pydantic and the standard library. Status: DRAFT (Week 1).

The v0.2.1 contract `LLMPort` is `generate_text(prompt_id, variables, ev_ids) -> LLMResult(text,
call)` and `generate_structured(...) -> dict`. CCR-002 item 1 asks to replace that with the shape
below, because a model failure must come back as a value (`status` + `error_code`) and not as an
exception, and because structured output needs a schema name, tier and token limit. When the CCR
is decided this file becomes a thin adapter or disappears.

Rule for every caller: a result never raises for model failures. Check `status` instead.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Final, Protocol

from pydantic import BaseModel, ConfigDict, Field, JsonValue

SCHEMA_VERSION: Final = "0.1.0"

E_LLM_UNREACHABLE: Final = "E-LLM-001"
E_LLM_TIMEOUT: Final = "E-LLM-002"
E_LLM_MODEL_MISSING: Final = "E-LLM-003"
E_LLM_SCHEMA_INVALID: Final = "E-LLM-004"
E_LLM_OVER_BUDGET: Final = "E-LLM-005"
E_LLM_EMPTY_OUTPUT: Final = "E-LLM-006"
E_LLM_INPUT_TOO_LONG: Final = "E-LLM-007"

LLM_ERROR_RETRYABLE: Final[dict[str, bool]] = {
    E_LLM_UNREACHABLE: True,
    E_LLM_TIMEOUT: True,
    E_LLM_MODEL_MISSING: False,
    E_LLM_SCHEMA_INVALID: False,
    E_LLM_OVER_BUDGET: False,
    E_LLM_EMPTY_OUTPUT: False,
    E_LLM_INPUT_TOO_LONG: False,
}


class ModelTier(StrEnum):
    SMALL = "SMALL"
    LARGE = "LARGE"


class LLMStatus(StrEnum):
    OK = "OK"
    FALLBACK = "FALLBACK"  # the caller must use its deterministic fallback
    FAILED = "FAILED"  # nothing usable; the caller must also use its fallback


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class LLMRequest(_Frozen):
    """One request. Prompt text lives in the registry; callers pass only an id and variables."""

    schema_version: str = SCHEMA_VERSION
    prompt_id: str = Field(min_length=1)
    prompt_version: int = Field(ge=1)
    variables: dict[str, str | int] = Field(default_factory=dict)
    evidence_ids: tuple[str, ...] = ()
    tier: ModelTier
    schema_name: str | None = None
    max_tokens: int = Field(default=800, ge=1, le=4096)


class LLMResult(_Frozen):
    schema_version: str = SCHEMA_VERSION
    status: LLMStatus
    text: str | None = None
    parsed_json: dict[str, JsonValue] | None = None
    model_digest: str = ""
    prompt_hash: str = ""
    cached: bool = False
    tokens_in: int = Field(default=0, ge=0)
    tokens_out: int = Field(default=0, ge=0)
    duration_ms: int = Field(default=0, ge=0)
    error_code: str | None = None


class LLMPort(Protocol):
    """The only way an agent calls an LLM. Never raises for model failures."""

    def generate_text(self, req: LLMRequest) -> LLMResult: ...

    def generate_structured(self, req: LLMRequest) -> LLMResult: ...


class CachedResponse(_Frozen):
    text: str | None = None
    parsed_json: dict[str, JsonValue] | None = None
    model_digest: str
    prompt_hash: str
    tokens_in: int = Field(ge=0)
    tokens_out: int = Field(ge=0)


class LLMCallRecord(_Frozen):
    """One call log entry. Ids and sizes only: never prompt text, document text or amounts."""

    prompt_id: str
    prompt_version: int
    model_digest: str
    prompt_hash: str
    status: LLMStatus
    cached: bool
    tokens_in: int
    tokens_out: int
    duration_ms: int
    error_code: str | None = None


class LLMCachePort(Protocol):
    def get(self, key: str) -> CachedResponse | None: ...

    def put(self, key: str, response: CachedResponse) -> None: ...


class LLMCallLogPort(Protocol):
    def record(self, call: LLMCallRecord) -> None: ...
