"""N8: evidence that differs from the saved row under the same id is refused, never dropped without a sign.

A re-run writes every row again and only `created_run_no` differs (measured on the three demo cases, through the real
upload and the real worker), so that field alone may differ."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from synthetic.lab import make as lab
from tests.api.test_changed_row_blocks import BUSINESS, Desk
from tests.api.test_lifecycle_services import _decision_body
from tests.store.conftest import FakeClock

from saakshya.contracts.documents import Document
from saakshya.contracts.enums import DocType, ExtractionSource
from saakshya.contracts.evidence import Evidence
from saakshya.contracts.ids import make_ev_id
from saakshya.store import db
from saakshya.store.ingestion_writer import StoreIngestionWriter
from saakshya.store.repos import cases, documents, evidence
from saakshya.store.write_errors import ConflictingWriteError

pytestmark = pytest.mark.unit

CASE = "CASE-CLASH1"
SAVED = Evidence(
    ev_id=make_ev_id("a" * 64, "T", 1, 1),
    case_id=CASE,
    doc_id="DOC-ONE",
    page=1,
    row=1,
    kind="T",
    extraction_source=ExtractionSource.PDF_TEXT,
    confidence_pct=90,
    text_excerpt="01-04-2026 opening balance",
    created_run_no=1,
)


@pytest.fixture
def ready(conn: sqlite3.Connection, clock: FakeClock) -> sqlite3.Connection:
    with db.transaction(conn):
        cases.insert_case(conn, case_id=CASE, applicant_name="Test Trader", created_by="user-1", synthetic=True, at=clock.now())  # fmt: skip
        for doc_id, letter in (("DOC-ONE", "a"), ("DOC-TWO", "b")):
            document = Document(doc_id=doc_id, case_id=CASE, sha256=letter * 64, doc_type=DocType.BANK_STATEMENT, page_count=1, size_bytes=100)  # fmt: skip
            documents.insert_document(conn, document, at=clock.now())
        assert evidence.insert_evidence(conn, SAVED) is True
    return conn


def _rows(conn: sqlite3.Connection) -> list[tuple[object, ...]]:
    return [tuple(r) for r in conn.execute("SELECT * FROM evidence ORDER BY ev_id")]


@pytest.mark.parametrize("run_no", [1, 2])
def test_the_same_row_again_is_fine_also_from_a_later_run(
    ready: sqlite3.Connection, run_no: int
) -> None:
    before = _rows(ready)
    with db.transaction(ready):
        again = SAVED.model_copy(update={"created_run_no": run_no})
        assert evidence.insert_evidence(ready, again) is False
    assert _rows(ready) == before


@pytest.mark.parametrize(
    "change",
    [
        {"doc_id": "DOC-TWO"},
        {"text_excerpt": "01-04-2026 another line"},
        {"page": 2},
        {"row": 2},
        {"kind": "R"},
        {"extraction_source": ExtractionSource.OCR},
        {"confidence_pct": 89},
        {"confidence_pct": None},
    ],
    ids=lambda change: "-".join(f"{k}={v}" for k, v in change.items()),
)
def test_a_different_row_with_the_same_id_is_refused_and_the_first_one_stays(
    ready: sqlite3.Connection, change: dict[str, object]
) -> None:
    before = _rows(ready)
    with pytest.raises(ConflictingWriteError) as refused, db.transaction(ready):
        evidence.insert_evidence(ready, SAVED.model_copy(update={**change, "created_run_no": 2}))
    assert _rows(ready) == before
    assert (refused.value.table, refused.value.key) == ("evidence", SAVED.ev_id)
    assert (refused.value.case_id, refused.value.run_no) == (CASE, 2)
    for text in (SAVED.text_excerpt, "another line"):
        assert text not in str(refused.value)  # no document text in a message


def test_a_clash_in_the_middle_of_a_paper_saves_none_of_its_rows(
    ready: sqlite3.Connection, clock: FakeClock
) -> None:
    before = _rows(ready)
    new = SAVED.model_copy(update={"ev_id": make_ev_id("a" * 64, "T", 1, 2), "row": 2})
    clash = SAVED.model_copy(update={"text_excerpt": "01-04-2026 another line"})
    writer = StoreIngestionWriter(ready, clock, case_id=CASE, run_no=2)
    with pytest.raises(ConflictingWriteError):
        writer.write_evidence((new, clash))
    assert _rows(ready) == before


def test_a_real_rerun_of_a_paper_with_a_hidden_sentence_still_works(tmp_path: Path) -> None:
    """The one kind of row the demo cases do not have: a scan signal."""
    desk = Desk(tmp_path)
    case_id = desk.h.create_case(BUSINESS)
    for file in lab.make(lab.Choice("hide", business=BUSINESS))[0]:
        desk.send(case_id, file)
    packet = desk.run(case_id)
    before = _rows(desk.h.conn)
    assert desk.h.conn.execute("SELECT COUNT(*) FROM evidence WHERE kind = 'S'").fetchone()[0] > 0
    back = _decision_body(packet, "SEND_BACK", "Please send the application again.")
    assert desk.post(case_id, "/decision", back).status_code == 200
    assert desk.run(case_id)["run_no"] == 2
    assert _rows(desk.h.conn) == before
