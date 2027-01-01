"""The next-step panel of a case whose bank statement was sent but could not be read: it asks for it again."""

from __future__ import annotations

import contextlib
from pathlib import Path

import pytest
from benchmarks.independent import documents as benchmark
from synthetic.lab import make as lab
from tests.api.test_changed_row_blocks import BUSINESS, Desk

from saakshya.store import db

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


@pytest.mark.parametrize("role", ["RELATED_ENTITY", "PROMOTER"])
def test_the_applicants_statement_unread_is_asked_for_though_another_partys_was_read(
    tmp_path: Path, role: str
) -> None:
    """Sathwik's review of 489: a readable statement of a related company or a promoter does not stand in for the
    applicant's, because the analysis needs the applicant's. The panel asked to start again."""
    desk = Desk(tmp_path)
    case_id = desk.h.create_case(BUSINESS)
    unreadable = next(p.pdf for p in benchmark.case_s1().papers if p.slot == "BANK_STATEMENT")
    for f in lab.make(lab.Choice("none", business=BUSINESS))[0]:
        if f.slot == "BANK_STATEMENT":
            desk.send(case_id, lab.File(f.slot, f.name, unreadable, f.holder, f.role))
            desk.send(case_id, lab.File(f.slot, "other.pdf", f.pdf, "Kavya Agencies", role))
        else:
            desk.send(case_id, f)
    with contextlib.suppress(AssertionError):  # no review packet: the case waits for papers
        desk.run(case_id)
    statements = [
        (d["read_status"], d["holder_role"])
        for d in desk.get(case_id, "/workflow")["documents"]
        if d["doc_type"] == "BANK_STATEMENT"
    ]
    assert sorted(statements) == sorted([("FAILED", "APPLICANT"), ("PARSED", role)])
    way = desk.h.client.get(
        f"/api/v1/insight/cases/{case_id}/way", headers=desk.h.headers("officer1")
    ).json()
    assert [s["text"] for s in way["steps"]] == [
        "The bank statement was sent but could not be read."
    ]


@pytest.mark.parametrize("role", ["RELATED_ENTITY", "PROMOTER"])
def test_only_another_partys_statement_means_the_bank_statement_is_missing(
    tmp_path: Path, role: str
) -> None:
    """Sathwik's second review of 489: nothing was unread, the applicant's statement was never sent."""
    desk = Desk(tmp_path)
    case_id = desk.h.create_case(BUSINESS)
    for f in lab.make(lab.Choice("none", business=BUSINESS))[0]:
        if f.slot == "BANK_STATEMENT":
            desk.send(case_id, lab.File(f.slot, "other.pdf", f.pdf, "Kavya Agencies", role))
        else:
            desk.send(case_id, f)
    assert _steps(desk, case_id) == ["The bank statement is missing."]  # before any analysis
    with contextlib.suppress(AssertionError):  # no review packet: the case waits for papers
        desk.run(case_id)
    (statement,) = (
        d for d in desk.get(case_id, "/workflow")["documents"] if d["doc_type"] == "BANK_STATEMENT"
    )
    assert (statement["read_status"], statement["holder_role"]) == ("PARSED", role)
    assert _steps(desk, case_id) == ["The bank statement is missing."]


def test_a_statement_whose_holder_is_not_known_still_counts(tmp_path: Path) -> None:
    desk = Desk(tmp_path)
    case_id = desk.h.create_case(BUSINESS)
    for f in lab.make(lab.Choice("none", business=BUSINESS))[0]:
        desk.send(case_id, f)
    with db.transaction(desk.h.conn):
        desk.h.conn.execute("DELETE FROM document_slots WHERE case_id = ?", (case_id,))
    (statement,) = (
        d for d in desk.get(case_id, "/workflow")["documents"] if d["doc_type"] == "BANK_STATEMENT"
    )
    assert statement["holder_role"] is None
    assert _steps(desk, case_id) == ["All papers are here."]


def _steps(desk: Desk, case_id: str) -> list[str]:
    way = desk.h.client.get(
        f"/api/v1/insight/cases/{case_id}/way", headers=desk.h.headers("officer1")
    ).json()
    return [s["text"] for s in way["steps"]]
