"""Tests for kernel/finance/contract_adapter.py and kernel/finance/rows.py (T-ADP-xx).

Contracts v0.2.3: the calculators take the contract Transaction / BankStatement directly; the
adapter checks what the contract validators do not check across rows and statements.
"""

from __future__ import annotations

from datetime import date
from typing import Any, get_args

import pytest
from pydantic import ValidationError

from saakshya.contracts.enums import AgentName, MetricStatus
from saakshya.contracts.metrics import Metric, MetricInconclusiveReason
from saakshya.contracts.parsed import BankStatement
from saakshya.contracts.transactions import Transaction
from saakshya.kernel.finance import contract_adapter as ca
from saakshya.kernel.finance.balances import average_daily_balance
from saakshya.kernel.finance.cashflow import classify_credits, monthly_flows
from saakshya.kernel.finance.numeric import FinanceInputError, InconclusiveReason
from saakshya.kernel.finance.periods import month_period
from saakshya.kernel.finance.rows import (
    is_credit,
    narration_text,
    signed_paise,
    statement_bounds,
)

pytestmark = pytest.mark.unit

ACCT = "b" * 64
HOLDER = "HOLDER-APPLICANT"


def txn(row: int, **overrides: Any) -> Transaction:
    fields: dict[str, Any] = {
        "ev_id": f"ev:ABC123:T:p001:r{row:03d}",
        "statement_id": "STMT-AAAAAA-01",
        "account_holder_key": HOLDER,
        "account_no_hash": ACCT,
        "seq": row,
        "txn_date": date(2026, 4, 3),
        "direction": "CR",
        "amount_paise": 200_000,
        "balance_after_paise": 300_000,
        "narration": "  neft cr   acme traders ",
    }
    fields.update(overrides)
    return Transaction.model_validate(fields)


def statement(*rows: Transaction, **overrides: Any) -> BankStatement:
    fields: dict[str, Any] = {
        "statement_id": "STMT-AAAAAA-01",
        "doc_ev_id": "ev:ABC123:P:p001:r000",
        "account_holder_key": HOLDER,
        "account_no_hash": ACCT,
        "holder_role": "APPLICANT",
        "account_type": "CURRENT",
        "period_start": date(2026, 4, 1),
        "period_end": date(2026, 4, 4),
        "opening_balance_paise": 100_000,
        "transactions": rows,
    }
    fields.update(overrides)
    mismatched = any(
        row.statement_id != fields["statement_id"]
        or row.account_holder_key != fields["account_holder_key"]
        for row in fields["transactions"]
    )
    if mismatched:
        # contracts 0.2.3 (N4) now rejects a statement_id/account_holder_key mismatch between a
        # statement and its own rows at construction; the kernel's own defensive check
        # (`contract_adapter.case_rows`) stays as a second layer per that decision, so a test
        # exercising it builds the contract-invalid shape via `model_construct` instead.
        return BankStatement.model_construct(**fields)
    return BankStatement.model_validate(fields)


def test_t_adp_01_row_helpers() -> None:
    credit, debit = txn(1), txn(2, direction="DR", amount_paise=50_000)
    assert (is_credit(credit), signed_paise(credit)) == (True, 200_000)
    assert (is_credit(debit), signed_paise(debit)) == (False, -50_000)
    assert narration_text(credit) == "NEFT CR ACME TRADERS"
    assert statement_bounds(statement()) == (date(2026, 4, 1), date(2026, 4, 4))


def test_t_adp_02_kernel_normalises_the_raw_narration_not_narration_norm() -> None:
    # narration_norm defaults to "" and no parser fills it yet: the rules must still see the text.
    assert narration_text(txn(1, narration="cash dep branch 42", narration_norm="")) == (
        "CASH DEP BRANCH 42"
    )
    assert (
        narration_text(txn(1, narration="cash dep", narration_norm="SOMETHING ELSE")) == "CASH DEP"
    )


def test_t_adp_03_case_rows_flattens_in_canonical_order() -> None:
    late = statement(
        txn(5, statement_id="STMT-BBBBBB-01", txn_date=date(2026, 4, 1)),
        statement_id="STMT-BBBBBB-01",
        doc_ev_id="ev:ABC124:P:p001:r000",
    )
    early = statement(txn(1, txn_date=date(2026, 4, 2)), txn(2, txn_date=date(2026, 4, 2)))
    rows = ca.case_rows([late, early])
    assert [s.statement_id for s in rows.statements] == ["STMT-AAAAAA-01", "STMT-BBBBBB-01"]
    assert [(t.statement_id, t.seq) for t in rows.txns] == [
        ("STMT-BBBBBB-01", 5),
        ("STMT-AAAAAA-01", 1),
        ("STMT-AAAAAA-01", 2),
    ]
    assert ca.case_rows([]) == ca.CaseRows((), ())


def test_t_adp_04_statement_id_mismatch_fails_closed() -> None:
    with pytest.raises(FinanceInputError, match="statement_id"):
        ca.case_rows([statement(txn(1, statement_id="STMT-OTHER"))])


