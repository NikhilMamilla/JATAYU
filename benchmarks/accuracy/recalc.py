"""benchmarks.accuracy.recalc: independent recalculation of four bank metrics.

Owner: Sathwik. Design: docs/architecture/benchmarks/benchmark_design.md section 4 and
accuracy_report_design.md section 2, step 3.

Written from the definitions in docs/architecture/finance/finance_design.md, NOT from the kernel:
this module never imports `saakshya.kernel`, so a shared mistake cannot make both agree (a test
checks the import). Values must equal the Cash-Flow agent's RANGE metrics exactly.

- `TOTAL_INFLOW` / `TOTAL_OUTFLOW` (2.8): every credit / debit of the applicant's statements, no
  exclusions.
- `MONTHS_COVERED` (2.12): calendar months lying entirely inside the union of the applicant
  statements' stated periods.
- `ABB` (2.13), one applicant account only: the mean of daily closing balances over the days of the
  stated period. A day's closing balance is the last transaction's (highest `seq`) balance; a day
  without transactions carries the previous one; days before the first transaction use the opening
  balance, else the first balance minus its signed amount. Rounded half-up to the paise.

Not recalculated, and said so in the report: `CASH_DEPOSIT_SHARE` (needs the seven credit
classification rules; an independent copy of them is not built), and `ABB` when there is more than
one applicant account or no balance column.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Final

from saakshya.contracts.parsed import BankStatement
from saakshya.contracts.transactions import Transaction

RECALCULATED: Final = ("ABB", "MONTHS_COVERED", "TOTAL_INFLOW", "TOTAL_OUTFLOW")
NOT_RECALCULATED: Final = {
    "CASH_DEPOSIT_SHARE": "needs the credit classification rules; no independent copy is built",
}


@dataclass(frozen=True, slots=True)
class Recalc:
    """One recalculated value, or the reason it could not be recalculated (value None)."""

    code: str
    value: int | None
    reason: str = ""


def _applicant(statements: Iterable[BankStatement]) -> list[BankStatement]:
    return sorted(
        (s for s in statements if s.holder_role == "APPLICANT"), key=lambda s: s.statement_id
    )


def _days(start: date, end: date) -> list[date]:
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


def _months_covered(statements: Sequence[BankStatement]) -> int:
    covered = {d for s in statements for d in _days(s.period_start, s.period_end)}
    if not covered:
        return 0
    count = 0
    year, month = min(covered).year, min(covered).month
    last = max(covered)
    while (year, month) <= (last.year, last.month):
        first = date(year, month, 1)
        nxt = date(year + (month == 12), month % 12 + 1, 1)
        if all(d in covered for d in _days(first, nxt - timedelta(days=1))):
            count += 1
        year, month = nxt.year, nxt.month
    return count


def _signed(t: Transaction) -> int:
    return t.amount_paise if t.direction == "CR" else -t.amount_paise


def _abb(statement: BankStatement) -> Recalc:
    txns = sorted(statement.transactions, key=lambda t: t.seq)
    if any(t.balance_after_paise is None for t in txns):
        return Recalc("ABB", None, "a transaction has no stated balance")
    if statement.opening_balance_paise is not None:
        opening = statement.opening_balance_paise
    elif txns:
        first_balance = txns[0].balance_after_paise
        assert first_balance is not None
        opening = first_balance - _signed(txns[0])
    else:
        return Recalc("ABB", None, "no transaction and no opening balance")
    closing_on: dict[date, int] = {}
    for t in txns:  # in seq order, so the last one of a day wins
        assert t.balance_after_paise is not None
        closing_on[t.txn_date] = t.balance_after_paise
    days = _days(statement.period_start, statement.period_end)
    balance, total = opening, 0
    for day in days:
        balance = closing_on.get(day, balance)
        total += balance
    mean = (Decimal(total) / Decimal(len(days))).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    return Recalc("ABB", int(mean))


def recalculate(statements: Iterable[BankStatement]) -> tuple[Recalc, ...]:
    """The four values for one case's statements, in `RECALCULATED` order."""
    applicant = _applicant(statements)
    if not applicant:
        return tuple(Recalc(code, None, "no applicant statement") for code in RECALCULATED)
    txns = [t for s in applicant for t in s.transactions]
    if len(applicant) == 1:
        abb = _abb(applicant[0])
    else:
        abb = Recalc("ABB", None, "more than one applicant account")
    return (
        abb,
        Recalc("MONTHS_COVERED", _months_covered(applicant)),
        Recalc("TOTAL_INFLOW", sum(t.amount_paise for t in txns if t.direction == "CR")),
        Recalc("TOTAL_OUTFLOW", sum(t.amount_paise for t in txns if t.direction == "DR")),
    )
