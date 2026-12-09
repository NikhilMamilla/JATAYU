"""T-RUN-30..: the result models the parent re-validates, and the lazy `validate` package."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

import saakshya.ingestion.validate as validate_pkg
from saakshya.ingestion.child.results import FileCheckReport, Outcome
from saakshya.ingestion.validate.file_checks import FileCheckOutcome

pytestmark = pytest.mark.unit

GOOD = {
    "ok": True,
    "outcome": "OK",
    "error_code": None,
    "sha256": "a" * 64,
    "size_bytes": 10,
    "page_count": 1,
    "encrypted": False,
    "detail": "ok",
}


def test_run_30_a_well_formed_report_validates() -> None:
    assert FileCheckReport.model_validate(GOOD).page_count == 1


@pytest.mark.parametrize(
    "change",
    [
        {"sha256": "A" * 64},  # not lowercase
        {"sha256": "a" * 63},
        {"error_code": "E-NOPE-999"},  # not in the catalogue
        {"page_count": 0},
        {"size_bytes": -1},
        {"outcome": "PERHAPS"},
        {"ok": "yes"},  # strict: a string is not a bool
        {"detail": "x" * 121},
        {"surprise": 1},  # extra fields are refused
    ],
)
def test_run_31_a_bad_report_is_refused(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        FileCheckReport.model_validate({**GOOD, **change})


def test_run_32_the_outcome_literals_match_file_check_outcome() -> None:
    literal = set(Outcome.__args__)  # type: ignore[attr-defined]
    assert literal == {m.value for m in FileCheckOutcome} | {"PATHOLOGICAL_STRUCTURE"}


def test_run_33_lazy_names_resolve_and_all_is_complete() -> None:
    for name in validate_pkg.__all__:
        assert getattr(validate_pkg, name) is not None
    assert "check_structure" in validate_pkg.__all__


def test_run_34_an_unknown_name_is_an_attribute_error() -> None:
    with pytest.raises(AttributeError, match="no_such_name"):
        validate_pkg.no_such_name  # noqa: B018
