"""DRAFT LLM port types proposed in CCR-002 item 1-2. Local until Nikhil adds them to `contracts`.

Owner: Saket. Allowed imports: pydantic and the standard library. Status: DRAFT (Week 1).

Contracts 0.2.2 already have `LLMPort`, `LLMResult(text, call)` and `LLMCallRecord`. They cannot
represent a failed call (`LLMCallRecord.model_digest` has `min_length=1`, `text` is required), and
`generate_structured` returns a bare dict. CCR-002 asks for an ADDITIVE change, mirrored here:
`LLMResult` gains `status`, `parsed_json`, `error_code`; `LLMCallRecord` gains `prompt_version`,
`prompt_hash`, `status`, `cached`, `error_code`. The method parameters are unchanged (the prompt
registry fixes tier, schema and max tokens per prompt id); `generate_structured` also takes
`ev_ids` so the LLM layer can tag document-data blocks.

Rule for every caller: a result never raises for model failures. Check `status` instead.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from typing import Final, Protocol, Self

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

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
    """Fixed per prompt in the registry front matter, never chosen by an agent."""

    SMALL = "SMALL"
    LARGE = "LARGE"


class LLMStatus(StrEnum):
    OK = "OK"
    FALLBACK = "FALLBACK"  # degraded: the caller must use its deterministic fallback
    FAILED = "FAILED"  # nothing usable: the caller must also use its fallback


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class LLMCallRecord(_Frozen):
    """One call, for accounting and replay. Ids and sizes only: never prompt or document text."""

    schema_version: str = SCHEMA_VERSION
    prompt_id: str = Field(min_length=1)
    prompt_version: int = Field(ge=1)
    model_digest: str  # "" allowed only when status is FAILED (no model answered)
    prompt_hash: str
    status: LLMStatus
    cached: bool = False
    tokens_in: int = Field(default=0, ge=0)
    tokens_out: int = Field(default=0, ge=0)
    duration_ms: int = Field(default=0, ge=0)
    error_code: str | None = None

    @model_validator(mode="after")
    def _digest_present_unless_failed(self) -> Self:
        if self.status is not LLMStatus.FAILED and not self.model_digest:
            raise ValueError("model_digest may be empty only when status is FAILED")
        return self


class LLMResult(_Frozen):
    """Result of one port call. Never raised for model failures; check `status`."""

    schema_version: str = SCHEMA_VERSION
    status: LLMStatus
    text: str | None = None
    parsed_json: dict[str, JsonValue] | None = None
    error_code: str | None = None
    call: LLMCallRecord

    @model_validator(mode="after")
    def _status_matches_payload(self) -> Self:
        if self.status is LLMStatus.OK:
            if self.text is None and self.parsed_json is None:
                raise ValueError("an OK result needs text or parsed_json")
        elif self.error_code is None:
            raise ValueError("a FALLBACK or FAILED result needs an error_code")
        return self


class LLMPort(Protocol):
    """The only way an agent calls an LLM (None for non-LLM agents). Never raises for model
    failures. Parameters match contracts 0.2.2; `generate_structured` gains `ev_ids` (CCR-002 1)."""

    def generate_text(
        self, prompt_id: str, variables: Mapping[str, str], ev_ids: tuple[str, ...]
    ) -> LLMResult: ...

    def generate_structured(
        self,
        prompt_id: str,
        variables: Mapping[str, str],
        schema_name: str,
        ev_ids: tuple[str, ...] = (),
    ) -> LLMResult: ...


class CachedLLMResponse(_Frozen):
    text: str | None = None
    parsed_json: dict[str, JsonValue] | None = None
    model_digest: str
    prompt_hash: str
    tokens_in: int = Field(ge=0)
    tokens_out: int = Field(ge=0)


class LLMCachePort(Protocol):
    def get(self, key: str) -> CachedLLMResponse | None: ...

    def put(self, key: str, response: CachedLLMResponse) -> None: ...


class LLMCallLogPort(Protocol):
    def record(self, call: LLMCallRecord) -> None: ...
