"""Repository round-trip tests: insert through the typed repo, read back, compare."""

from __future__ import annotations

import sqlite3

import pytest
from tests.store.conftest import FakeClock

from saakshya.contracts.documents import Document
from saakshya.contracts.enums import (
    AgentName,
    CaseStatus,
    DocType,
    ExtractionSource,
    FactBasis,
    MetricStatus,
    Severity,
)
from saakshya.contracts.evidence import Evidence
from saakshya.contracts.findings import Finding
from saakshya.contracts.ids import make_ev_id
from saakshya.contracts.messages import AgentMessage
from saakshya.contracts.metrics import Metric
from saakshya.contracts.period import Period
from saakshya.store import db
from saakshya.store.repos import cases, documents, evidence, findings, messages, metrics

pytestmark = pytest.mark.unit

_SHA = "a" * 64
_CASE_ID = "CASE-TEST01"
_EV_ID = make_ev_id(_SHA, "T", 1, 1)


def _make_case(conn: sqlite3.Connection, clock: FakeClock) -> None:
    with db.transaction(conn):
        cases.insert_case(
            conn,
            case_id=_CASE_ID,
            applicant_name="Test Trader",
            created_by="user-1",
            synthetic=True,
            at=clock.now(),
        )


def _make_document_and_evidence(conn: sqlite3.Connection, clock: FakeClock) -> Document:
    document = Document(
        doc_id="DOC-TEST01",
        case_id=_CASE_ID,
        sha256=_SHA,
        doc_type=DocType.BANK_STATEMENT,
        page_count=3,
        size_bytes=1024,
    )
    with db.transaction(conn):
        documents.insert_document(conn, document, at=clock.now())
        evidence.insert_evidence(
            conn,
            Evidence(
                ev_id=_EV_ID,
                case_id=_CASE_ID,
                doc_id=document.doc_id,
                page=1,
                row=1,
                kind="T",
                extraction_source=ExtractionSource.PDF_TEXT,
                text_excerpt="01-04-2026 opening balance",
                created_run_no=1,
            ),
        )
    return document


def test_insert_and_get_case(conn: sqlite3.Connection, clock: FakeClock) -> None:
    _make_case(conn, clock)
    record = cases.get_case(conn, _CASE_ID)
    assert record is not None
    assert record.case_id == _CASE_ID
    assert record.case_version == 1
    assert record.current_run_no is None
    assert record.synthetic is True
    assert record.applicant_name == "Test Trader"


def test_case_applicant_name_is_sanitised(conn: sqlite3.Connection, clock: FakeClock) -> None:
    """CCR-005 item 2 (request 5a): a control or bidi-override character in the raw name must
    not reach `CaseRecord.applicant_name`, same principle as CCR-001 J1's document display
    names."""
    with db.transaction(conn):
        cases.insert_case(
            conn,
            case_id="CASE-SANITISE01",
            applicant_name="Evil‮Corp\x00",
            created_by="user-1",
            synthetic=True,
            at=clock.now(),
        )
    record = cases.get_case(conn, "CASE-SANITISE01")
    assert record is not None
    assert record.applicant_name == "EvilCorp"


