"""kernel.recon.one_account: payments that may belong together when only one account is in the case (decision 97).

Owner: Sathwik
Allowed imports: contracts, the standard library and ``kernel.finance.*``.

A circle through other companies can't be proven from one bank statement. This names what a person would notice: money
went to a party that is not a usual partner, and soon after nearly the same amount came from another party that is not a
usual partner either. It is a question ("ask for their statements"), never a verdict.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Final

from saakshya.contracts.transactions import Transaction
from saakshya.kernel.finance.numeric import BPS_PER_UNIT
from saakshya.kernel.finance.rows import canonical_order, is_credit

DAYS: Final = 30
KEPT_BP: Final = 2000
"""The money that comes back may be up to 20 % less than what went out."""
MORE_BP: Final = 300
USUAL: Final = 3
"""A party paid, or paying, on more than this many occasions is a usual partner."""
PIECES: Final = 8
PIECE_DAYS: Final = 10
MAX_PAIRS: Final = 3


@dataclass(frozen=True, slots=True)
class Pair:
    """``out`` left to one party and ``back`` (one payment, or its pieces) came from another."""

    out: Transaction
    back: tuple[Transaction, ...]

    @property
    def back_paise(self) -> int:
        return sum(t.amount_paise for t in self.back)

    @property
    def ev_ids(self) -> tuple[str, ...]:
        return (self.out.ev_id, *(t.ev_id for t in self.back))


def _occasions(rows: list[Transaction]) -> list[tuple[Transaction, ...]]:
    """One party's payments; those within ``PIECE_DAYS`` of the first are one occasion."""
    out: list[list[Transaction]] = []
    for row in rows:
        if (
            out
            and (row.txn_date - out[-1][0].txn_date).days <= PIECE_DAYS
            and len(out[-1]) < PIECES
        ):
            out[-1].append(row)
        else:
            out.append([row])
    return [tuple(group) for group in out]


def find_pairs(txns: Iterable[Transaction], own_keys: frozenset[str]) -> tuple[Pair, ...]:
    """At most ``MAX_PAIRS``, the largest amounts first. Each row is used once.

    Only amounts as large as the top quarter of the credits count: small sums match by chance."""
    rows = canonical_order(txns)
    credits = sorted(t.amount_paise for t in rows if is_credit(t))
    if not credits:
        return ()
    floor = credits[len(credits) * 3 // 4]
    paid: dict[str, list[Transaction]] = {}
    received: dict[str, list[Transaction]] = {}
    for row in rows:
        if row.party_key is not None and row.party_key not in own_keys:
            (received if is_credit(row) else paid).setdefault(row.party_key, []).append(row)
    outs = [
        t
        for party, sent in paid.items()
        if party not in received and len(sent) <= USUAL
        for t in sent
        if t.amount_paise >= floor
    ]
    backs = [
        group
        for party, got in received.items()
        if party not in paid and len(_occasions(got)) <= USUAL
        for group in _occasions(got)
    ]
    found: list[Pair] = []
    used: set[str] = set()
    for out in sorted(outs, key=lambda t: (-t.amount_paise, t.txn_date, t.ev_id)):
        fitting = [
            Pair(out, back)
            for back in backs
            if 0 <= (back[0].txn_date - out.txn_date).days <= DAYS
            and used.isdisjoint(t.ev_id for t in back)
            and (BPS_PER_UNIT - KEPT_BP) * out.amount_paise
            <= sum(t.amount_paise for t in back) * BPS_PER_UNIT
            <= (BPS_PER_UNIT + MORE_BP) * out.amount_paise
        ]
        if fitting:
            best = min(
                fitting, key=lambda p: (abs(p.back_paise - out.amount_paise), p.back[0].ev_id)
            )
            found.append(best)
            used.update(best.ev_ids)
    return tuple(found[:MAX_PAIRS])
