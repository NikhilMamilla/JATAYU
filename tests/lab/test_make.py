"""The papers of the "Try to fool us" page."""

from __future__ import annotations

import re
from io import BytesIO

import pytest
from pypdf import PdfReader
from synthetic.lab.make import PAPERS, TRICKS, Choice, make


@pytest.mark.parametrize("trick", sorted(TRICKS))
def test_the_same_choice_gives_the_same_files(trick: str) -> None:
    first, truth = make(Choice(trick, seed=7))
    again, _ = make(Choice(trick, seed=7))
    assert [f.pdf for f in first] == [
        f.pdf for f in again
    ] or trick == "hide"  # the merged page has a new id
    assert all(f.pdf.startswith(b"%PDF-") for f in first) and truth
    assert {f.slot for f in first} >= {
        "KYC",
        "UDYAM",
        "GST_RETURN_3B",
        "BANK_STATEMENT",
        "LOAN_APPLICATION",
        "FINANCIAL_STATEMENTS",
    }


@pytest.mark.parametrize("paper", sorted(PAPERS))
def test_only_the_chosen_paper_is_swapped(paper: str) -> None:
    honest = {f.slot: f.pdf for f in make(Choice("none", seed=3))[0]}
    mixed = {f.slot: f.pdf for f in make(Choice("swap", seed=3, paper=paper))[0]}
    changed = {slot for slot in honest if honest[slot] != mixed[slot]}
    assert paper in changed and changed <= {paper, "BANK_STATEMENT", "GST_RETURN_3B"}


def test_drawing_a_case_changes_nothing_shared() -> None:
    from tests.ingestion.parsers import bank_styles

    before = bank_styles.OPENING
    make(Choice(trick="circle", seed=4))
    assert before == bank_styles.OPENING == 2_50_000_00


def test_two_businesses_share_no_number() -> None:
    """The check for a paper of another case reads these: a number that every made-up business shares would warn about all of them."""

    def numbers(business: str) -> set[str]:
        text = "".join(
            page.extract_text() for f in make(Choice("none", business=business))[0] for page in PdfReader(BytesIO(f.pdf)).pages
        )  # fmt: skip
        accounts = re.findall(r"Account (?:No|Number)[ .:-]*(\d+)", text)
        found = {*re.findall(r"\bSYNC\w\d{4}\w\b|UDYAM-TS-00-\d{7}", text), *(a[-4:] for a in accounts)}  # fmt: skip
        assert len(found) == 3, found  # a PAN, a Udyam number, an account
        return found

    names = ["Sampurna Foods", "Meruva Textiles", "Ganga Mills", "Hari Tools"]
    seen = [n for name in names for n in numbers(name)]
    assert len(seen) == len(set(seen))
