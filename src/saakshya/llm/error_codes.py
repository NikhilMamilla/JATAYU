"""E-LLM error code names, for use inside the `llm` layer and its tests.

Owner: Saket. Allowed imports: standard library only. Status: IMPLEMENTED.

The codes themselves (HTTP status, retryable flag, i18n key) are defined once, in
`contracts.errors.ERROR_CATALOGUE` (CCR-002 decision D9). This module only gives the eight codes
Python names so callers do not repeat string literals. A test checks that every name here is a key
of the catalogue, so the two can never drift apart.
"""

from __future__ import annotations

from typing import Final

E_LLM_UNREACHABLE: Final = "E-LLM-001"  # server down or wrong host
E_LLM_TIMEOUT: Final = "E-LLM-002"  # HTTP timeout
E_LLM_MODEL_MISSING: Final = "E-LLM-003"  # model not pulled (404)
E_LLM_SCHEMA_INVALID: Final = "E-LLM-004"  # still invalid after the one re-ask
E_LLM_OVER_BUDGET: Final = "E-LLM-005"  # the agent's calls, tokens or time are used up
E_LLM_EMPTY_OUTPUT: Final = "E-LLM-006"  # the model answered with nothing
E_LLM_INPUT_TOO_LONG: Final = "E-LLM-007"  # rejected locally, before any call
E_LLM_PROMPT_INVALID: Final = "E-LLM-008"  # unknown prompt, version, variable or schema (R-SK-05)

ALL_LLM_ERROR_CODES: Final = (
    E_LLM_UNREACHABLE,
    E_LLM_TIMEOUT,
    E_LLM_MODEL_MISSING,
    E_LLM_SCHEMA_INVALID,
    E_LLM_OVER_BUDGET,
    E_LLM_EMPTY_OUTPUT,
    E_LLM_INPUT_TOO_LONG,
    E_LLM_PROMPT_INVALID,
)
