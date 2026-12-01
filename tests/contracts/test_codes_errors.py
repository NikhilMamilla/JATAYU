"""Round-trip and invalid-example tests for codes.py and errors.py."""

from __future__ import annotations

import pytest

from saakshya.contracts.codes import validate_code
from saakshya.contracts.errors import ERROR_CATALOGUE, ErrorCode, ErrorMeta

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
    meta = ERROR_CATALOGUE[ErrorCode.E_DEC_001]
    restored = ErrorMeta.model_validate_json(meta.model_dump_json())
    assert restored == meta


def test_error_catalogue_covers_every_declared_code() -> None:
    assert set(ERROR_CATALOGUE) == set(ErrorCode)


def test_error_meta_rejects_unknown_field() -> None:
    with pytest.raises(ValueError):
        ErrorMeta.model_validate(
            {
                "code": "E-DEC-001",
                "message": "x",
                "http_status": 409,
                "retryable": False,
                "extra": 1,
            }
        )
