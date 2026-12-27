"""H3: every drawn statement that tries to break the reader is read exactly, flagged, or refused with a catalogue
code. A number that is wrong and not flagged is the only real failure; the known ones are named in `KNOWN_GAPS`."""

from __future__ import annotations

import pytest
from tests.ingestion.corpus.cases import CASES, KNOWN_GAPS, outcome

from saakshya.contracts import ERROR_CATALOGUE

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("name", list(CASES))
def test_each_case_comes_out_as_written(name: str) -> None:
    draw, want = CASES[name]
    assert outcome(draw()) == want


def test_every_refusal_has_a_catalogue_code() -> None:
    codes = {
        want.removeprefix("REFUSED ") for _, want in CASES.values() if want.startswith("REFUSED")
    }
    assert codes <= set(ERROR_CATALOGUE)


def test_the_only_wrong_results_are_the_known_gaps() -> None:
    wrong = {name: want for name, (_, want) in CASES.items() if "WRONG" in want}
    assert wrong == KNOWN_GAPS
