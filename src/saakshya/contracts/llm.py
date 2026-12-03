"""LLM request/result types and the cache/call-log data shapes. CCR-002 items 1-2 (decisions,
`docs/contracts/decisions/CCR-002-decisions.md`).

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

Replaces the v0.2.3 `LLMPort.generate_text(prompt_id, variables, ev_ids) -> LLMResult(text,
call)` / `generate_structured(...) -> dict`: a model failure must come back as a value
(`status` + `error_code`), never an exception. `LLMResult` and `LLMCallRecord` used to live in
`agent_io.py`; they move here (`agent_io.py` re-exports them so `saakshya.contracts.LLMResult`/
`LLMCallRecord` stay valid — one definition only).
"""

from __future__ import annotations

from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, JsonValue, field_validator, model_validator

from saakshya.contracts.errors import ERROR_CATALOGUE
from saakshya.contracts.ids import EvidenceId


class ModelTier(StrEnum):
    """Which model size a request is routed to."""

    SMALL = "SMALL"
    LARGE = "LARGE"


class LLMStatus(StrEnum):
    """Whether a call produced usable output. CCR-002 item 1: a model failure is a value, never
    an exception."""

    OK = "OK"
    FALLBACK = "FALLBACK"
    FAILED = "FAILED"


_JSON_SCALAR_TYPES = (bool, int, str)
"""Every `JsonValue` scalar type this package allows, besides `None`. Named this way (not by
testing the one disallowed type directly) because this module may not name that type at all —
`test_no_float.py`'s FC-1 check bans the bare identifier anywhere under `contracts/`."""


def _contains_float(value: JsonValue) -> bool:
    """Walk a `JsonValue` recursively for anything that is not `None`, a `bool`/`int`/`str`
    scalar, a `list` or a `dict` — the only other possibility a `JsonValue` admits is the one
    type this package never names (see `_JSON_SCALAR_TYPES`)."""
    if value is None or isinstance(value, _JSON_SCALAR_TYPES):
        return False
    if isinstance(value, list):
        return any(_contains_float(item) for item in value)
    if isinstance(value, dict):
        return any(_contains_float(item) for item in value.values())
    return True


class LLMRequest(BaseModel):
    """One request to an LLM. Prompt text lives in the `llm` layer's own prompt registry;
    contracts do not validate `prompt_id` against one (the llm layer owns it, CCR-002 item 8)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    prompt_id: str = Field(min_length=1)
    prompt_version: int = Field(ge=1, strict=True)
    variables: dict[str, str | int] = Field(default_factory=dict)
    evidence_ids: tuple[EvidenceId, ...] = ()
    tier: ModelTier
    schema_name: str | None = None
    max_tokens: int = Field(default=800, ge=1, le=4096, strict=True)

    @field_validator("variables", mode="before")
    @classmethod
    def _variables_reject_bool(cls, value: object) -> object:
        """Runs before pydantic's `str | int` union coercion turns a `bool` into a plain `int`
        and the value stops being distinguishable as a `bool` at all."""
        if isinstance(value, dict):
            for key, item in value.items():
                if isinstance(item, bool):
                    raise ValueError(f"variables[{key!r}] must be str or int, not bool")
        return value


class LLMResult(BaseModel):
    """The result of one `LLMPort.generate_text`/`generate_structured` call. A model failure
    never raises; it comes back as `status=FALLBACK` or `FAILED` with an `error_code`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    status: LLMStatus
    text: str | None = None
    parsed_json: dict[str, JsonValue] | None = None
    model_digest: str = ""
    """"" is allowed only when `status` is `FAILED` (no model answered at all)."""
    prompt_hash: str = ""
    cached: bool = False
    tokens_in: int = Field(default=0, ge=0, strict=True)
    tokens_out: int = Field(default=0, ge=0, strict=True)
    duration_ms: int = Field(default=0, ge=0, strict=True)
    error_code: str | None = None

    @model_validator(mode="after")
    def _model_digest_empty_only_when_failed(self) -> Self:
        if self.model_digest == "" and self.status != LLMStatus.FAILED:
            raise ValueError("model_digest may be empty only when status is FAILED")
        return self

    @model_validator(mode="after")
    def _status_matches_shape(self) -> Self:
        if self.status == LLMStatus.OK:
            if self.text is None and self.parsed_json is None:
                raise ValueError("an OK result requires text or parsed_json")
            if self.error_code is not None:
                raise ValueError("an OK result must have error_code=None")
        else:
            if self.error_code is None or self.error_code not in ERROR_CATALOGUE:
                raise ValueError(
                    f"a {self.status.value} result requires an error_code that is a key of "
                    "ERROR_CATALOGUE"
                )
        return self

    @model_validator(mode="after")
    def _parsed_json_has_no_float(self) -> Self:
        if self.parsed_json is not None and _contains_float(self.parsed_json):
            raise ValueError("parsed_json must not contain a float anywhere")
        return self


class CachedResponse(BaseModel):
    """One cached LLM response, keyed by `LLMCachePort`'s own cache key."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    text: str | None = None
    parsed_json: dict[str, JsonValue] | None = None
    model_digest: str = Field(min_length=1)
    prompt_hash: str = Field(min_length=1)
    tokens_in: int = Field(ge=0, strict=True)
    tokens_out: int = Field(ge=0, strict=True)

    @model_validator(mode="after")
    def _parsed_json_has_no_float(self) -> Self:
        if self.parsed_json is not None and _contains_float(self.parsed_json):
            raise ValueError("parsed_json must not contain a float anywhere")
        return self


class LLMCallRecord(BaseModel):
    """One LLM call made during an agent run, for cost/replay accounting. CCR-002 item 1 adds
    `prompt_version`, `prompt_hash`, `status`, `cached`, `error_code` to the v0.2.3 shape.
    `model_digest` may be empty only when `status` is `FAILED`, same rule as `LLMResult`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    prompt_id: str = Field(min_length=1)
    prompt_version: int = Field(ge=1, strict=True)
    model_digest: str = ""
    prompt_hash: str = ""
    status: LLMStatus
    cached: bool = False
    tokens_in: int = Field(ge=0, strict=True)
    tokens_out: int = Field(ge=0, strict=True)
    duration_ms: int = Field(ge=0, strict=True)
    error_code: str | None = None

    @model_validator(mode="after")
    def _model_digest_empty_only_when_failed(self) -> Self:
        if self.model_digest == "" and self.status != LLMStatus.FAILED:
            raise ValueError("model_digest may be empty only when status is FAILED")
        return self
