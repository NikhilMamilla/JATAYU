"""The next-step panel of a case whose bank statement was sent but could not be read: it asks for it again."""

from __future__ import annotations

import contextlib
from pathlib import Path

import pytest
from benchmarks.independent import documents as benchmark
from synthetic.lab import make as lab
from tests.api.test_changed_row_blocks import BUSINESS, Desk

pytestmark = pytest.mark.unit


def test_an_unread_statement_is_asked_for_again_not_called_here(tmp_path: Path) -> None:
    desk = Desk(tmp_path)
    case_id = desk.h.create_case(BUSINESS)
    unreadable = next(p.pdf for p in benchmark.case_s1().papers if p.slot == "BANK_STATEMENT")
    for f in lab.make(lab.Choice("none", business=BUSINESS))[0]:
        desk.send(
            case_id,
            lab.File(f.slot, f.name, unreadable, f.holder, f.role)
            if f.slot == "BANK_STATEMENT"
            else f,
        )
    with contextlib.suppress(AssertionError):  # no review packet: the case waits for papers
        desk.run(case_id)
    doc = next(
        d for d in desk.get(case_id, "/workflow")["documents"] if d["doc_type"] == "BANK_STATEMENT"
    )
    assert doc["read_status"] == "FAILED"
    way = desk.h.client.get(
        f"/api/v1/insight/cases/{case_id}/way", headers=desk.h.headers("officer1")
    ).json()
    texts = [s["text"] for s in way["steps"]]
    assert "All papers are here." not in texts
    assert texts == ["The bank statement was sent but could not be read."]
