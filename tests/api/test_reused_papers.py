"""Papers other than the bank statement that were already used in another case. Every business here is made up."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from datetime import UTC, date, datetime
from itertools import count
from typing import Any

import pytest
from synthetic.demo import demo_bundle
from synthetic.generator.bundle import CaseBundle
from synthetic.scenarios import build_scenario_a, build_scenario_b
from tests.api.test_reused_statement import _statement

from saakshya.api.reuse_view import ReuseView, reuse_view
from saakshya.contracts.documents import Document
from saakshya.contracts.enums import DocType
from saakshya.store import db
from saakshya.store.db import connect_and_migrate
from saakshya.store.repos import bank_statements, cases, document_slots, documents, parsed_docs

pytestmark = pytest.mark.unit
AT = datetime(2026, 12, 26, 4, 0, tzinfo=UTC)
_sha_no = count(1)


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    yield connection
    connection.close()


def _new_sha() -> str:
    return f"{next(_sha_no):06x}" + "0" * 58


def _file(conn: sqlite3.Connection, case_id: str, kind: DocType, sha: str) -> str:
    doc_id = f"DOC-{next(_sha_no):05d}"
    documents.insert_document(
        conn,
        Document(
            doc_id=doc_id, case_id=case_id, sha256=sha, doc_type=kind, page_count=1, size_bytes=99
        ),
        at=AT,
    )
    return doc_id


def _papers(bundle: CaseBundle) -> list[Any]:
    return [*bundle.kyc_packs, *bundle.loan_applications, *bundle.bureau_reports, *bundle.udyam_records,
            *bundle.gst_returns, *bundle.financial_statements]  # fmt: skip


def _case(conn: sqlite3.Connection, case_id: str, name: str, papers: list[Any]) -> str:
    with db.transaction(conn):
        cases.insert_case(
            conn, case_id=case_id, applicant_name=name, created_by="u", synthetic=True, at=AT
        )
        conn.execute("UPDATE cases SET current_run_no = 1 WHERE case_id = ?", (case_id,))
        for paper in papers:
            parsed_docs.insert_hashed(conn, case_id, 1, paper, at=AT)
    return name


def _account(
    conn: sqlite3.Connection, case_id: str, masked: str, ifsc: str, role: str = "APPLICANT", **how: Any
) -> None:  # fmt: skip
    sha = _new_sha()
    statement = _statement(sha, masked=masked, bank=None, **how).model_copy(
        update={"holder_role": role}
    )
    with db.transaction(conn):
        doc_id = _file(conn, case_id, DocType.BANK_STATEMENT, sha)
        document_slots.insert_slot(
            conn,
            document_slots.SlotRow(doc_id, case_id, role, "CURRENT", "X", ifsc),
            at=AT,
        )
        bank_statements.insert_bank_statement(conn, case_id, 1, statement, at=AT)


def _demo(name: str) -> CaseBundle:
    return demo_bundle(build_scenario_a(1)[0], name)


def _two(conn: sqlite3.Connection, mine: list[Any], theirs: list[Any]) -> list[ReuseView]:
    """What Bhavna Foods is told about Anand Traders."""
    visible = {
        "CASE-A": _case(conn, "CASE-A", "Anand Traders", theirs),
        "CASE-B": _case(conn, "CASE-B", "Bhavna Foods", mine),
    }
    return reuse_view(conn, "CASE-B", visible)


VISIBLE = {"CASE-A": "Anand Traders", "CASE-B": "Bhavna Foods"}
A, B = "Anand Traders", "Bhavna Foods"


@pytest.mark.parametrize(
    "kind",
    [
        DocType.KYC, DocType.UDYAM, DocType.LOAN_APPLICATION, DocType.BUREAU_REPORT, DocType.GST_RETURN_3B,
        DocType.FINANCIAL_STATEMENTS, DocType.ITR, DocType.BANK_STATEMENT,
    ],
)  # fmt: skip
def test_the_same_file_is_found_for_every_kind_of_paper(
    conn: sqlite3.Connection, kind: DocType
) -> None:
    sha = _new_sha()
    _case(conn, "CASE-A", A, [])
    _case(conn, "CASE-B", B, [])
    with db.transaction(conn):
        _file(conn, "CASE-A", kind, sha)
        _file(conn, "CASE-B", kind, sha)
    (hit,) = reuse_view(conn, "CASE-B", VISIBLE)
    assert (hit.other_name, hit.doc_type, hit.how, hit.same_business) == (A, kind, "SAME_FILE", False)  # fmt: skip


@pytest.mark.parametrize(
    ("field", "kind", "how"),
    [
        ("udyam_records", DocType.UDYAM, "SAVED_AGAIN"),
        ("gst_returns", DocType.GST_RETURN_3B, "SAVED_AGAIN"),
        ("financial_statements", DocType.FINANCIAL_STATEMENTS, "SAVED_AGAIN"),
        ("kyc_packs", DocType.KYC, "SAME_PAN"),
        ("bureau_reports", DocType.BUREAU_REPORT, "SAME_PAN"),
        ("loan_applications", DocType.LOAN_APPLICATION, "SAME_PAN"),
    ],
)
def test_a_paper_of_the_other_business_saved_again_is_found(
    conn: sqlite3.Connection, field: str, kind: DocType, how: str
) -> None:
    mine, theirs = _demo(B), _demo(A)
    setattr(mine, field, getattr(_demo(A), field))
    (hit,) = _two(conn, _papers(mine), _papers(theirs))
    assert (hit.doc_type, hit.how, hit.same_business) == (kind, how, False)


def test_a_pan_is_shown_masked(conn: sqlite3.Connection) -> None:
    mine = _demo(B)
    mine.kyc_packs = _demo(A).kyc_packs
    pan = mine.kyc_packs[0].pan
    (hit,) = _two(conn, _papers(mine), _papers(_demo(A)))
    assert pan and hit.detail == f"XXXXXX{pan[-4:]}" and pan not in hit.model_dump_json()


def test_two_businesses_share_nothing(conn: sqlite3.Connection) -> None:
    assert _two(conn, _papers(_demo(B)), _papers(_demo(A))) == []


def test_the_same_business_again_is_said_calmly_and_once(conn: sqlite3.Connection) -> None:
    visible = {
        c: _case(conn, c, name, _papers(_demo(A)))
        for c, name in (("CASE-A", A), ("CASE-B", "ANAND TRADERS"))
    }
    (hit,) = reuse_view(conn, "CASE-B", visible)
    assert hit.same_business and hit.other_case_id == "CASE-A"


def test_the_same_account_is_a_maybe_and_needs_branch_and_digits(conn: sqlite3.Connection) -> None:
    _case(conn, "CASE-A", A, [])
    _case(conn, "CASE-B", B, [])
    _account(conn, "CASE-A", "XXXXXX4417", "SYNT0000001")
    _account(conn, "CASE-B", "XXXXXX4417", "SYNT0000001", start=date(2025, 5, 1))
    (hit,) = reuse_view(conn, "CASE-B", VISIBLE)
    assert (hit.how, hit.detail, hit.doc_type) == ("SAME_ACCOUNT", "4417", DocType.BANK_STATEMENT)


@pytest.mark.parametrize(
    ("masked", "ifsc", "role"),
    [
        ("XXXXXX4418", "SYNT0000001", "APPLICANT"),
        ("XXXXXX4417", "SYNT0000002", "APPLICANT"),
        ("XXXXXX4417", "SYNT0000001", "RELATED_ENTITY"),
    ],
)
def test_another_branch_other_digits_or_another_companys_account_is_no_hit(
    conn: sqlite3.Connection, masked: str, ifsc: str, role: str
) -> None:
    _case(conn, "CASE-A", A, [])
    _case(conn, "CASE-B", B, [])
    _account(conn, "CASE-A", "XXXXXX4417", "SYNT0000001")
    _account(conn, "CASE-B", masked, ifsc, role, start=date(2025, 5, 1))
    assert reuse_view(conn, "CASE-B", VISIBLE) == []
    assert reuse_view(conn, "CASE-A", VISIBLE) == []


def test_the_strongest_hit_comes_first_and_a_removed_case_takes_all_of_them_away(
    conn: sqlite3.Connection,
) -> None:
    sha = _new_sha()
    mine = _demo(B)
    mine.kyc_packs, mine.udyam_records = _demo(A).kyc_packs, _demo(A).udyam_records
    _case(conn, "CASE-A", A, _papers(_demo(A)))
    _case(conn, "CASE-B", B, _papers(mine))
    with db.transaction(conn):
        _file(conn, "CASE-A", DocType.ITR, sha)
        _file(conn, "CASE-B", DocType.ITR, sha)
    assert [(x.how, x.doc_type) for x in reuse_view(conn, "CASE-B", VISIBLE)] == [
        ("SAME_FILE", DocType.ITR), ("SAVED_AGAIN", DocType.UDYAM), ("SAME_PAN", DocType.KYC),
    ]  # fmt: skip
    assert reuse_view(conn, "CASE-B", {"CASE-B": B}) == []  # a case that may not be opened
    with db.transaction(conn):
        cases.mark_removed(conn, "CASE-A", removed_by="u", at=AT)
    assert reuse_view(conn, "CASE-B", VISIBLE) == []


def test_fifty_made_up_businesses_and_the_demo_share_nothing(conn: sqlite3.Connection) -> None:
    names = [f"{first} {last}" for first in ("Anand", "Bhavna", "Chetan", "Deepa", "Eshwar", "Farida", "Gopal", "Harini", "Indira", "Jeevan")
             for last in ("Traders", "Foods", "Textiles", "Steels", "Exports")]  # fmt: skip
    visible = {f"CASE-{i}": _case(conn, f"CASE-{i}", n, _papers(_demo(n))) for i, n in enumerate(names)}  # fmt: skip
    visible["CASE-T"] = _case(
        conn, "CASE-T", "Talari Traders", _papers(demo_bundle(build_scenario_b(1)[0], "Talari Traders"))
    )  # fmt: skip
    for i, (n, seed) in enumerate((("Meruva Textiles", 1), ("Palmora Agro", 2))):
        bundle = demo_bundle(build_scenario_a(seed)[0], n)
        visible[f"CASE-D{i}"] = _case(conn, f"CASE-D{i}", n, _papers(bundle))
    assert len(visible) == 53
    assert {c: hits for c in visible if (hits := reuse_view(conn, c, visible))} == {}
