"""`register_document` refuses a different file whose SHA-256 starts with the same 6 hex characters as a paper
already in the case. Evidence ids carry only those 6 characters (`contracts/ids.py`), so two such files in one case
could not be told apart. The upload service checks this too, but before the store's transaction; this check is the
one two uploads finishing at the same moment cannot pass together."""

from __future__ import annotations

import sqlite3

import pytest
from tests.store.conftest import FakeClock

from saakshya.contracts.audit import AuditAction
from saakshya.contracts.documents import Document
from saakshya.contracts.enums import DocType
from saakshya.store import lifecycle
from saakshya.store.repos import documents

pytestmark = pytest.mark.unit

FIRST = "1c7a93" + "a" * 58
TWIN = "1c7a93" + "b" * 58  # a different file, the same first 6 hex characters


def _case(conn: sqlite3.Connection, clock: FakeClock, name: str = "Short Id Co") -> str:
    case = lifecycle.create_case(
        conn, clock, applicant_name=name, created_by="user-1", request_id=f"req-{name}"
    )
    return case.case_id


def _paper(case_id: str, sha256: str, doc_id: str) -> Document:
    return Document(
        doc_id=doc_id,
        case_id=case_id,
        sha256=sha256,
        doc_type=DocType.BANK_STATEMENT,
        page_count=1,
        size_bytes=1,
    )


def _register(conn: sqlite3.Connection, clock: FakeClock, document: Document) -> Document:
    return lifecycle.register_document(
        conn, clock, document, actor_user_id="user-1", request_id=f"req-{document.doc_id}"
    )


def test_a_different_file_with_the_same_first_6_hex_characters_is_refused_and_writes_nothing(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case_id = _case(conn, clock)
    _register(conn, clock, _paper(case_id, FIRST, "DOC-SHORT-1"))
    with pytest.raises(lifecycle.ShortIdTakenError) as caught:
        _register(conn, clock, _paper(case_id, TWIN, "DOC-SHORT-2"))
    assert caught.value.doc_id == "DOC-SHORT-1"
    assert [d.doc_id for d in documents.list_documents(conn, case_id)] == ["DOC-SHORT-1"]
    assert [e.action for e in lifecycle.list_audit(conn, case_id)] == [
        AuditAction.DOCUMENT_REGISTERED,
        AuditAction.CASE_CREATED,
    ]


def test_the_same_file_again_is_still_an_idempotent_success(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case_id = _case(conn, clock)
    first = _register(conn, clock, _paper(case_id, FIRST, "DOC-SHORT-1"))
    again = _register(conn, clock, _paper(case_id, FIRST, "DOC-SHORT-1"))
    assert again == first
    assert [d.doc_id for d in documents.list_documents(conn, case_id)] == ["DOC-SHORT-1"]
    assert [e.action for e in lifecycle.list_audit(conn, case_id)].count(
        AuditAction.DOCUMENT_REGISTERED
    ) == 1


def test_the_same_first_6_hex_characters_in_two_different_cases_are_both_accepted(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    one, two = _case(conn, clock, "Case One"), _case(conn, clock, "Case Two")
    _register(conn, clock, _paper(one, FIRST, "DOC-SHORT-1"))
    _register(conn, clock, _paper(two, TWIN, "DOC-SHORT-2"))
    assert [d.doc_id for d in documents.list_documents(conn, one)] == ["DOC-SHORT-1"]
    assert [d.doc_id for d in documents.list_documents(conn, two)] == ["DOC-SHORT-2"]


def test_a_file_with_a_different_prefix_in_the_same_case_is_accepted(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case_id = _case(conn, clock)
    _register(conn, clock, _paper(case_id, FIRST, "DOC-SHORT-1"))
    _register(conn, clock, _paper(case_id, "1c7a94" + "a" * 58, "DOC-SHORT-2"))
    assert len(documents.list_documents(conn, case_id)) == 2
