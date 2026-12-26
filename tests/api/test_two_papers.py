"""Two KYC records or two GST returns for the same months block a case. The page says so, and says what to do."""

from __future__ import annotations

from pathlib import Path

import pytest
from synthetic.lab import make as lab
from tests.api.test_changed_row_blocks import BUSINESS, Desk

from saakshya.api.document_files import DocumentFiles
from saakshya.store.original_files import FileOriginalStore

pytestmark = pytest.mark.unit
SAID = {
    "KYC": "This case has two KYC records and the app can't know which one is right, so please start a new case with only the right one.",
    "GST_RETURN_3B": "This case has two GST returns for the same months and the app can't know which one is right, so please start a new case with only the right one.",
}


@pytest.fixture
def desk(tmp_path: Path) -> Desk:
    return Desk(tmp_path)


def _files(trick: str, paper: str = "KYC") -> dict[str, lab.File]:
    return {f.slot: f for f in lab.make(lab.Choice(trick, business=BUSINESS, paper=paper))[0]}


@pytest.mark.parametrize("paper", ["KYC", "GST_RETURN_3B"])
def test_two_of_one_paper_are_named_and_both_stay_visible(
    desk: Desk, paper: str, tmp_path: Path
) -> None:
    desk.h.services._files = DocumentFiles(FileOriginalStore(tmp_path / "originals"), tmp_path)
    case_id = desk.h.create_case(BUSINESS)
    for file in _files("none").values():
        desk.send(case_id, file)
    desk.send(case_id, _files("swap", paper)[paper])
    packet = desk.run(case_id)
    assert packet["blocking"]["blocked"] is True
    assert packet["two_papers"] == SAID[paper]
    papers = [d for d in desk.get(case_id, "/workflow")["documents"] if d["doc_type"] == paper]
    assert len(papers) == 2
    for d in papers:  # the old one can still be opened
        page = desk.h.client.get(f"/api/v1/cases/{case_id}/documents/{d['doc_id']}/pages/1", headers=desk.h.headers("analyst1"))  # fmt: skip
        assert page.status_code == 200
    way = desk.h.client.get(f"/api/v1/insight/cases/{case_id}/way", headers=desk.h.headers("officer1")).json()  # fmt: skip
    assert way["steps"][0]["text"] == SAID[paper]
    assert not any(s["kind"] == "PAPER" for s in way["steps"])  # no paper can help this case


def test_a_case_with_one_of_each_says_nothing(desk: Desk) -> None:
    case_id = desk.h.create_case(BUSINESS)
    for file in _files("none").values():
        desk.send(case_id, file)
    assert desk.run(case_id)["two_papers"] is None
