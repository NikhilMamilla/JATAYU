# TEMP: delete when contracts.transaction is used (decision by Nikhil, 1 Dec 2026).
"""kernel.finance._temp_types: the kernel's view of one bank-statement row.

Owner: Sathwik
Allowed imports: the standard library and ``kernel.finance.numeric``.
Status: TEMPORARY (1 Dec 2026). Fields follow CCR-003 item 3.1. When contracts v0.1
defines ``Transaction``, this module is deleted and the calculators use the contract type
(decision by Nikhil, 1 Dec 2026).

Contract-level validation (amount > 0, INR only, known direction) happens upstream in the
contract validators; a violation reaching the kernel is a programmer error (FinanceInputError).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from typing import Literal

from saakshya.kernel.finance.numeric import MAX_PAISE, FinanceInputError

Direction = Literal["CR", "DR"]


@dataclass(frozen=True, slots=True)
class BankTxn:
    """One transaction. ``amount_paise`` is always positive; ``direction`` gives the sign."""

    ev_id: str
    statement_id: str
    seq: int
    txn_date: date
    direction: Direction
    amount_paise: int
    narration_norm: str = ""
    party_key: str | None = None
    channel: str | None = None
    balance_after_paise: int | None = None
    reversal_of: str | None = None
    instrument_ref: str | None = None

    def __post_init__(self) -> None:
        if self.direction not in ("CR", "DR"):
            raise FinanceInputError("direction must be CR or DR")
        amount = self.amount_paise
        if isinstance(amount, bool) or not isinstance(amount, int) or not 0 < amount <= MAX_PAISE:
            raise FinanceInputError("amount_paise must be an int in 1..MAX_PAISE")
        if isinstance(self.seq, bool) or not isinstance(self.seq, int) or self.seq < 0:
            raise FinanceInputError("seq must be an int >= 0")
        if not self.ev_id:
            raise FinanceInputError("ev_id must not be empty")

    @property
    def is_credit(self) -> bool:
        return self.direction == "CR"

    @property
    def signed_paise(self) -> int:
        return self.amount_paise if self.is_credit else -self.amount_paise


HolderRole = Literal["APPLICANT", "PROMOTER", "RELATED_ENTITY", "OTHER"]


@dataclass(frozen=True, slots=True)
class StatementMeta:
    """One bank statement's header (CCR-003 item 3.2): whose account, which stated period."""

    statement_id: str
    account_no_hash: str
    period_start: date
    period_end: date
    doc_ev_id: str
    opening_balance_paise: int | None = None
    holder_role: HolderRole = "APPLICANT"

    def __post_init__(self) -> None:
        if self.period_start > self.period_end:
            raise FinanceInputError("statement period_start is after period_end")
        opening = self.opening_balance_paise
        if opening is not None and (
            isinstance(opening, bool) or not isinstance(opening, int) or abs(opening) > MAX_PAISE
        ):
            raise FinanceInputError("opening_balance_paise must be an int with abs <= MAX_PAISE")
        if not self.statement_id or not self.account_no_hash or not self.doc_ev_id:
            raise FinanceInputError("statement ids must not be empty")

    @property
    def bounds(self) -> tuple[date, date]:
        return self.period_start, self.period_end


def canonical_order(txns: Iterable[BankTxn]) -> tuple[BankTxn, ...]:
    """Sort by (date, statement, seq, ev id) and reject duplicate ev ids.

    Every calculator calls this first, so the order of the input list never changes a result.
    Duplicate ev ids mean the caller passed the same row twice: a programmer error.
    """
    ordered = tuple(sorted(txns, key=lambda t: (t.txn_date, t.statement_id, t.seq, t.ev_id)))
    seen: set[str] = set()
    for txn in ordered:
        if txn.ev_id in seen:
            raise FinanceInputError("duplicate ev_id in transaction input")
        seen.add(txn.ev_id)
    return ordered
