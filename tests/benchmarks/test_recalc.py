"""T-RCL-01..08: independent recalculation of TOTAL_INFLOW, TOTAL_OUTFLOW, MONTHS_COVERED and ABB.

The expected numbers are the worked examples of finance_design.md (2.8, 2.12, 2.13), worked by hand.
"""

from __future__ import annotations

import ast
from datetime import date
from pathlib import Path

import pytest
from benchmarks.accuracy import recalc
from benchmarks.accuracy.recalc import Recalc, recalculate
from synthetic.scenarios import build_scenario_a

from saakshya.contracts.parsed import BankStatement
from saakshya.contracts.transactions import Transaction

pytestmark = pytest.mark.unit

HASH = "a" * 64


def _txn(seq: int, day: date, direction: str, amount: int, balance: int | None) -> Transaction:
    return Transaction(
        ev_id=f"ev:AB12CD:T:p001:r{seq + 1:03d}",
        statement_id="STMT-1",
        account_holder_key="party-applicant",
        account_no_hash=HASH,
        seq=seq,
        txn_date=day,
        direction=direction,  # type: ignore[arg-type]
        amount_paise=amount,
        balance_after_paise=balance,
        narration="SYNTHETIC",
    )


def _statement(
    txns: list[Transaction],
    start: date,
    end: date,
    *,
    opening: int | None,
    role: str = "APPLICANT",
    statement_id: str = "STMT-1",
) -> BankStatement:
    base = build_scenario_a(1)[0].bank_statements[0]
    return base.model_copy(
        update={
            "statement_id": statement_id,
            "holder_role": role,
            "period_start": start,
            "period_end": end,
            "opening_balance_paise": opening,
            "transactions": txns,
        }
    )


def _value(results: tuple[Recalc, ...], code: str) -> Recalc:
    (found,) = [r for r in results if r.code == code]
    return found


JUNE = [
    _txn(0, date(2026, 6, 2), "CR", 500_000, 1_500_000),
    _txn(1, date(2026, 6, 2), "DR", 200_000, 1_300_000),
    _txn(2, date(2026, 6, 4), "DR", 800_000, 500_000),
]


def test_t_rcl_01_abb_worked_example_t_abb_01() -> None:
    # 1-5 Jun, opening Rs 10,000: closings 10,000; 13,000; 13,000; 5,000; 5,000 -> Rs 9,200.
    stmt = _statement(JUNE, date(2026, 6, 1), date(2026, 6, 5), opening=1_000_000)
    assert _value(recalculate([stmt]), "ABB") == Recalc("ABB", 920_000)


def test_t_rcl_02_abb_without_opening_derives_it_from_the_first_row() -> None:
    # first balance 15,000 after a credit of 5,000 -> opening 10,000, the same answer
    stmt = _statement(JUNE, date(2026, 6, 1), date(2026, 6, 5), opening=None)
    assert _value(recalculate([stmt]), "ABB").value == 920_000


def test_t_rcl_03_abb_rounds_half_up_t_abb_03() -> None:
    rows = [_txn(0, date(2026, 6, 1), "CR", 1, 1), _txn(1, date(2026, 6, 2), "CR", 1, 2)]
    stmt = _statement(rows, date(2026, 6, 1), date(2026, 6, 2), opening=0)
    assert _value(recalculate([stmt]), "ABB").value == 2  # 1.5 -> 2
    rows = [_txn(0, date(2026, 6, 1), "CR", 2, 2), _txn(1, date(2026, 6, 2), "CR", 1, 3)]
    stmt = _statement(rows, date(2026, 6, 1), date(2026, 6, 2), opening=0)
    assert _value(recalculate([stmt]), "ABB").value == 3  # 2.5 -> 3 (half-even would give 2)


def test_t_rcl_04_abb_is_not_recalculated_without_a_balance_or_with_two_accounts() -> None:
    no_balance = [_txn(0, date(2026, 6, 2), "CR", 500_000, None)]
    stmt = _statement(no_balance, date(2026, 6, 1), date(2026, 6, 5), opening=0)
    assert _value(recalculate([stmt]), "ABB") == Recalc(
        "ABB", None, "a transaction has no stated balance"
    )
    one = _statement(JUNE, date(2026, 6, 1), date(2026, 6, 5), opening=0)
    two = _statement(JUNE, date(2026, 6, 1), date(2026, 6, 5), opening=0, statement_id="STMT-2")
    assert _value(recalculate([one, two]), "ABB").reason == "more than one applicant account"


def test_t_rcl_05_totals_are_every_credit_and_every_debit_t_flow_01() -> None:
    stmt = _statement(JUNE, date(2026, 6, 1), date(2026, 6, 5), opening=1_000_000)
    results = recalculate([stmt])
    assert _value(results, "TOTAL_INFLOW").value == 500_000
    assert _value(results, "TOTAL_OUTFLOW").value == 1_000_000


def test_t_rcl_06_months_covered_counts_whole_months_only_t_mc_01() -> None:
    # 15 Jun to 30 Nov 2026: Jul, Aug, Sep, Oct, Nov = 5 (June is partial)
    stmt = _statement(JUNE, date(2026, 6, 15), date(2026, 11, 30), opening=0)
    assert _value(recalculate([stmt]), "MONTHS_COVERED").value == 5


def test_t_rcl_07_only_applicant_statements_count() -> None:
    other = _statement(JUNE, date(2026, 6, 1), date(2026, 6, 5), opening=0, role="RELATED_ENTITY")
    results = recalculate([other])
    assert all(r.value is None and r.reason == "no applicant statement" for r in results)


def test_t_rcl_08_recalc_never_imports_the_kernel() -> None:
    # Independence: a shared mistake must not make both sides agree.
    tree = ast.parse(Path(recalc.__file__).read_text(encoding="utf-8"))
    imported = {
        node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
    } | {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    assert not any(name.startswith("saakshya.kernel") for name in imported)
    assert not any(name.startswith("saakshya.agents") for name in imported)
