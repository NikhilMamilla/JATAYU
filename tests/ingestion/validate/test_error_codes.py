"""Every code the validators can emit comes from `ERROR_CATALOGUE` (contracts 0.2.3) and is
non-retryable (CCR-001 Addendum A.5). Expected codes are literals, not catalogue reads."""

from __future__ import annotations

import pytest

from saakshya.contracts import ERROR_CATALOGUE
from saakshya.ingestion.validate import password
from saakshya.ingestion.validate.file_checks import ERROR_CODE_BY_OUTCOME, FileCheckOutcome

pytestmark = pytest.mark.unit

EXPECTED = {
    FileCheckOutcome.OK: None,
    FileCheckOutcome.EMPTY: "E-UPL-007",
    FileCheckOutcome.TOO_LARGE: "E-UPL-005",
    FileCheckOutcome.NOT_PDF: "E-UPL-002",
    FileCheckOutcome.TRUNCATED_OR_CORRUPT: "E-UPL-004",
    FileCheckOutcome.ENCRYPTED: "E-UPL-003",
    FileCheckOutcome.TOO_MANY_PAGES: "E-UPL-005",
}


def test_every_outcome_maps_to_the_agreed_code() -> None:
    assert ERROR_CODE_BY_OUTCOME == EXPECTED


@pytest.mark.parametrize(
    "code",
    sorted(
        {c for c in ERROR_CODE_BY_OUTCOME.values() if c is not None}
        | {password.E_UPL_ENCRYPTED, password.E_UPL_CORRUPT}
    ),
)
def test_emitted_code_is_in_the_catalogue_and_not_retryable(code: str) -> None:
    spec = ERROR_CATALOGUE[code]
    assert spec.code == code
    assert spec.retryable is False


def test_password_codes() -> None:
    assert (password.E_UPL_ENCRYPTED, password.E_UPL_CORRUPT) == ("E-UPL-003", "E-UPL-004")
