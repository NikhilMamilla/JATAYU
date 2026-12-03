"""Fraud agent stub through the real store (T-FRA-01..06). In-memory SQLite, StoreCaseReader
and StoreAgentWriter, as in docs/architecture/agent_harness.md, until orchestrator/harness.py
(W1-09) exists. The Fraud stub never raises and never uses ctx.llm."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator

import pytest
from tests.finance import store_case as sc
from tests.store.conftest import FakeClock

from saakshya.agents.fraud import agent
from saakshya.contracts.agent_io import AgentOutput
from saakshya.contracts.enums import AgentName, AgentStatus
from saakshya.contracts.ports import AgentFn
from saakshya.store.db import connect_and_migrate

pytestmark = pytest.mark.unit
ME = AgentName.FRAUD


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


def run(conn: sqlite3.Connection, clock: FakeClock) -> AgentOutput:
    fn: AgentFn = agent.run  # mypy: the stub has the AgentFn shape
    return fn(sc.context(conn, clock, ME), sc.agent_input(ME))


def test_t_fra_01_stub_output_is_contract_valid_and_honest(conn: sqlite3.Connection) -> None:
    clock = FakeClock()
    sc.seed(conn, clock, statements=(sc.statement(),), gst=(sc.gst_return(),))
    out = run(conn, clock)
    assert agent.IS_STUB is True
    assert AgentOutput.model_validate_json(out.model_dump_json()) == out
    assert (out.case_id, out.run_id, out.agent) == (sc.CASE_ID, sc.RUN_ID, ME)
    assert (out.status, out.missing, out.errors) == (AgentStatus.INCONCLUSIVE, ("AGENT_STUB",), ())
    assert out.duration_ms == 1000
    sc.assert_nothing_written(conn, out)


def test_t_fra_02_input_violation_fails_closed_without_raising(conn: sqlite3.Connection) -> None:
    clock = FakeClock()
    sc.seed(conn, clock, statements=(sc.statement(row_statement_id="STMT-OTHER"),))
    out = run(conn, clock)
    assert out.status is AgentStatus.FAILED
    # contracts 0.2.3 (N4): the statement_id/account_holder_key cross-row check now also runs
    # when StoreCaseReader rehydrates the row, so this fails one layer earlier than the kernel
    # adapter's own FinanceInputError — still fail-closed, just a different code (follow-up
    # noted in docs/contracts/decisions/0.2.3-checklist.md).
    assert [(e.code, e.message, e.retryable) for e in out.errors] == [
        ("STUB_INTERNAL", "ValidationError", True)
    ]
    sc.assert_nothing_written(conn, out)


def test_t_fra_02b_case_level_violation_reaches_the_kernel_check(conn: sqlite3.Connection) -> None:
    # Added for contracts 0.2.3: since N4 the mismatched row above fails at the store read, so
    # this case (same row ev ids in two valid statements) keeps the kernel's own fail-closed path
    # (contract_adapter.case_rows -> FinanceInputError -> FINANCE_INPUT, not retryable) tested.
    clock = FakeClock()
    sc.seed(conn, clock, statements=(sc.statement(), sc.same_rows_other_statement()))
    out = run(conn, clock)
    assert out.status is AgentStatus.FAILED
    assert [(e.code, e.message, e.retryable) for e in out.errors] == [
        ("FINANCE_INPUT", "FinanceInputError", False)
    ]
    sc.assert_nothing_written(conn, out)


def test_t_fra_03_nothing_uploaded(conn: sqlite3.Connection) -> None:
    clock = FakeClock()
    sc.seed(conn, clock)
    out = run(conn, clock)
    assert (out.status, out.missing) == (
        AgentStatus.INCONCLUSIVE,
        ("BANK_STATEMENT", "GST_RETURN", "AGENT_STUB"),
    )
    sc.assert_nothing_written(conn, out)


def test_t_fra_04_output_carries_no_narration_or_amount(conn: sqlite3.Connection) -> None:
    clock = FakeClock()
    sc.seed(conn, clock, statements=(sc.statement(row_statement_id="X-1"),))
    dumped = run(conn, clock).model_dump_json()
    assert "SECRET" not in dumped and str(sc.SECRET_AMOUNT) not in dumped


def test_t_fra_05_statement_without_gst(conn: sqlite3.Connection) -> None:
    clock = FakeClock()
    sc.seed(conn, clock, statements=(sc.statement(),))
    out = run(conn, clock)
    assert (out.status, out.missing) == (AgentStatus.INCONCLUSIVE, ("GST_RETURN", "AGENT_STUB"))
    sc.assert_nothing_written(conn, out)


def test_t_fra_06_store_failure_is_reported_not_raised(conn: sqlite3.Connection) -> None:
    clock = FakeClock()
    sc.seed(conn, clock, statements=(sc.statement(),))
    ctx = sc.context(conn, clock, ME)
    conn.close()  # every read now fails inside the store
    out = agent.run(ctx, sc.agent_input(ME))
    assert out.status is AgentStatus.FAILED
    assert [(e.code, e.retryable) for e in out.errors] == [("STUB_INTERNAL", True)]
    assert out.findings == () and out.metrics == ()
