"""kernel.recon.trade_context: what the applicant's own bank rows show about each other party of a money circle.

Owner: Sathwik
Allowed imports: contracts, the standard library, ``kernel.finance.*`` and ``kernel.recon.parties``.
Status: IMPLEMENTED (night build S3, 28 Dec 2026).

Why: honest firms that trade both ways all year can look like a circle (``docs/results/circle_false_alarms.md``).
The rule does not change. This gives the officer the facts about each party instead. It is context only: no agent
reads it, and it changes no finding, objection or grade.

- **Rows:** the applicant's rows from ``applicant.applicant_bank`` (APPLICANT statements only, overlapping statements
  of one account de-duplicated): the rows the Fraud agent reads. Related parties' own statements never count.
- **Parties:** ``parties.resolve_parties``, EXACT nodes only, the matching Fraud's round-trip, window-dressing and
  related-party checks use. A circle names its parties by Intake ``party_key``; the node carrying that key gives the
  party's rows, so a row with the same canonical name and no key counts too. POSSIBLE links are not followed.
- **Figures:** payments out (debits) and in (credits), their totals, first and last date, the calendar months with
  any payment and with payments both ways, and the smallest, middle and largest payment. The middle is the lower
  middle of all the party's payments in amount order (ties by date, then evidence id): always one real payment with
  one evidence id, never an average. Every figure carries the evidence ids of the rows it comes from.
- A party with no row in the applicant's statements gets zero counts, no dates and no amounts. The applicant's own
  account holders are left out. Input order never changes a result. Integers and dates only.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date

from saakshya.contracts.parsed import BankStatement
from saakshya.contracts.transactions import Transaction
from saakshya.kernel.finance.applicant import applicant_bank
from saakshya.kernel.finance.rows import is_credit
from saakshya.kernel.recon.parties import resolve_parties


@dataclass(frozen=True, slots=True)
class Payment:
    """One payment: its amount, its date and its row."""

    amount_paise: int
    txn_date: date
    ev_id: str


@dataclass(frozen=True, slots=True)
class Side:
    """Payments one way: how many, their total, and their rows in date order."""

    count: int
    total_paise: int
    ev_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Months:
    """Calendar months (``YYYY-MM``, in order) and the rows that fall in them, in date order."""

    labels: tuple[str, ...]
    ev_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class PartyTradeContext:
    party_key: str
    paid_out: Side
    paid_in: Side
    first: Payment | None
    last: Payment | None
    months_any: Months
    months_both: Months
    smallest: Payment | None
    middle: Payment | None
    largest: Payment | None


def _month(txn: Transaction) -> str:
    return f"{txn.txn_date:%Y-%m}"


def _payment(txn: Transaction) -> Payment:
    return Payment(txn.amount_paise, txn.txn_date, txn.ev_id)


def _side(rows: Sequence[Transaction]) -> Side:
    return Side(len(rows), sum(t.amount_paise for t in rows), tuple(t.ev_id for t in rows))


def party_context(party_key: str, rows: Iterable[Transaction]) -> PartyTradeContext:
    """The figures for one party from its rows in the applicant's statements (any order)."""
    ordered = sorted(rows, key=lambda t: (t.txn_date, t.statement_id, t.seq, t.ev_id))
    outs = [t for t in ordered if not is_credit(t)]
    ins = [t for t in ordered if is_credit(t)]
    both = {_month(t) for t in outs} & {_month(t) for t in ins}
    by_amount = sorted(ordered, key=lambda t: (t.amount_paise, t.txn_date, t.ev_id))
    return PartyTradeContext(
        party_key=party_key,
        paid_out=_side(outs),
        paid_in=_side(ins),
        first=_payment(ordered[0]) if ordered else None,
        last=_payment(ordered[-1]) if ordered else None,
        months_any=Months(
            tuple(sorted({_month(t) for t in ordered})), tuple(t.ev_id for t in ordered)
        ),
        months_both=Months(
            tuple(sorted(both)), tuple(t.ev_id for t in ordered if _month(t) in both)
        ),
        smallest=_payment(by_amount[0]) if by_amount else None,
        middle=_payment(by_amount[(len(by_amount) - 1) // 2]) if by_amount else None,
        largest=_payment(by_amount[-1]) if by_amount else None,
    )


def _rows_by_party_key(txns: Sequence[Transaction]) -> Mapping[str, tuple[Transaction, ...]]:
    """Intake party key -> every applicant row of the EXACT node that carries it."""
    index = resolve_parties(txns, max_nodes_for_possible=0)
    by_ev = {t.ev_id: t for t in txns}
    out: dict[str, tuple[Transaction, ...]] = {}
    for node in index.nodes:
        rows = tuple(by_ev[e] for e in node.ev_ids)
        for key in node.party_keys:
            out[key] = rows
    return out


def trade_context(
    statements: Iterable[BankStatement], circles: Sequence[Sequence[str]]
) -> tuple[tuple[PartyTradeContext, ...], ...]:
    """One entry per circle, in the order given; each lists the circle's parties other than the applicant's own
    accounts, in circle order, a party named twice once. Raises ``FinanceInputError`` when the statements break a
    case-level rule (the Fraud agent raises on the same case)."""
    if not circles:
        return ()
    bank = applicant_bank(statements, frozenset())
    txns = bank.txns if bank is not None else ()
    own = (
        frozenset(s.account_holder_key for s in bank.statements)
        if bank is not None
        else frozenset()
    )
    rows_of = _rows_by_party_key(txns)
    result: list[tuple[PartyTradeContext, ...]] = []
    for circle in circles:
        keys = [k for k in dict.fromkeys(circle) if k not in own]
        result.append(tuple(party_context(k, rows_of.get(k, ())) for k in keys))
    return tuple(result)
