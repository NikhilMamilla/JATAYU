"""A bank statement that was already used in another case (Hansika, 25 Dec 2026).

The warning is a read: it names the other case, changes no grade and blocks nothing. Two ways to find it: the same
file (same `documents.sha256`), and the same statement saved again as a different file (last four digits, bank, period
and the first and last five rows)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta

import pytest
from synthetic.lab.make import Choice, make

from saakshya.api.reuse_view import reuse_view
from saakshya.contracts.documents import Document
from saakshya.contracts.enums import DocType
from saakshya.contracts.ids import make_ev_id
from saakshya.contracts.parsed import BankStatement
from saakshya.contracts.transactions import Transaction
from saakshya.store import db
from saakshya.store.db import connect_and_migrate
from saakshya.store.repos import bank_statements, cases, documents

pytestmark = pytest.mark.unit

_NOW = datetime(2026, 12, 25, 10, 0, 0, tzinfo=UTC)
_VISIBLE = {"CASE-A": "Anand Traders", "CASE-B": "Bhavna Foods"}


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


def _sha(tag: str) -> str:
    return (tag.encode().hex() * 64)[:64]


def _rows(sha: str, count: int = 14, *, step: int = 1, start: int = 5_000_00) -> list[Transaction]:
    balance, out = start, []
    for i in range(count):
        credit = i % 3 != 2
        amount = (20_000 + 1_300 * (i + step)) * 100
        balance += amount if credit else -amount
        out.append(
            Transaction(
                ev_id=make_ev_id(sha, "T", 1, i + 1),
                statement_id=f"STMT-{sha[:6].upper()}-01",
                account_holder_key="APPLICANT",
                account_no_hash="b" * 64,
                seq=i,
                txn_date=date(2025, 4, 1) + timedelta(days=9 * i),
                direction="CR" if credit else "DR",
                amount_paise=amount,
                balance_after_paise=balance,
                narration=f"NEFT {i}",
            )
        )
    return out


def _statement(
    sha: str,
    *,
    txns: list[Transaction] | None = None,
    masked: str | None = "XXXXXX4321",
    bank: str | None = "HDFC Bank",
    start: date = date(2025, 4, 1),
    end: date = date(2026, 3, 31),
) -> BankStatement:
    return BankStatement(
        statement_id=f"STMT-{sha[:6].upper()}-01",
        doc_ev_id=make_ev_id(sha, "P", 1, 0),
        account_holder_key="APPLICANT",
        account_no_hash="b" * 64,
        account_no_masked=masked,
        bank_name=bank,
        holder_role="APPLICANT",
        account_type="CURRENT",
        period_start=start,
        period_end=end,
        transactions=tuple(txns if txns is not None else _rows(sha)),
    )


def _case(
    conn: sqlite3.Connection, case_id: str, *, sha: str, statement: BankStatement | None
) -> None:
    """A case with one bank statement file, and (when given) what was read from it in run 1."""
    with db.transaction(conn):
        cases.insert_case(
            conn, case_id=case_id, applicant_name="X", created_by="u", synthetic=True, at=_NOW
        )
        conn.execute("UPDATE cases SET current_run_no = 1 WHERE case_id = ?", (case_id,))
        documents.insert_document(
            conn,
            Document(
                doc_id=f"DOC-{case_id[-1]}0001",
                case_id=case_id,
                sha256=sha,
                doc_type=DocType.BANK_STATEMENT,
                page_count=2,
                size_bytes=2048,
            ),
            at=_NOW,
        )
        if statement is not None:
            bank_statements.insert_bank_statement(conn, case_id, 1, statement, at=_NOW)


def _remove(conn: sqlite3.Connection, case_id: str) -> None:
    with db.transaction(conn):
        cases.mark_removed(conn, case_id, removed_by="u", at=_NOW)


# ------------------------------------------------------------------ step 1: the same file


def test_the_same_file_in_two_cases_names_the_first_case(conn: sqlite3.Connection) -> None:
    sha = _sha("one")
    _case(conn, "CASE-A", sha=sha, statement=_statement(sha))
    _case(conn, "CASE-B", sha=sha, statement=_statement(sha))
    found = reuse_view(conn, "CASE-B", _VISIBLE)
    assert [(x.other_case_id, x.other_name, x.how) for x in found] == [
        ("CASE-A", "Anand Traders", "SAME_FILE")
    ]


def test_the_same_file_is_found_before_anything_was_read(conn: sqlite3.Connection) -> None:
    sha = _sha("one")
    _case(conn, "CASE-A", sha=sha, statement=None)
    _case(conn, "CASE-B", sha=sha, statement=None)
    assert [x.how for x in reuse_view(conn, "CASE-B", _VISIBLE)] == ["SAME_FILE"]


def test_a_case_alone_gives_no_warning(conn: sqlite3.Connection) -> None:
    sha = _sha("one")
    _case(conn, "CASE-A", sha=sha, statement=_statement(sha))
    assert reuse_view(conn, "CASE-A", _VISIBLE) == []


def test_a_removed_case_gives_no_warning_anywhere(conn: sqlite3.Connection) -> None:
    sha = _sha("one")
    _case(conn, "CASE-A", sha=sha, statement=_statement(sha))
    _case(conn, "CASE-B", sha=sha, statement=_statement(sha))
    assert reuse_view(conn, "CASE-B", _VISIBLE)
    _remove(conn, "CASE-A")
    assert reuse_view(conn, "CASE-B", _VISIBLE) == []


def test_only_a_paper_of_the_same_kind_counts(conn: sqlite3.Connection) -> None:
    """The same bytes filed as a GST return in the other case are not a reused bank statement."""
    sha = _sha("one")
    _case(conn, "CASE-A", sha=sha, statement=None)
    conn.execute("UPDATE documents SET doc_type = 'GST_RETURN_3B' WHERE case_id = 'CASE-A'")
    _case(conn, "CASE-B", sha=sha, statement=None)
    assert reuse_view(conn, "CASE-B", _VISIBLE) == []


def test_a_case_the_officer_may_not_open_is_not_named(conn: sqlite3.Connection) -> None:
    sha = _sha("one")
    _case(conn, "CASE-A", sha=sha, statement=_statement(sha))
    _case(conn, "CASE-B", sha=sha, statement=_statement(sha))
    assert reuse_view(conn, "CASE-B", {"CASE-B": "Bhavna Foods"}) == []


# ------------------------------------------------------------------ step 2: saved again


def test_a_statement_saved_again_as_another_file_is_found(conn: sqlite3.Connection) -> None:
    first, again = _sha("first"), _sha("again")
    _case(conn, "CASE-A", sha=first, statement=_statement(first, txns=_rows(first)))
    _case(conn, "CASE-B", sha=again, statement=_statement(again, txns=_rows(again)))
    found = reuse_view(conn, "CASE-B", _VISIBLE)
    assert [(x.other_case_id, x.how) for x in found] == [("CASE-A", "SAVED_AGAIN")]


def test_the_same_file_is_said_once_not_twice(conn: sqlite3.Connection) -> None:
    sha = _sha("one")
    _case(conn, "CASE-A", sha=sha, statement=_statement(sha))
    _case(conn, "CASE-B", sha=sha, statement=_statement(sha))
    assert len(reuse_view(conn, "CASE-B", _VISIBLE)) == 1


def test_two_honest_customers_of_the_same_bank_give_no_warning(conn: sqlite3.Connection) -> None:
    """Same bank, same year, even the same last four digits: the rows are not the same."""
    a, b = _sha("honest-a"), _sha("honest-b")
    _case(conn, "CASE-A", sha=a, statement=_statement(a, txns=_rows(a, step=1)))
    _case(conn, "CASE-B", sha=b, statement=_statement(b, txns=_rows(b, step=4, start=9_000_00)))
    assert reuse_view(conn, "CASE-B", _VISIBLE) == []


@pytest.mark.parametrize(
    ("change", "found"),
    [
        ({"masked": "XXXXXX9999"}, []),
        ({"bank": "ICICI Bank"}, []),
        ({"start": date(2025, 5, 1)}, [("NEARLY_SAME", "14 of 14")]),
        ({"end": date(2026, 2, 28)}, [("NEARLY_SAME", "14 of 14")]),
    ],
)
def test_one_different_part_is_no_match(
    conn: sqlite3.Connection, change: dict[str, object], found: list[tuple[str, str]]
) -> None:
    """Another account or bank: nothing. Another period with the same rows is not `SAVED_AGAIN`, but since H5 it is
    `NEARLY_SAME`: the rows are compared without the period."""
    a, b = _sha("first"), _sha("again")
    _case(conn, "CASE-A", sha=a, statement=_statement(a))
    _case(conn, "CASE-B", sha=b, statement=_statement(b, **change))  # type: ignore[arg-type]
    assert [(x.how, x.detail) for x in reuse_view(conn, "CASE-B", _VISIBLE)] == found


def test_a_changed_row_at_the_start_or_end_is_no_match_but_one_in_the_middle_is_still_found(
    conn: sqlite3.Connection,
) -> None:
    """Only the first and last five rows are compared, so a statement with a number changed in the middle is still the
    same statement. A change in the first or last five rows is not `SAVED_AGAIN`; since H5 it is found as `NEARLY_SAME`."""
    a, b = _sha("first"), _sha("again")
    rows = _rows(b)
    middle = rows[7].model_copy(update={"amount_paise": rows[7].amount_paise + 1_00})
    _case(conn, "CASE-A", sha=a, statement=_statement(a))
    _case(conn, "CASE-B", sha=b, statement=_statement(b, txns=[*rows[:7], middle, *rows[8:]]))
    assert [x.how for x in reuse_view(conn, "CASE-B", _VISIBLE)] == ["SAVED_AGAIN"]
    edge = rows[0].model_copy(update={"amount_paise": rows[0].amount_paise + 1_00})
    with db.transaction(conn):
        conn.execute("DELETE FROM bank_statements WHERE case_id = 'CASE-B'")
        bank_statements.insert_bank_statement(
            conn, "CASE-B", 1, _statement(b, txns=[edge, *rows[1:]]), at=_NOW
        )
    assert [(x.how, x.detail) for x in reuse_view(conn, "CASE-B", _VISIBLE)] == [
        ("NEARLY_SAME", "13 of 14")
    ]


def test_a_statement_with_almost_no_rows_is_never_matched(conn: sqlite3.Connection) -> None:
    """Two empty or one-row statements of one bank and one period would be 'the same' by accident."""
    a, b = _sha("first"), _sha("again")
    _case(conn, "CASE-A", sha=a, statement=_statement(a, txns=_rows(a, 2)))
    _case(conn, "CASE-B", sha=b, statement=_statement(b, txns=_rows(b, 2)))
    assert reuse_view(conn, "CASE-B", _VISIBLE) == []


def test_a_removed_case_is_not_found_by_the_rows_either(conn: sqlite3.Connection) -> None:
    a, b = _sha("first"), _sha("again")
    _case(conn, "CASE-A", sha=a, statement=_statement(a))
    _case(conn, "CASE-B", sha=b, statement=_statement(b))
    _remove(conn, "CASE-A")
    assert reuse_view(conn, "CASE-B", _VISIBLE) == []


# ------------------------------------------------------------------ 50 different made-up statements


def test_fifty_different_made_up_statements_give_no_false_alarm() -> None:
    """Real PDF files of `synthetic/lab/make.py`, read by the real bank reader, each in a case of its own."""
    from saakshya.ingestion.bank_evidence import StatementIdentity, to_bank_statement
    from saakshya.ingestion.child.tasks import _statement_report
    from saakshya.ingestion.parsers.bank.parse import parse_bank_statement

    connection = connect_and_migrate(":memory:")
    visible: dict[str, str] = {}
    try:
        for seed in range(1, 51):
            files, _ = make(Choice("none", seed=seed, amount=1_00_000 + 7_000 * seed))
            pdf = next(f.pdf for f in files if f.slot == "BANK_STATEMENT")
            read = parse_bank_statement(pdf)
            assert read.statement is not None, read.failure
            sha = _sha(f"made-up-{seed}")
            converted = to_bank_statement(
                _statement_report(read.statement),
                StatementIdentity(
                    case_id=f"CASE-{seed}",
                    doc_id=f"DOC-{seed}",
                    doc_sha256=sha,
                    run_no=1,
                    account_holder_key="APPLICANT",
                    account_no_hash="c" * 64,
                    holder_role="APPLICANT",
                    account_type="CURRENT",
                ),
            )
            assert converted.statement is not None, converted.detail
            case_id = f"CASE-{seed}"
            visible[case_id] = f"Business {seed}"
            with db.transaction(connection):
                cases.insert_case(
                    connection,
                    case_id=case_id,
                    applicant_name="X",
                    created_by="u",
                    synthetic=True,
                    at=_NOW,
                )
                connection.execute(
                    "UPDATE cases SET current_run_no = 1 WHERE case_id = ?", (case_id,)
                )
                documents.insert_document(
                    connection,
                    Document(
                        doc_id=f"DOC-{seed}",
                        case_id=case_id,
                        sha256=sha,
                        doc_type=DocType.BANK_STATEMENT,
                        page_count=1,
                        size_bytes=1024,
                    ),
                    at=_NOW,
                )
                bank_statements.insert_bank_statement(
                    connection, case_id, 1, converted.statement, at=_NOW
                )
        assert {
            x: reuse_view(connection, x, visible)
            for x in visible
            if reuse_view(connection, x, visible)
        } == {}
    finally:
        connection.close()


def test_the_same_made_up_statement_twice_is_found() -> None:
    """The other half of the check above: the real reader and the rows compare equal for a real repeat."""
    from saakshya.ingestion.bank_evidence import StatementIdentity, to_bank_statement
    from saakshya.ingestion.child.tasks import _statement_report
    from saakshya.ingestion.parsers.bank.parse import parse_bank_statement

    files, _ = make(Choice("none", seed=11))
    pdf = next(f.pdf for f in files if f.slot == "BANK_STATEMENT")
    read = parse_bank_statement(pdf)
    assert read.statement is not None
    connection = connect_and_migrate(":memory:")
    try:
        for tag in ("A", "B"):
            sha = _sha(f"copy-{tag}")  # a different file name and bytes, the same statement
            converted = to_bank_statement(
                _statement_report(read.statement),
                StatementIdentity(
                    case_id=f"CASE-{tag}",
                    doc_id=f"DOC-{tag}0001",
                    doc_sha256=sha,
                    run_no=1,
                    account_holder_key="APPLICANT",
                    account_no_hash="c" * 64,
                    holder_role="APPLICANT",
                    account_type="CURRENT",
                ),
            )
            assert converted.statement is not None
            _case(connection, f"CASE-{tag}", sha=sha, statement=converted.statement)
        assert [x.how for x in reuse_view(connection, "CASE-B", _VISIBLE)] == ["SAVED_AGAIN"]
    finally:
        connection.close()
