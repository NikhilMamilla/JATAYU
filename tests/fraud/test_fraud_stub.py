"""Tests for the Fraud agent stub (T-FRA-01..05)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any, cast

import pytest

from saakshya.agents.fraud import agent
from saakshya.contracts.agent_io import AgentContext, AgentInput, AgentOutput, Budget
from saakshya.contracts.enums import AgentName, AgentStatus, ChannelKind
from saakshya.contracts.parsed import BankStatement, GstReturn
from saakshya.contracts.ports import AgentFn
from saakshya.contracts.transactions import Transaction

pytestmark = pytest.mark.unit

CASE = "CASE-A001"
RUN = "RUN-0001"
DOC = "DOC-BANK-001"
SECRET_NARRATION = "SALARY FROM SECRET EMPLOYER"


@dataclass
class FakeCase:
    statements: tuple[BankStatement, ...] = ()
    gst: tuple[GstReturn, ...] = ()

    def bank_statements(self) -> tuple[BankStatement, ...]:
        return self.statements

    def gst_returns(self) -> tuple[GstReturn, ...]:
        return self.gst


@dataclass
class StepClock:
    """Advances 7 ms per call, so duration_ms is checked without a real clock."""

    t: datetime = field(default_factory=lambda: datetime(2026, 12, 6, tzinfo=UTC))

    def now(self) -> datetime:
        self.t += timedelta(milliseconds=7)
        return self.t


def ctx(case: FakeCase) -> AgentContext:
    unused = cast(Any, object())
    return AgentContext(
        case=cast(Any, case),
        out=unused,
        clock=StepClock(),
        budget=Budget(max_tokens=0, max_llm_calls=0, max_wall_s=60),
        llm=None,
        resolver=unused,
        formulas=unused,
        policy=unused,
    )


def agent_input() -> AgentInput:
    return AgentInput(
        case_id=CASE,
        run_id=RUN,
        run_no=1,
        agent=AgentName.FRAUD,
        correlation_id="corr-1",
        policy_hash="a" * 64,
        budget=Budget(max_tokens=0, max_llm_calls=0, max_wall_s=60),
        attempt=1,
    )


def statement(txn_doc_id: str = DOC) -> BankStatement:
    row = Transaction(
        txn_id="TXN-001",
        ev_id="ev:ABC123:T:p001:r001",
        case_id=CASE,
        doc_id=txn_doc_id,
        date=date(2026, 4, 2),
        narration=SECRET_NARRATION,
        debit_paise=0,
        credit_paise=123_457,
        balance_paise=223_457,
        party_key="SECRET EMPLOYER",
        channel=ChannelKind.NEFT,
    )
    return BankStatement(
        case_id=CASE,
        doc_id=DOC,
        account_identifier="1234567890",
        period_start=date(2026, 4, 1),
        period_end=date(2026, 4, 30),
        opening_balance_paise=100_000,
        closing_balance_paise=223_457,
        transactions=(row,),
        balance_check_ok=True,
    )


def _assert_writes_nothing(out: AgentOutput) -> None:
    assert out.metrics == () and out.findings == () and out.objections == ()
    assert out.messages == () and out.llm_calls == ()


def test_t_fra_01_stub_output_is_contract_valid_and_honest() -> None:
    fn: AgentFn = agent.run
    out = fn(ctx(FakeCase((statement(),))), agent_input())
    assert agent.IS_STUB is True
    assert AgentOutput.model_validate_json(out.model_dump_json()) == out
    assert (out.case_id, out.run_id, out.agent) == (CASE, RUN, AgentName.FRAUD)
    assert out.status is AgentStatus.INCONCLUSIVE
    assert out.missing == ("GST_RETURN", "AGENT_STUB")
    assert out.errors == ()
    assert out.duration_ms == 7
    _assert_writes_nothing(out)


def test_t_fra_02_input_violation_fails_closed_without_raising() -> None:
    out = agent.run(ctx(FakeCase((statement(txn_doc_id="DOC-OTHER"),))), agent_input())
    assert out.status is AgentStatus.FAILED
    assert [(e.code, e.retryable) for e in out.errors] == [("FINANCE_INPUT", False)]
    _assert_writes_nothing(out)


def test_t_fra_03_no_statement_is_inconclusive_and_missing() -> None:
    out = agent.run(ctx(FakeCase()), agent_input())
    assert out.status is AgentStatus.INCONCLUSIVE
    assert out.missing == ("BANK_STATEMENT", "GST_RETURN", "AGENT_STUB")
    _assert_writes_nothing(out)


def test_t_fra_04_output_carries_no_narration_or_amount() -> None:
    for case in (FakeCase((statement(),)), FakeCase((statement(txn_doc_id="DOC-OTHER"),))):
        dumped = agent.run(ctx(case), agent_input()).model_dump_json()
        assert "SECRET" not in dumped
        assert "123457" not in dumped and "1234567890" not in dumped


def gst_return() -> GstReturn:
    return GstReturn(
        case_id=CASE,
        doc_id="DOC-GST-001",
        return_type="GSTR3B",
        period_start=date(2026, 4, 1),
        period_end=date(2026, 4, 30),
        taxable_value_paise=1_000_000,
        tax_paise=180_000,
        gstin="27ABCDE1234F1Z5",
    )


def test_t_fra_05_gst_present_is_not_missing() -> None:
    out = agent.run(ctx(FakeCase((statement(),), (gst_return(),))), agent_input())
    assert out.status is AgentStatus.INCONCLUSIVE
    assert out.missing == ("AGENT_STUB",)
    _assert_writes_nothing(out)
