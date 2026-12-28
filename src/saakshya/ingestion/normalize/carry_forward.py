"""One account's statements must start where the one before ended. It reports; it never corrects or guesses.

The statements of one run are grouped by account (the account hash, never the printed number) and sorted by the day
their period starts, so the order of upload does not matter. Each statement is compared with the one just before it:

- It starts the day after the previous one ended: its opening balance must equal the previous closing balance. If not,
  a `BALANCE_BREAK` with `break_kind` `CARRY_FORWARD` (a free-text value of the existing param: no contract change),
  `stated_paise` the later opening, `computed_paise` the earlier closing, citing the first row of the later statement.
- Days are missing between them: a `PERIOD_GAP` on the later statement, naming the first and last missing day. No
  balance is compared across a gap: money may have moved in the days nobody sent.
- They overlap: nothing here. The service already refuses the second statement of an overlapping period.

The opening balance is the printed one, or else the first row's balance with its own amount taken back. The closing
balance is the printed one, or else the last row's balance. A balance that is not known gives no finding, and a later
statement without a row gives none either, because a `BALANCE_BREAK` must cite a row. Rows inside one statement are
checked elsewhere (`balance.py`), and nothing here changes what a `ROW` break does."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import timedelta
from itertools import pairwise
from typing import Final

from saakshya.contracts.parsed import BankStatement
from saakshya.contracts.ports import IngestionIssue

CARRY_FORWARD: Final = "CARRY_FORWARD"
GAP_REASON: Final = "STATEMENT_NOT_UPLOADED"


def opening_of(statement: BankStatement) -> int | None:
    if statement.opening_balance_paise is not None:
        return statement.opening_balance_paise
    rows = sorted(statement.transactions, key=lambda t: t.seq)
    if not rows or rows[0].balance_after_paise is None:
        return None
    first = rows[0]
    assert first.balance_after_paise is not None
    if first.direction == "CR":
        return first.balance_after_paise - first.amount_paise
    return first.balance_after_paise + first.amount_paise


def closing_of(statement: BankStatement) -> int | None:
    if statement.closing_balance_paise is not None:
        return statement.closing_balance_paise
    rows = sorted(statement.transactions, key=lambda t: t.seq)
    return rows[-1].balance_after_paise if rows else None


def _gap(doc_id: str, earlier: BankStatement, later: BankStatement) -> IngestionIssue:
    return IngestionIssue(
        doc_id=doc_id,
        code="PERIOD_GAP",
        params={
            "doc_type": "BANK_STATEMENT",
            "from_label": (earlier.period_end + timedelta(days=1)).isoformat(),
            "to_label": (later.period_start - timedelta(days=1)).isoformat(),
            "no_txn_reason": GAP_REASON,
        },
        ev_ids=(later.doc_ev_id,),
    )


def _carry(doc_id: str, earlier: BankStatement, later: BankStatement) -> IngestionIssue | None:
    closing, opening = closing_of(earlier), opening_of(later)
    rows = sorted(later.transactions, key=lambda t: t.seq)
    if closing is None or opening is None or not rows or opening == closing:
        return None
    return IngestionIssue(
        doc_id=doc_id,
        code="BALANCE_BREAK",
        params={
            "break_kind": CARRY_FORWARD,
            "stated_paise": opening,
            "computed_paise": closing,
            "diff_paise": opening - closing,
        },
        ev_ids=(rows[0].ev_id,),
    )


def carry_forward_issues(
    statements: Sequence[tuple[str, BankStatement]],
) -> dict[str, tuple[IngestionIssue, ...]]:
    """`statements`: (doc id, statement) of every statement read in the run. Returns the issues by doc id, only for
    the documents that have one."""
    accounts: dict[str, list[tuple[str, BankStatement]]] = {}
    for doc_id, statement in statements:
        accounts.setdefault(statement.account_no_hash, []).append((doc_id, statement))
    out: dict[str, list[IngestionIssue]] = {}
    for members in accounts.values():
        ordered = sorted(members, key=lambda m: (m[1].period_start, m[1].period_end, m[0]))
        for (_, earlier), (doc_id, later) in pairwise(ordered):
            if later.period_start <= earlier.period_end:
                continue  # an overlap: the service has its own rule for it
            if later.period_start > earlier.period_end + timedelta(days=1):
                out.setdefault(doc_id, []).append(_gap(doc_id, earlier, later))
            elif (issue := _carry(doc_id, earlier, later)) is not None:
                out.setdefault(doc_id, []).append(issue)
    return {doc_id: tuple(issues) for doc_id, issues in sorted(out.items())}
