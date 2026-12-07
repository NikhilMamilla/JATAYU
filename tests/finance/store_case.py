"""Test support (not a test module): a real in-memory store case for the Cash-Flow and Fraud
stub tests, built the way docs/architecture/agent_harness.md shows (StoreAgentWriter,
StoreCaseReader, StoreEvidenceResolver), until orchestrator/harness.py (W1-09) exists.

Owner: Sathwik. All data is synthetic.
"""

from __future__ import annotations

import sqlite3
from datetime import date
from typing import Any, cast

from tests.store.conftest import FakeClock

from saakshya.contracts.agent_io import AgentContext, AgentInput, AgentOutput, Budget
from saakshya.contracts.documents import Document
from saakshya.contracts.enums import AgentName, DocType, ExtractionSource
from saakshya.contracts.evidence import Evidence, EvidenceKind
from saakshya.contracts.ids import make_ev_id
from saakshya.contracts.parsed import BankStatement, GstReturn
from saakshya.contracts.period import Period
from saakshya.contracts.transactions import Transaction
from saakshya.kernel.finance.registry import KernelFormulaPort
from saakshya.store import db
from saakshya.store.agent_writer import StoreAgentWriter
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.repos import bank_statements, cases, documents, evidence, messages, parsed_docs
from saakshya.store.repos.evidence import StoreEvidenceResolver

CASE_ID = "CASE-STUB01"
RUN_ID = "RUN-STUB01"
RUN_NO = 1
DOC_SHA = "e" * 64
ACCOUNT_HASH = "f" * 64
HOLDER = "holder-applicant"
SECRET_NARRATION = "SALARY FROM SECRET EMPLOYER"
SECRET_AMOUNT = 123_457


class ExplodingLLM:
    """``ctx.llm`` double: any use fails the test (the stubs must never call an LLM)."""

    def __getattr__(self, name: str) -> Any:
        raise AssertionError(f"the stub used ctx.llm.{name}")


_STMT_ID = "STMT-AAAAAA-01"


def statement(*, row_statement_id: str = _STMT_ID) -> BankStatement:
    """One applicant statement with one credit; ``row_statement_id`` != `_STMT_ID` makes the row
    point at another statement. Built via `model_construct` when mismatched, since contracts
    0.2.3 (N4) now rejects that shape at construction — the kernel's own defensive check
    (`contract_adapter.case_rows`) stays as a second layer per the same decision, so this helper
    bypasses contract validation to keep exercising it, exactly as before 0.2.3."""
    row = Transaction(
        ev_id=make_ev_id(DOC_SHA, "T", 1, 1),
        statement_id=row_statement_id,
        account_holder_key=HOLDER,
        account_no_hash=ACCOUNT_HASH,
        seq=1,
        txn_date=date(2026, 4, 2),
        direction="CR",
        amount_paise=SECRET_AMOUNT,
        balance_after_paise=223_457,
        narration=SECRET_NARRATION,
    )
    fields: dict[str, Any] = {
        "statement_id": _STMT_ID,
        "doc_ev_id": make_ev_id(DOC_SHA, "P", 1, 0),
        "account_holder_key": HOLDER,
        "account_no_hash": ACCOUNT_HASH,
        "holder_role": "APPLICANT",
        "account_type": "CURRENT",
        "period_start": date(2026, 4, 1),
        "period_end": date(2026, 4, 30),
        "opening_balance_paise": 100_000,
        "closing_balance_paise": None,
        "account_no_masked": None,
        "bank_name": None,
        "layout_profile_id": None,
        "field_ev_ids": {},
        "schema_version": "0.1.0",
        "transactions": (row,),
    }
    if row_statement_id == _STMT_ID:
        return BankStatement(**fields)
    return BankStatement.model_construct(**fields)


def same_rows_other_statement() -> BankStatement:
    """`statement()`'s rows under a second, contract-valid statement: same row ev ids in two
    statements of one case. The contract and the store accept it (each statement is valid on its
    own); only the kernel's case-level check (`contract_adapter.case_rows`, duplicate ev id)
    rejects it, so it still reaches FINANCE_INPUT after contracts 0.2.3 (N4)."""
    fields = statement().model_dump()
    other = "STMT-BBBBBB-01"
    fields["statement_id"] = other
    fields["doc_ev_id"] = make_ev_id("b" * 64, "P", 1, 0)
    fields["transactions"] = [t | {"statement_id": other} for t in fields["transactions"]]
    return BankStatement.model_validate(fields)


