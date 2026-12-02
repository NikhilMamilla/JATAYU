"""kernel.finance.rows: helpers over the contract bank-statement types.

Owner: Sathwik
Allowed imports: contracts, the standard library and ``kernel.finance.*``.
Status: DONE (2 Dec 2026). Replaces the temporary ``_temp_types`` module: since contracts v0.2
(decisions A3.1/A3.2) every calculator takes the contract ``Transaction`` and ``BankStatement``
directly. This module only adds what the contract types do not carry themselves:
direction helpers, the kernel's narration text, statement bounds and the canonical order.

Narration: the calculators match their rules against ``narration_text(txn)``, the kernel's own
``normalise_narration`` applied to the raw ``narration``. The contract field ``narration_norm``
defaults to ``""`` and no parser fills it yet, so relying on it would make every narration rule
silently miss; one normaliser for the rules is also what spike F4 measured.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date

from saakshya.contracts.parsed import BankStatement
from saakshya.contracts.transactions import Transaction
from saakshya.kernel.finance import narration
from saakshya.kernel.finance.numeric import FinanceInputError

__all__ = [
    "BankStatement",
    "Transaction",
    "canonical_order",
    "is_credit",
    "narration_text",
    "signed_paise",
    "statement_bounds",
]


def is_credit(txn: Transaction) -> bool:
    return txn.direction == "CR"


def signed_paise(txn: Transaction) -> int:
    """``amount_paise`` with the sign of the direction: credits positive, debits negative."""
    return txn.amount_paise if is_credit(txn) else -txn.amount_paise


def narration_text(txn: Transaction) -> str:
    """The narration as the kernel's rules see it (see module docstring)."""
    return narration.normalise_narration(txn.narration)


def statement_bounds(stmt: BankStatement) -> tuple[date, date]:
    """The statement's stated period, both ends inclusive."""
    return stmt.period_start, stmt.period_end


def canonical_order(txns: Iterable[Transaction]) -> tuple[Transaction, ...]:
    """Sort by (date, statement, seq, ev id) and reject duplicate ev ids.

    Every calculator calls this first, so the order of the input list never changes a result.
    A duplicate ev id means the caller passed the same row twice: a programmer error.
    """
    ordered = tuple(sorted(txns, key=lambda t: (t.txn_date, t.statement_id, t.seq, t.ev_id)))
    seen: set[str] = set()
    for txn in ordered:
        if txn.ev_id in seen:
            raise FinanceInputError("duplicate ev_id in transaction input")
        seen.add(txn.ev_id)
    return ordered
