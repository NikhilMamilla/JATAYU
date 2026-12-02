"""Round-trip and invalid-example tests for codes.py and errors.py."""

from __future__ import annotations

import pytest

from saakshya.contracts.codes import validate_code
from saakshya.contracts.errors import ERROR_CATALOGUE, ErrorSpec

pytestmark = pytest.mark.unit


def test_validate_code_accepts_starter_list_members() -> None:
    assert validate_code("metric", "DSCR") is True
    assert validate_code("finding", "CIRCULAR_TRADING") is True
    assert validate_code("objection", "AGENT_FAILED") is True


def test_validate_code_rejects_unknown() -> None:
    assert validate_code("metric", "NOT_A_REAL_METRIC") is False


def test_validate_code_fails_closed_on_empty_registries() -> None:
    # claim/rule codes have no starter list yet: everything is rejected, not silently accepted.
    assert validate_code("claim", "ANYTHING") is False
    assert validate_code("rule", "ANYTHING") is False


def test_error_catalogue_round_trip() -> None:
    spec = ERROR_CATALOGUE["E-DEC-001"]
    restored = ErrorSpec.model_validate_json(spec.model_dump_json())
    assert restored == spec


def test_error_catalogue_keys_match_their_own_code() -> None:
    for code, spec in ERROR_CATALOGUE.items():
        assert code == spec.code


def test_error_catalogue_message_keys_are_unique() -> None:
    message_keys = [spec.message_key for spec in ERROR_CATALOGUE.values()]
    assert len(message_keys) == len(set(message_keys))


def test_error_catalogue_has_every_ccr004_code() -> None:
    expected = {
        "E-DEC-001",
        "E-DEC-002",
        "E-DEC-003",
        "E-DEC-004",
        "E-DEC-005",
        "E-DEC-006",
        "E-DEC-007",
        "E-AUTH-001",
        "E-AUTH-002",
        "E-AUTH-003",
        "E-AUTH-004",
        "E-AUTH-005",
        "E-AUTH-006",
        "E-API-001",
        "E-API-002",
        "E-API-003",
        "E-API-004",
        "E-API-005",
        "E-API-006",
        "E-API-007",
        "E-API-008",
        "E-SYS-001",
        "E-SYS-002",
    }
    assert expected <= set(ERROR_CATALOGUE)


def test_error_spec_rejects_unknown_field() -> None:
    with pytest.raises(ValueError):
        ErrorSpec.model_validate(
            {
                "code": "E-DEC-001",
                "http_status": 409,
                "retryable": False,
                "message_key": "x",
                "extra": 1,
            }
        )


def test_error_spec_rejects_bad_code_pattern() -> None:
    with pytest.raises(ValueError):
        ErrorSpec(code="bad-code", http_status=409, retryable=False, message_key="x")