def test_t_adp_05_holder_key_mismatch_fails_closed() -> None:
    with pytest.raises(FinanceInputError, match="account_holder_key"):
        ca.case_rows([statement(txn(1, account_holder_key="SOMEONE-ELSE"))])


def test_t_adp_06_non_transaction_evidence_kind_fails_closed() -> None:
    with pytest.raises(FinanceInputError, match="kind T"):
        ca.case_rows([statement(txn(1, ev_id="ev:ABC123:R:p001:r001"))])


def test_t_adp_07_duplicates_across_statements_fail_closed() -> None:
    with pytest.raises(FinanceInputError, match="duplicate bank statement_id"):
        ca.case_rows([statement(), statement()])
    other = statement(
        txn(1, statement_id="STMT-BBBBBB-01"),
        statement_id="STMT-BBBBBB-01",
        doc_ev_id="ev:ABC124:P:p001:r000",
    )
    with pytest.raises(FinanceInputError, match="duplicate ev_id"):
        ca.case_rows([statement(txn(1)), other])  # same ev id in two statements


def test_t_adp_08_contract_checks_inside_one_statement() -> None:
    # Not repeated in the adapter: the contract itself rejects these.
    with pytest.raises(ValidationError, match="seq"):
        statement(txn(2), txn(1))
    with pytest.raises(ValidationError, match="account_no_hash"):
        statement(txn(1, account_no_hash="c" * 64))
    with pytest.raises(ValidationError, match="CC/OD"):
        statement(opening_balance_paise=-1)
    assert statement(account_type="OD", opening_balance_paise=-1).opening_balance_paise == -1


def test_t_adp_09_metric_reason_mapping_is_total_and_never_guesses() -> None:
    # contracts 0.2.3 (N2): every kernel reason has a contract value of the same name, so none
    # is dropped into AgentOutput.missing any more; each one is a valid INCONCLUSIVE Metric.
    assert set(ca.METRIC_REASON) == set(InconclusiveReason)
    assert {k.value: v for k, v in ca.METRIC_REASON.items()} == {
        "MISSING_INPUT": "MISSING_INPUT",
        "ZERO_DENOMINATOR": "ZERO_DENOMINATOR",
        "NEGATIVE_INPUT": "NEGATIVE_INPUT",
        "OVERFLOW": "OVERFLOW",
        "NON_FINITE": "NON_FINITE",
        "OUT_OF_RANGE": "OUT_OF_RANGE",
        "INSUFFICIENT_PERIOD": "INSUFFICIENT_PERIOD",
        "NO_FINANCIALS": "NO_FINANCIALS",
    }
    assert set(ca.METRIC_REASON.values()) <= set(get_args(MetricInconclusiveReason))
    for reason in ca.METRIC_REASON.values():
        metric = Metric(
            metric_id="METRIC-1",
            code="ABB",
            value=None,
            unit="PAISE",
            period=month_period(2026, 4),
            status=MetricStatus.INCONCLUSIVE,
            inconclusive_reason=reason,
            agent=AgentName.CASH_FLOW,
            run_no=1,
        )
        assert metric.inconclusive_reason == reason


def test_t_adp_10_contract_rows_feed_a_calculator() -> None:
    # opening 1,000.00; credit of 2,000.00 on 3 Apr -> closing 1,000 / 1,000 / 3,000 / 3,000
    rows = ca.case_rows([statement(txn(1))])
    result = average_daily_balance(rows.statements, rows.txns)
    assert (result.value, result.covered_days, result.status) == (200_000, 4, "OK")


def test_t_cls_08_related_party_statements_are_not_applicant_rows() -> None:
    # finance_design.md table row 50: a RELATED_ENTITY statement in the case feeds only the Fraud
    # graph. Found by the scenario B dry run (3 Dec 2026): without this filter B's and C's sales
    # were summed into A's turnover. Hand values: applicant credit 2,000.00 (200_000 paise) on
    # 3 Apr; the related entity's 5,000.00 credit and 1,000.00 debit must not count.
    other = {
        "statement_id": "STMT-CCCCCC-01",
        "account_holder_key": "RELATED-B",
        "account_no_hash": "c" * 64,
    }
    related = statement(
        txn(1, ev_id="ev:ABC124:T:p001:r001", amount_paise=500_000, **other),
        txn(2, ev_id="ev:ABC124:T:p001:r002", direction="DR", amount_paise=100_000, **other),
        doc_ev_id="ev:ABC124:P:p001:r000",
        holder_role="RELATED_ENTITY",
        **other,
    )
    applicant = statement(txn(1))
    rows = ca.applicant_rows(ca.case_rows([related, applicant]))
    assert [s.statement_id for s in rows.statements] == ["STMT-AAAAAA-01"]
    assert [t.ev_id for t in rows.txns] == ["ev:ABC123:T:p001:r001"]
    periods = {s.statement_id: (s.period_start, s.period_end) for s in rows.statements}
    classes = classify_credits(rows.txns, periods, frozenset({HOLDER}), frozenset())
    (april,) = monthly_flows(rows.txns, periods, classes)
    assert (april.total_inflow, april.total_outflow, april.turnover) == (200_000, 0, 200_000)
    assert ca.applicant_rows(ca.CaseRows((), ())) == ca.CaseRows((), ())