def test_case_applicant_name_blank_after_sanitising_is_none(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    with db.transaction(conn):
        cases.insert_case(
            conn,
            case_id="CASE-SANITISE02",
            applicant_name="‮\x00",
            created_by="user-1",
            synthetic=True,
            at=clock.now(),
        )
    record = cases.get_case(conn, "CASE-SANITISE02")
    assert record is not None
    assert record.applicant_name is None


def test_get_case_missing_returns_none(conn: sqlite3.Connection) -> None:
    assert cases.get_case(conn, "CASE-DOES-NOT-EXIST") is None


def test_update_case_status_bumps_version(conn: sqlite3.Connection, clock: FakeClock) -> None:
    _make_case(conn, clock)
    with db.transaction(conn):
        record = cases.update_case_status(
            conn, case_id=_CASE_ID, status=CaseStatus.QUEUED, current_run_no=1, at=clock.now()
        )
    assert record.status.value == "QUEUED"
    assert record.case_version == 2
    assert record.current_run_no == 1


def test_insert_document_is_idempotent_on_case_and_sha256(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _make_case(conn, clock)
    document = Document(
        doc_id="DOC-A",
        case_id=_CASE_ID,
        sha256=_SHA,
        doc_type=DocType.BANK_STATEMENT,
        page_count=1,
        size_bytes=10,
    )
    with db.transaction(conn):
        first = documents.insert_document(conn, document, at=clock.now())
        second = documents.insert_document(conn, document, at=clock.now())
    assert first is True
    assert second is False
    assert len(documents.list_documents(conn, _CASE_ID)) == 1


def test_evidence_round_trip(conn: sqlite3.Connection, clock: FakeClock) -> None:
    _make_case(conn, clock)
    _make_document_and_evidence(conn, clock)
    assert evidence.evidence_exists(conn, _EV_ID, _CASE_ID)
    fetched = evidence.get_evidence(conn, _EV_ID, _CASE_ID)
    assert fetched is not None
    assert fetched.ev_id == _EV_ID
    assert evidence.evidence_exists(conn, _EV_ID, "CASE-OTHER") is False


def test_evidence_resolves_in_two_cases_sharing_the_same_file(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """The same synthetic file (same sha256, so the same content-hash-derived `ev_id`)
    uploaded to two different cases must resolve in both — the primary key is
    `(case_id, ev_id)`, not `ev_id` alone."""
    other_case_id = "CASE-TEST02"
    with db.transaction(conn):
        cases.insert_case(
            conn,
            case_id=other_case_id,
            applicant_name="Other Trader",
            created_by="user-1",
            synthetic=True,
            at=clock.now(),
        )
    _make_case(conn, clock)
    _make_document_and_evidence(conn, clock)

    other_document = Document(
        doc_id="DOC-TEST02",
        case_id=other_case_id,
        sha256=_SHA,
        doc_type=DocType.BANK_STATEMENT,
        page_count=3,
        size_bytes=1024,
    )
    with db.transaction(conn):
        documents.insert_document(conn, other_document, at=clock.now())
        inserted = evidence.insert_evidence(
            conn,
            Evidence(
                ev_id=_EV_ID,
                case_id=other_case_id,
                doc_id=other_document.doc_id,
                page=1,
                row=1,
                kind="T",
                extraction_source=ExtractionSource.PDF_TEXT,
                text_excerpt="01-04-2026 opening balance",
                created_run_no=1,
            ),
        )

    assert inserted is True
    assert evidence.evidence_exists(conn, _EV_ID, _CASE_ID)
    assert evidence.evidence_exists(conn, _EV_ID, other_case_id)


def test_metric_round_trip(conn: sqlite3.Connection, clock: FakeClock) -> None:
    _make_case(conn, clock)
    _make_document_and_evidence(conn, clock)
    period = Period(kind="MONTH", start="2026-04-01", end="2026-04-30", label="2026-04")
    metric = Metric(
        metric_id="METRIC-1",
        code="TOTAL_INFLOW",
        value=10000,
        unit="PAISE",
        formula_id="fin.total_inflow",
        formula_version=1,
        input_ev_ids=(_EV_ID,),
        period=period,
        status=MetricStatus.OK,
        agent=AgentName.CASH_FLOW,
        run_no=1,
    )
    with db.transaction(conn):
        inserted = metrics.insert_metric(conn, _CASE_ID, metric, at=clock.now())
    assert inserted is True
    (fetched,) = metrics.list_metrics(conn, _CASE_ID, 1)
    assert fetched == metric


def test_finding_round_trip(conn: sqlite3.Connection, clock: FakeClock) -> None:
    _make_case(conn, clock)
    _make_document_and_evidence(conn, clock)
    finding = Finding(
        finding_id="FINDING-1",
        code="BALANCE_BREAK",
        severity=Severity.HIGH,
        basis=FactBasis.CONTRADICTION,
        agent=AgentName.CASH_FLOW,
        run_no=1,
        summary="Balance break on 2026-04-05",
        params={
            "break_kind": "ROW",
            "stated_paise": 100,
            "computed_paise": 200,
            "diff_paise": 100,
        },
        ev_ids=(_EV_ID,),
    )
    with db.transaction(conn):
        findings.insert_finding(conn, _CASE_ID, finding, at=clock.now())
    (fetched,) = findings.list_findings(conn, _CASE_ID, 1)
    assert fetched == finding


def test_message_round_trip_assigns_increasing_seq(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _make_case(conn, clock)
    first = AgentMessage(
        msg_id="MSG-1",
        run_id="RUN-1",
        frm=AgentName.FRAUD,
        to=AgentName.CREDIT_RISK,
        kind="FINDING",
        severity=Severity.INFO,
        code="NOTE",
        text="first",
    )
    second = first.model_copy(update={"msg_id": "MSG-2", "text": "second"})
    with db.transaction(conn):
        messages.insert_message(conn, _CASE_ID, 1, first, at=clock.now())
        messages.insert_message(conn, _CASE_ID, 1, second, at=clock.now())
    fetched = messages.list_messages(conn, _CASE_ID, 1)
    assert [m.msg_id for m in fetched] == ["MSG-1", "MSG-2"]
