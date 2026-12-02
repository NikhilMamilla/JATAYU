"""`StoreAgentWriter` contract checks: binds to one (case_id, run_no, agent), rejects a foreign
producer, rejects an unknown ev_id, and is idempotent."""

from __future__ import annotations

import sqlite3

import pytest
from tests.store.conftest import FakeClock

from saakshya.contracts.documents import Document
from saakshya.contracts.enums import AgentName, DocType, ExtractionSource, FactBasis, Severity
from saakshya.contracts.evidence import Evidence
from saakshya.contracts.findings import Finding
from saakshya.contracts.ids import make_ev_id
from saakshya.contracts.messages import AgentMessage
from saakshya.store import db
from saakshya.store.agent_writer import ForeignAgentError, StoreAgentWriter, UnknownEvidenceError
from saakshya.store.repos import cases, documents, evidence, findings, messages
from saakshya.store.repos.evidence import StoreEvidenceResolver

pytestmark = pytest.mark.unit

_CASE_ID = "CASE-WRITER01"
_SHA = "b" * 64
_EV_ID = make_ev_id(_SHA, "T", 1, 1)


def _writer(
    conn: sqlite3.Connection, clock: FakeClock, *, agent: AgentName, run_no: int = 1
) -> StoreAgentWriter:
    return StoreAgentWriter(
        conn, clock, StoreEvidenceResolver(conn), case_id=_CASE_ID, run_no=run_no, agent=agent
    )


@pytest.fixture(autouse=True)
def _seed_case_and_evidence(conn: sqlite3.Connection, clock: FakeClock) -> None:
    with db.transaction(conn):
        cases.insert_case(
            conn,
            case_id=_CASE_ID,
            applicant_name="Writer Co",
            created_by="user-1",
            synthetic=True,
            at=clock.now(),
        )
        documents.insert_document(
            conn,
            Document(
                doc_id="DOC-1",
                case_id=_CASE_ID,
                sha256=_SHA,
                doc_type=DocType.BANK_STATEMENT,
                page_count=1,
                size_bytes=1,
            ),
            at=clock.now(),
        )
        evidence.insert_evidence(
            conn,
            Evidence(
                ev_id=_EV_ID,
                case_id=_CASE_ID,
                doc_id="DOC-1",
                page=1,
                row=1,
                kind="T",
                extraction_source=ExtractionSource.PDF_TEXT,
                text_excerpt="row",
                created_run_no=1,
            ),
        )


def _finding(agent: AgentName, ev_ids: tuple[str, ...] = (_EV_ID,)) -> Finding:
    return Finding(
        finding_id="FINDING-W1",
        code="BALANCE_BREAK",
        severity=Severity.HIGH,
        basis=FactBasis.CONTRADICTION,
        agent=agent,
        run_no=1,
        summary="test",
        ev_ids=ev_ids,
    )


def test_write_finding_succeeds_for_matching_agent(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    writer = _writer(conn, clock, agent=AgentName.CASH_FLOW)
    writer.write_finding(_finding(AgentName.CASH_FLOW))
    (fetched,) = findings.list_findings(conn, _CASE_ID, 1)
    assert fetched.finding_id == "FINDING-W1"


def test_write_finding_rejects_foreign_agent(conn: sqlite3.Connection, clock: FakeClock) -> None:
    writer = _writer(conn, clock, agent=AgentName.FRAUD)
    with pytest.raises(ForeignAgentError):
        writer.write_finding(_finding(AgentName.CASH_FLOW))


def test_write_finding_rejects_unknown_ev_id(conn: sqlite3.Connection, clock: FakeClock) -> None:
    writer = _writer(conn, clock, agent=AgentName.CASH_FLOW)
    unknown_ev = make_ev_id(_SHA, "T", 2, 2)
    with pytest.raises(UnknownEvidenceError):
        writer.write_finding(_finding(AgentName.CASH_FLOW, ev_ids=(unknown_ev,)))


def test_write_finding_is_idempotent(conn: sqlite3.Connection, clock: FakeClock) -> None:
    writer = _writer(conn, clock, agent=AgentName.CASH_FLOW)
    writer.write_finding(_finding(AgentName.CASH_FLOW))
    writer.write_finding(_finding(AgentName.CASH_FLOW))
    assert len(findings.list_findings(conn, _CASE_ID, 1)) == 1


def test_write_message_rejects_foreign_sender(conn: sqlite3.Connection, clock: FakeClock) -> None:
    writer = _writer(conn, clock, agent=AgentName.FRAUD)
    message = AgentMessage(
        msg_id="MSG-W1",
        run_id="RUN-1",
        frm=AgentName.CASH_FLOW,
        to=AgentName.FRAUD,
        kind="FINDING",
        severity=Severity.INFO,
        code="NOTE",
        text="hi",
    )
    with pytest.raises(ForeignAgentError):
        writer.write_message(message)


def test_write_message_succeeds_for_matching_sender(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    writer = _writer(conn, clock, agent=AgentName.FRAUD)
    message = AgentMessage(
        msg_id="MSG-W2",
        run_id="RUN-1",
        frm=AgentName.FRAUD,
        to=AgentName.CASH_FLOW,
        kind="FINDING",
        severity=Severity.INFO,
        code="NOTE",
        text="hi",
    )
    writer.write_message(message)
    assert len(messages.list_messages(conn, _CASE_ID, 1)) == 1
