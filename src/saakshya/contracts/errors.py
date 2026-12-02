"""The error code catalogue: every code the system may raise, with its HTTP status, whether a
client may safely retry, and a stable UI message key.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

Supersedes the v0.1 `ErrorCode` StrEnum (DECISIONS_LOG 2026-12-01 entry, superseded by this
module) with CCR-004 item 5's `ErrorSpec` shape (decisions B5, v0.2): codes are plain strings
(pattern `^E-[A-Z]{2,4}-\\d{3}$`) in a `Mapping[str, ErrorSpec]`, not an enum, so each area owns
its own prefix without editing a shared enum. `E-DEC-001..004` are confirmed as proposed;
`E-DEC-005` and every `E-AUTH-*`/`E-API-*`/`E-SYS-*` code are new.

v0.2.2 adds `E-DEC-006` (a failing or unknown HARD policy result blocks APPROVE, previously
folded into `E-DEC-002`) and `E-DEC-007` (APPROVE with a cleared OVERRIDABLE objection requires
`reason_text`, previously raised by `store.decisions` with no catalogue code at all). `E-DEC-002`
now means an OPEN objection only.
"""

from __future__ import annotations

import re
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

_CODE_PATTERN = r"^E-[A-Z]{2,4}-\d{3}$"


class ErrorSpec(BaseModel):
    """One error code's static metadata. Producer: this module (static). Consumer: API error
    responses."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    code: str = Field(pattern=_CODE_PATTERN)
    http_status: int = Field(ge=400, le=599)
    retryable: bool
    message_key: str = Field(min_length=1)


def _spec(code: str, http_status: int, retryable: bool, message_key: str) -> ErrorSpec:
    return ErrorSpec(
        code=code, http_status=http_status, retryable=retryable, message_key=message_key
    )


ERROR_CATALOGUE: dict[str, ErrorSpec] = {
    spec.code: spec
    for spec in (
        _spec("E-DEC-001", 409, False, "decision.stale_approval"),
        _spec("E-DEC-002", 409, False, "decision.open_critical_objection"),
        _spec("E-DEC-003", 403, False, "decision.role_not_allowed"),
        _spec("E-DEC-004", 409, False, "decision.idempotency_conflict"),
        _spec("E-DEC-005", 409, False, "decision.objection_not_answerable"),
        _spec("E-DEC-006", 409, False, "decision.policy_blocked"),
        _spec("E-DEC-007", 409, False, "decision.reason_text_required"),
        _spec("E-AUTH-001", 401, False, "auth.bad_credentials"),
        _spec("E-AUTH-002", 401, False, "auth.token_expired"),
        _spec("E-AUTH-003", 403, False, "auth.role_not_allowed"),
        _spec("E-AUTH-004", 401, False, "auth.token_invalid"),
        _spec("E-AUTH-005", 429, True, "auth.locked_out"),
        _spec("E-AUTH-006", 403, False, "auth.account_disabled"),
        _spec("E-API-001", 413, False, "api.payload_too_large"),
        _spec("E-API-002", 422, False, "api.validation_failed"),
        _spec("E-API-003", 409, False, "api.idempotency_conflict"),
        _spec("E-API-004", 429, True, "api.rate_limited"),
        _spec("E-API-005", 404, False, "api.not_found"),
        _spec("E-API-006", 405, False, "api.method_not_allowed"),
        _spec("E-API-007", 428, False, "api.idempotency_key_missing"),
        _spec("E-API-008", 409, False, "api.action_not_allowed_in_state"),
        _spec("E-SYS-001", 500, True, "sys.unexpected_error"),
        _spec("E-SYS-002", 503, True, "sys.dependency_not_ready"),
    )
}


class _CatalogueUniqueness(BaseModel):
    """Not a contract type: a throwaway model whose validator checks the module-level
    catalogue once at import time, so a duplicate code or message_key fails fast."""

    model_config = ConfigDict(frozen=True)

    @model_validator(mode="after")
    def _codes_and_message_keys_are_unique(self) -> Self:
        message_keys = [spec.message_key for spec in ERROR_CATALOGUE.values()]
        if len(message_keys) != len(set(message_keys)):
            raise ValueError("ERROR_CATALOGUE has a duplicate message_key")
        for code, spec in ERROR_CATALOGUE.items():
            if code != spec.code:
                raise ValueError(f"ERROR_CATALOGUE key {code!r} does not match spec.code")
            if not re.fullmatch(_CODE_PATTERN, code):
                raise ValueError(f"ERROR_CATALOGUE key {code!r} does not match {_CODE_PATTERN!r}")
        return self


_CatalogueUniqueness()
