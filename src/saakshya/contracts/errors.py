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

v0.2.5 (CCR-005 item 5) adds `E-SYS-003` (a stored record no longer validates against the
current contract schema on read — a data-integrity fault, not a transient one, so
`retryable=False` unlike the other `E-SYS-*` codes) and `E-API-009` (username already taken,
Rishith's request #8; not raised yet — the admin user-creation path is not built). Both are
catalogue completeness only, same as every `E-ING-*`/`E-LLM-*`/`E-POL-*` code.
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
        # E-DEC-008 (contracts 1.7.0, CCR-012): APPROVE by the person who opened the case.
        _spec("E-DEC-008", 403, False, "decision.creator_cannot_approve"),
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
        _spec("E-API-009", 409, False, "api.username_taken"),
        _spec("E-SYS-001", 500, True, "sys.unexpected_error"),
        _spec("E-SYS-002", 503, True, "sys.dependency_not_ready"),
        _spec("E-SYS-003", 500, False, "sys.rehydration_invalid"),
        # E-UPL-*/E-ING-* (CCR-001 items 10, amendment A-4): PROVISIONAL until Hansika's
        # ingestion design note defines their final meaning/trigger text (checklist item 13).
        _spec("E-UPL-001", 404, False, "upload.session_not_found"),
        _spec("E-UPL-002", 415, False, "upload.not_pdf"),
        _spec("E-UPL-003", 422, False, "upload.encrypted_or_bad_password"),
        _spec("E-UPL-004", 422, False, "upload.corrupt_or_truncated"),
        _spec("E-UPL-005", 413, False, "upload.too_large"),
        _spec("E-UPL-006", 409, False, "upload.hash_mismatch"),
        _spec("E-UPL-007", 422, False, "upload.empty_file"),
        _spec("E-UPL-008", 409, False, "upload.chunk_conflict"),
        _spec("E-UPL-009", 429, False, "upload.password_attempts_exhausted"),
        _spec("E-UPL-010", 409, False, "upload.doc_short_collision"),
        # Amendment A-5: every E-ING-* entry's http_status is a nominal 422 — E-ING codes are
        # never raised over HTTP (they land in DocumentProfile.error_code and finding params
        # instead); the value is catalogue completeness only, not a real response status.
        # Amendment A-7: every E-ING-* is non-retryable — parsing is deterministic and the
        # orchestrator never retries document content (decision Q2).
        _spec("E-ING-001", 422, False, "ingest.parse_timeout"),
        _spec("E-ING-002", 422, False, "ingest.parse_memory"),
        _spec("E-ING-003", 422, False, "ingest.parser_crash"),
        _spec("E-ING-004", 422, False, "ingest.unsupported_layout"),
        _spec("E-ING-005", 422, False, "ingest.pathological_structure"),
        _spec("E-ING-006", 422, False, "ingest.too_many_rows"),
        _spec("E-ING-007", 422, False, "ingest.non_inr_currency"),
        # E-ING-008..011 (amendment A-4): placeholders for Hansika's PR-2, non-retryable.
        _spec("E-ING-008", 422, False, "ingest.ambiguous_values"),
        _spec("E-ING-009", 422, False, "ingest.conflicting_figures"),
        _spec("E-ING-010", 422, False, "ingest.invalid_fields"),
        _spec("E-ING-011", 422, False, "ingest.unreadable_text"),
        # E-ING-012 (contracts 1.3.0, R-HK-14): a document's account identity conflicts with one already
        # recorded. Any detail text that goes with it is chosen from a fixed word set, never account
        # digits or a holder name.
        _spec("E-ING-012", 422, False, "ingest.account_conflict"),
        # E-LLM-*/E-POL-* (CCR-002 item 9, contracts 0.2.4): never raised over HTTP — nominal
        # statuses, catalogue completeness only, same as E-ING-*.
        _spec("E-LLM-001", 503, True, "llm.unreachable"),
        _spec("E-LLM-002", 504, True, "llm.timeout"),
        _spec("E-LLM-003", 500, False, "llm.model_missing"),
        _spec("E-LLM-004", 500, False, "llm.schema_invalid"),
        _spec("E-LLM-005", 500, False, "llm.over_budget"),
        _spec("E-LLM-006", 500, False, "llm.empty_output"),
        _spec("E-LLM-007", 500, False, "llm.input_too_long"),
        # E-LLM-008 (contracts 1.2.0, R-SK-05): a prompt template or its variables are not valid. Any
        # detail text that goes with it is chosen from a fixed word set, never prompt text or case data.
        _spec("E-LLM-008", 500, False, "llm.prompt_invalid"),
        _spec("E-POL-001", 500, False, "policy.invalid_file"),
        _spec("E-POL-002", 500, False, "policy.duplicate_rule_id"),
        _spec("E-POL-003", 500, False, "policy.unknown_fact"),
        _spec("E-POL-004", 500, False, "policy.unsatisfiable_range"),
        _spec("E-POL-005", 500, False, "policy.type_operator_mismatch"),
        _spec("E-POL-006", 500, False, "policy.hard_rule_on_unknown_not_fail"),
        _spec("E-POL-007", 500, False, "policy.size_or_count_limit"),
        _spec("E-POL-008", 500, False, "policy.bad_section"),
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
