"""T-CTX-01..: the stop-gap `StatementContextProvider` (W3 Row 3e, R-HK-06 a).

The PDF does not say who holds the account; the officer's upload slot will (W3 later). Until then a
table keyed by the account number the statement prints (always masked) supplies holder key, role and
account type, built from contract `BankStatement`s. It fails closed: unknown, missing or ambiguous gives
`None`, and the service then fails that document with `E-ING-010`. STUB: a table, not a source of truth."""

from __future__ import annotations

import hashlib
import logging
from datetime import date

import pytest
from synthetic.renderers.bank_statement import masked_account, render_bank_statement
from synthetic.scenarios import build_scenario_a, build_scenario_b
from tests.ingestion.fakes import (
    FakeOriginals,
    FakeReader,
    FakeStore,
    FakeWriter,
    in_process_runner,
)

from saakshya.contracts.documents import Document
from saakshya.contracts.enums import DocType
from saakshya.contracts.parsed import BankStatement
from saakshya.ingestion.service import IngestionService, StatementContext
from saakshya.ingestion.statement_context import StatementContextTable

pytestmark = pytest.mark.unit

A = build_scenario_a(1)[0].bank_statements[0]
B = build_scenario_b(1)[0].bank_statements
CASE = "SYN-CASE-CTX-0001"


def document(sha: str = "a" * 64) -> Document:
    return Document(
        doc_id="DOC-CTX-001",
        case_id=CASE,
        sha256=sha,
        doc_type=DocType.BANK_STATEMENT,
        page_count=1,
        size_bytes=10,
    )


def context_of(statement: BankStatement) -> StatementContext:
    return StatementContext(
        account_holder_key=statement.account_holder_key,
        account_no_hash=statement.account_no_hash,
        holder_role=statement.holder_role,
        account_type=statement.account_type,
    )


def table_of(*statements: BankStatement) -> StatementContextTable:
    return StatementContextTable.from_statements(statements, masked_of=masked_account)


def test_ctx_01_a_printed_account_finds_its_holder_role_and_type() -> None:
    table = table_of(A)
    assert table.context_for(document(), masked_account(A)) == context_of(A)


def test_ctx_02_each_statement_of_scenario_b_finds_its_own_context() -> None:
    table = table_of(*B)
    found = {s.statement_id: table.context_for(document(), masked_account(s)) for s in B}
    assert found == {s.statement_id: context_of(s) for s in B}
    assert {c.holder_role for c in found.values() if c} == {"APPLICANT", "RELATED_ENTITY"}


@pytest.mark.parametrize("printed", [None, "", "XXXXXXXX0000", "not an account"])
def test_ctx_03_an_unknown_or_missing_account_is_none_never_a_guess(printed: str | None) -> None:
    assert table_of(A).context_for(document(), printed) is None


def test_ctx_04_two_different_holders_for_one_printed_account_is_none() -> None:
    other = A.model_copy(
        update={"account_holder_key": "SYN-PARTY-OTHER", "holder_role": "GUARANTOR"}
    )
    table = StatementContextTable.from_statements([A, other], masked_of=lambda _s: "XXXXXXXX1234")
    assert table.context_for(document(), "XXXXXXXX1234") is None  # ambiguous: fail closed


def test_ctx_05_the_same_account_twice_with_the_same_context_is_fine() -> None:
    table = StatementContextTable.from_statements([A, A], masked_of=lambda _s: "XXXXXXXX1234")
    assert table.context_for(document(), "XXXXXXXX1234") == context_of(A)


def test_ctx_06_the_account_hash_is_passed_through_not_computed() -> None:
    context = table_of(A).context_for(document(), masked_account(A))
    assert context is not None and context.account_no_hash == A.account_no_hash


def test_ctx_07_an_empty_table_answers_none_for_everything() -> None:
    assert (
        StatementContextTable.from_statements([], masked_of=masked_account).context_for(
            document(), masked_account(A)
        )
        is None
    )


def test_ctx_08_nothing_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    table = table_of(A)
    with caplog.at_level(logging.DEBUG):
        table.context_for(document(), masked_account(A))
        table.context_for(document(), "XXXXXXXX0000")
    assert caplog.records == []


def run_service(statement: BankStatement, table: StatementContextTable, store: FakeStore):  # type: ignore[no-untyped-def]
    pdf = render_bank_statement(statement).pdf
    doc = Document(
        doc_id="DOC-CTX-" + statement.statement_id,
        case_id=CASE,
        sha256=hashlib.sha256(pdf).hexdigest(),
        doc_type=DocType.BANK_STATEMENT,
        page_count=1,
        size_bytes=len(pdf),
    )
    service = IngestionService(
        readers=lambda _case: FakeReader([doc]),  # type: ignore[arg-type,return-value]
        originals=FakeOriginals({doc.sha256: pdf}),
        writers=lambda case, run: FakeWriter(store, case, run),
        contexts=table,
        runner=in_process_runner,
    )
    return service.ingest_case(CASE, 1)


def test_ctx_09_the_service_uses_the_printed_account_to_set_holder_and_role() -> None:
    table = table_of(*B)
    for statement in B:
        store = FakeStore()
        report = run_service(statement, table, store)
        (profile,) = report.documents
        assert profile.parse_status in ("PARSED", "PARTIAL"), profile
        (written,) = store.statements.values()
        assert (written.account_holder_key, written.holder_role, written.account_type) == (
            statement.account_holder_key,
            statement.holder_role,
            statement.account_type,
        )
        assert written.account_no_hash == statement.account_no_hash


def test_ctx_10_a_statement_whose_account_is_not_in_the_table_fails_that_document_closed() -> None:
    store = FakeStore()
    report = run_service(A, table_of(*B), store)  # the table knows B's accounts, not A's
    (profile,) = report.documents
    assert (profile.parse_status, profile.error_code) == ("FAILED", "E-ING-010")
    assert store.statements == {} and store.evidence == {}  # nothing written for it
    assert store.done  # but it is checkpointed with its status, as every failure is


def test_ctx_11_the_period_of_a_statement_is_not_used_to_pick_a_context() -> None:
    later = A.model_copy(update={"period_start": date(2030, 1, 1), "period_end": date(2030, 2, 1)})
    table = table_of(A)
    assert table.context_for(document(), masked_account(later)) == context_of(A)


def test_ctx_12_the_table_says_it_is_a_stub() -> None:
    """It matches on an account read from the uploaded document, so it is never a live source of truth."""
    from saakshya.ingestion import statement_context

    assert statement_context.IS_STUB is True
    doc = statement_context.__doc__ or ""
    assert "NEVER wire this table into a live upload path" in doc
