"""Every generated bank statement's running balance is internally consistent: opening +
credits - debits equals each row's `balance_after_paise` in turn, and the closing balance
(W1-08 acceptance criterion)."""

from __future__ import annotations

from synthetic.generator.bundle import CaseBundle
from synthetic.labels import ScenarioLabel


def test_balances_consistent(built_case: tuple[CaseBundle, ScenarioLabel]) -> None:
    bundle, _ = built_case
    assert bundle.bank_statements, "scenario produced no bank statements"
    for statement in bundle.bank_statements:
        running = statement.opening_balance_paise or 0
        for txn in statement.transactions:
            running += txn.amount_paise if txn.direction == "CR" else -txn.amount_paise
            assert txn.balance_after_paise == running, (
                statement.statement_id,
                txn.ev_id,
                txn.balance_after_paise,
                running,
            )
        assert statement.closing_balance_paise == running


def test_transaction_seq_strictly_increasing(
    built_case: tuple[CaseBundle, ScenarioLabel],
) -> None:
    bundle, _ = built_case
    for statement in bundle.bank_statements:
        seqs = [txn.seq for txn in statement.transactions]
        assert seqs == sorted(seqs)
        assert len(seqs) == len(set(seqs))
