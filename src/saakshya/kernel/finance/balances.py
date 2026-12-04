"""kernel.finance.balances: ABB, the average of daily closing balances (finance_design.md 2.13).

Owner: Sathwik
Allowed imports: contracts, the standard library and ``kernel.finance.*``.
Status: IMPLEMENTED (1 Dec 2026), formula ABB v1.

Definition
- Daily closing balance = balance after the day's last transaction (highest seq); a day without
  transactions carries the previous closing balance; days before the first transaction use the
  statement's opening balance, or, if that is missing, the first transaction's stated balance
  minus its signed amount.
- A row without a printed balance gets ``previous + signed amount`` (``balance_source=DERIVED``);
  stated balances are used as printed even if they are inconsistent (Intake reports that as
  BALANCE_BREAK; the agent links the finding to the metric).
- ABB = sum of daily closing balances / number of covered days, rounded half-up (ties away from
  zero, so -2.5 paise -> -3). Overdraft balances are negative and included as they are.
- Only APPLICANT statements count. Days covered by two statements of one account take the
  balance from the statement whose (doc_ev_id, statement_id) sorts first. Days in a gap between
  statements are never filled in: they are excluded and the status is PARTIAL.
- Several applicant accounts: per day, the sum of the accounts' closing balances, over the days
  covered by EVERY account; days covered by only some accounts are excluded and the status is
  PARTIAL. (Whether the covered months meet ``required_months`` is decided by the agent with
  MONTHS_COVERED, not here.)
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Final, Literal

from saakshya.kernel.finance.dedupe import index_statements
from saakshya.kernel.finance.numeric import (
    MAX_PAISE,
    FinanceInputError,
    Inconclusive,
    InconclusiveReason,
    div_round_half_up,
)
from saakshya.kernel.finance.rows import (
    BankStatement,
    Transaction,
    canonical_order,
    signed_paise,
    statement_bounds,
)

ABB_VERSION: Final = 1
BalanceSource = Literal["STATED", "DERIVED"]
Status = Literal["OK", "PARTIAL", "INCONCLUSIVE"]
_ONE_DAY: Final = timedelta(days=1)


@dataclass(frozen=True, slots=True)
class DailySeries:
    days: tuple[tuple[date, int], ...]
    source: BalanceSource


def statement_daily_balances(
    meta: BankStatement, txns: Iterable[Transaction]
) -> DailySeries | Inconclusive:
    """Closing balance for every day of one statement's stated period."""
    own = [
        t
        for t in canonical_order(txns)
        if t.statement_id == meta.statement_id
        and meta.period_start <= t.txn_date <= meta.period_end
    ]
    running = meta.opening_balance_paise
    if running is None:
        first = own[0] if own else None
        if first is None or first.balance_after_paise is None:
            return Inconclusive(InconclusiveReason.MISSING_INPUT, "opening_balance_paise")
        running = first.balance_after_paise - signed_paise(first)
    source: BalanceSource = "STATED"
    days: list[tuple[date, int]] = []
    index = 0
    day = meta.period_start
    while day <= meta.period_end:
        while index < len(own) and own[index].txn_date == day:
            txn = own[index]
            if txn.balance_after_paise is None:
                running += signed_paise(txn)
                source = "DERIVED"
            else:
                running = txn.balance_after_paise
            if abs(running) > MAX_PAISE:
                return Inconclusive(InconclusiveReason.OVERFLOW, "balance")
            index += 1
        days.append((day, running))
        day += _ONE_DAY
    return DailySeries(tuple(days), source)


@dataclass(frozen=True, slots=True)
class AbbResult:
    value: int | Inconclusive
    covered_days: int
    excluded_days: int
    source: BalanceSource | None
    status: Status
    statement_ids: tuple[str, ...]


def _inconclusive(reason: Inconclusive, statement_ids: tuple[str, ...]) -> AbbResult:
    return AbbResult(reason, 0, 0, None, "INCONCLUSIVE", statement_ids)


def average_daily_balance(
    statements: Iterable[BankStatement],
    txns: Iterable[Transaction],
    account_no_hash: str | None = None,
) -> AbbResult:
    """ABB for one applicant account (``account_no_hash``) or, if None, all applicant accounts."""
    all_metas = index_statements(statements)
    txn_list = list(txns)
    if any(t.statement_id not in all_metas for t in txn_list):
        raise FinanceInputError("transaction refers to an unknown statement_id")
    metas = [
        m
        for m in all_metas.values()
        if m.holder_role == "APPLICANT"
        and (account_no_hash is None or m.account_no_hash == account_no_hash)
    ]
    metas.sort(key=lambda m: (m.doc_ev_id, m.statement_id))
    ids = tuple(m.statement_id for m in metas)
    if not metas:
        return _inconclusive(Inconclusive(InconclusiveReason.MISSING_INPUT, "statements"), ids)
    known = {m.statement_id for m in metas}
    per_account: dict[str, dict[date, int]] = {}
    sources: set[BalanceSource] = set()
    spans: dict[str, tuple[date, date]] = {}
    for meta in metas:
        series = statement_daily_balances(meta, (t for t in txn_list if t.statement_id in known))
        if isinstance(series, Inconclusive):
            return _inconclusive(series, ids)
        sources.add(series.source)
        account = per_account.setdefault(meta.account_no_hash, {})
        for day, balance in series.days:
            account.setdefault(day, balance)
        start, end = spans.get(meta.account_no_hash, statement_bounds(meta))
        spans[meta.account_no_hash] = (min(start, meta.period_start), max(end, meta.period_end))
    common = set.intersection(*(set(days) for days in per_account.values()))
    if not common:
        return _inconclusive(Inconclusive(InconclusiveReason.MISSING_INPUT, "common_days"), ids)
    span_start = min(s for s, _ in spans.values())
    span_end = max(e for _, e in spans.values())
    span_days = (span_end - span_start).days + 1
    total = sum(sum(days[day] for days in per_account.values()) for day in common)
    # Half-up with ties away from zero, in exact integer maths: round |total| / n, keep the sign.
    magnitude = div_round_half_up(abs(total), len(common))
    value = magnitude if total >= 0 else -magnitude
    excluded = span_days - len(common)
    return AbbResult(
        value=value,
        covered_days=len(common),
        excluded_days=excluded,
        source="DERIVED" if "DERIVED" in sources else "STATED",
        status="OK" if excluded == 0 else "PARTIAL",
        statement_ids=ids,
    )
