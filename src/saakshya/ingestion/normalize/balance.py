"""Running-balance validation for a bank statement. It reports; it never corrects.

`check_balances` is a pure function over integers (paise). For each printed row it checks that the
printed balance equals the previous printed balance plus the credit or minus the debit. A row that
fails is a `ROW` break: the row is kept exactly as printed, the break is reported, and nothing is
repaired or filled in (rule 4 of the Week 2 prompt, design B1). The chain continues from the PRINTED
balance of the broken row, so one wrong amount gives one break, while one wrong printed balance gives
two (its own row, and the next row, which now starts from a different number). A deleted row shows as a
break on the row after it.

Also checked when the document prints them (the summary block):
- `OPENING`: the summary's opening balance against the opening balance row.
- `CLOSING`: the summary's closing balance against the last printed balance. This is what shows a
  deleted LAST row, which no row-by-row check can see.
- `TOTAL_DEBITS`, `TOTAL_CREDITS`: the printed totals against the sum of the printed amounts. These
  two kinds use the existing free-text `break_kind` param; they need no contract change.

`stated_paise` is what the document printed, `computed_paise` what the arithmetic gives, and
`diff_paise` is stated minus computed, the exact fields of the `BALANCE_BREAK` finding.

A row that cannot be checked (no opening balance to start from) is `UNVERIFIABLE`, never `OK`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Literal


class BreakKind(StrEnum):
    ROW = "ROW"
    OPENING = "OPENING"
    CLOSING = "CLOSING"
    TOTAL_DEBITS = "TOTAL_DEBITS"
    TOTAL_CREDITS = "TOTAL_CREDITS"


RowStatus = Literal["OK", "BREAK", "UNVERIFIABLE"]


@dataclass(frozen=True, slots=True)
class BalanceRow:
    direction: Literal["CR", "DR"]
    amount_paise: int
    balance_paise: int


@dataclass(frozen=True, slots=True)
class StatedTotals:
    """What the summary block printed. Any field may be None if the document did not print it."""

    opening_paise: int | None = None
    debits_paise: int | None = None
    credits_paise: int | None = None
    closing_paise: int | None = None


@dataclass(frozen=True, slots=True)
class BalanceBreak:
    kind: BreakKind
    index: int | None
    """Position of the row in the list given (0-based) for `ROW`; None for the other kinds."""
    stated_paise: int
    computed_paise: int

    @property
    def diff_paise(self) -> int:
        return self.stated_paise - self.computed_paise


@dataclass(frozen=True, slots=True)
class BalanceReport:
    breaks: tuple[BalanceBreak, ...]
    row_status: tuple[RowStatus, ...]

    @property
    def all_rows_verified(self) -> bool:
        """True only if every row was checked and none broke (the generic parser's acceptance)."""
        return all(status == "OK" for status in self.row_status)

    @property
    def clean(self) -> bool:
        return not self.breaks and self.all_rows_verified


def check_balances(
    opening_paise: int | None,
    rows: Sequence[BalanceRow],
    stated: StatedTotals | None = None,
) -> BalanceReport:
    """Check `rows` (in printed order) against `opening_paise`, and the summary if given."""
    breaks: list[BalanceBreak] = []
    status: list[RowStatus] = []
    previous = opening_paise
    for index, row in enumerate(rows):
        if previous is None:
            status.append("UNVERIFIABLE")
        else:
            computed = (
                previous + row.amount_paise
                if row.direction == "CR"
                else previous - row.amount_paise
            )
            if computed == row.balance_paise:
                status.append("OK")
            else:
                status.append("BREAK")
                breaks.append(BalanceBreak(BreakKind.ROW, index, row.balance_paise, computed))
        previous = row.balance_paise

    if stated is not None:
        debits = sum(r.amount_paise for r in rows if r.direction == "DR")
        credits = sum(r.amount_paise for r in rows if r.direction == "CR")
        checks = (
            (BreakKind.OPENING, stated.opening_paise, opening_paise),
            (BreakKind.CLOSING, stated.closing_paise, previous),
            (BreakKind.TOTAL_DEBITS, stated.debits_paise, debits),
            (BreakKind.TOTAL_CREDITS, stated.credits_paise, credits),
        )
        for kind, said, computed_value in checks:
            if said is not None and computed_value is not None and said != computed_value:
                breaks.append(BalanceBreak(kind, None, said, computed_value))
    return BalanceReport(tuple(breaks), tuple(status))