def gst_return() -> GstReturn:
    return GstReturn(
        form="GSTR3B",
        gstin_hash="a" * 64,
        period=Period(kind="MONTH", start=date(2026, 4, 1), end=date(2026, 4, 30), label="2026-04"),
        filing_frequency="MONTHLY",
        filing_status="FILED",
        taxable_outward_paise=1_000_000,
    )


def seed(
    conn: sqlite3.Connection,
    clock: FakeClock,
    *,
    statements: tuple[BankStatement, ...] = (),
    gst: tuple[GstReturn, ...] = (),
    statement_evidence: bool = False,
) -> None:
    """``statement_evidence``: also register `statement()`'s document and its two evidence ids
    (statement P row and transaction T row), so an agent may cite them in a metric."""
    with db.transaction(conn):
        cases.insert_case(
            conn,
            case_id=CASE_ID,
            applicant_name="Stub Test Traders",
            created_by="user-1",
            synthetic=True,
            at=clock.now(),
        )
        for stmt in statements:
            bank_statements.insert_bank_statement(conn, CASE_ID, RUN_NO, stmt, at=clock.now())
        for doc in gst:
            parsed_docs.insert_gst_return(conn, CASE_ID, RUN_NO, doc, at=clock.now())
        if statement_evidence:
            _register_statement_evidence(conn, clock)


def _register_statement_evidence(conn: sqlite3.Connection, clock: FakeClock) -> None:
    documents.insert_document(
        conn,
        Document(
            doc_id="DOC-STUB01",
            case_id=CASE_ID,
            sha256=DOC_SHA,
            doc_type=DocType.BANK_STATEMENT,
            page_count=1,
            size_bytes=1,
        ),
        at=clock.now(),
    )
    rows: tuple[tuple[EvidenceKind, int], ...] = (("P", 0), ("T", 1))
    for kind, row in rows:
        evidence.insert_evidence(
            conn,
            Evidence(
                ev_id=make_ev_id(DOC_SHA, kind, 1, row),
                case_id=CASE_ID,
                doc_id="DOC-STUB01",
                page=1,
                row=row,
                kind=kind,
                extraction_source=ExtractionSource.PDF_TEXT,
                text_excerpt="row",
                created_run_no=RUN_NO,
            ),
        )


def context(conn: sqlite3.Connection, clock: FakeClock, agent: AgentName) -> AgentContext:
    resolver = StoreEvidenceResolver(conn)
    return AgentContext(
        case=StoreCaseReader(conn, case_id=CASE_ID, run_no=RUN_NO),
        out=StoreAgentWriter(conn, clock, resolver, case_id=CASE_ID, run_no=RUN_NO, agent=agent),
        clock=clock,
        budget=Budget(max_tokens=0, max_llm_calls=0, max_wall_s=60),
        llm=cast(Any, ExplodingLLM()),
        resolver=resolver,
        formulas=KernelFormulaPort(),
        policy=cast(Any, object()),
    )


def agent_input(agent: AgentName) -> AgentInput:
    return AgentInput(
        case_id=CASE_ID,
        run_id=RUN_ID,
        run_no=RUN_NO,
        agent=agent,
        correlation_id="corr-stub-1",
        policy_hash="a" * 64,
        budget=Budget(max_tokens=0, max_llm_calls=0, max_wall_s=60),
        attempt=1,
    )


def assert_nothing_written(conn: sqlite3.Connection, out: AgentOutput) -> None:
    """Nothing in the output and nothing in the store: no metric, finding, objection, message."""
    assert out.metrics == () and out.findings == () and out.objections == ()
    assert out.messages == () and out.llm_calls == () and out.risk_assessment is None
    reader = StoreCaseReader(conn, case_id=CASE_ID, run_no=RUN_NO)
    assert reader.metrics() == () and reader.findings() == () and reader.objections() == ()
    assert messages.list_messages(conn, CASE_ID, RUN_NO) == ()
