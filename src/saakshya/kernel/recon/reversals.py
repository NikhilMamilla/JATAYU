"""kernel.recon.reversals: the reversal-pattern detector (recon_design.md 8.3 item 5).

Owner: Sathwik
Allowed imports: contracts, the standard library and ``kernel.finance.*``.
Status: IMPLEMENTED (W2-SW-08).

A credit is reversed by a later debit in one of two ways, tried in this order:

1. the debit's ``reversal_of`` names the credit (Intake read the link from the statement);
2. otherwise a debit whose narration is a REVERSAL (``narration.REVERSAL``: REV, REVERSAL,
   REVERSED, REFUND, REFUNDED) reverses the nearest earlier credit of exactly the same amount,
   at most ``REVERSAL_MATCH_DAYS`` (30, the window ``cashflow`` uses for refunds) before it.

Each credit and each debit takes part in at most one reversal; debits are taken in date order.

The pattern (turnover inflated at reporting dates) is reported when all three hold, as exact
integer comparisons: at least ``MIN_COUNT`` (3) reversals; reversed credits at least
``MIN_SHARE_BP`` (500) of all credits; at least half of the reversed credits dated in the last
``NEAR_END_DAYS`` (3) days of their month (a quarter end is a month end). MEDIUM; HIGH from
``HIGH_SHARE_BP`` (1500). Evidence: both legs of every reversal, largest first, at most 60.

False-positive control: a single refund and its reversal is below the count.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import timedelta
from typing import Final, Literal

from saakshya.contracts.enums import Severity
from saakshya.kernel.finance import narration
from saakshya.kernel.finance.numeric import BPS_PER_UNIT, Inconclusive, share_bps
from saakshya.kernel.finance.periods import last_day_of_month
from saakshya.kernel.finance.rows import Transaction, canonical_order, is_credit

MIN_COUNT: Final = 3
MIN_SHARE_BP: Final = 500
HIGH_SHARE_BP: Final = 1500
NEAR_END_DAYS: Final = 3
REVERSAL_MATCH_DAYS: Final = 30
EV_IDS_CAP: Final = 60


@dataclass(frozen=True, slots=True)
class Reversal:
    credit_ev_id: str
    debit_ev_id: str
    paise: int
    """The reversed credit's amount."""
    near_period_end: bool
    """The credit is dated in the last ``NEAR_END_DAYS`` days of its month."""
    via: Literal["REVERSAL_OF", "NARRATION"]


@dataclass(frozen=True, slots=True)
class ReversalPattern:
    reversal_count: int
    reversed_paise: int
    share_of_credits_bp: int
    """Half-even bp of all credits."""
    near_period_end_count: int
    severity: Severity
    ev_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ReversalResult:
    reversals: tuple[Reversal, ...]
    """Every reversal found, reported or not, in the order the debits were taken."""
    pattern: ReversalPattern | None
    """None when the three conditions do not all hold."""
    reversed_credit_ev_ids: tuple[str, ...]
    """The reversed credits when the pattern is reported (the re-check set, recon note 8.6)."""


def _near_end(txn: Transaction) -> bool:
    day = txn.txn_date
    return day.day > last_day_of_month(day.year, day.month) - NEAR_END_DAYS


def find_reversal_pattern(txns: Iterable[Transaction]) -> ReversalResult:
    """Reversed credits in the applicant's de-duplicated rows. Input order never changes the
    result."""
    rows = canonical_order(txns)
    position = {t.ev_id: i for i, t in enumerate(rows)}
    credits = {t.ev_id: t for t in rows if is_credit(t)}
    used: set[str] = set()
    found: list[Reversal] = []
    debits = [t for t in rows if not is_credit(t)]
    for debit in debits:  # 1. explicit links first, so a narration never takes a linked credit
        credit = credits.get(debit.reversal_of or "")
        if (
            credit is not None
            and credit.ev_id not in used
            and position[credit.ev_id] < position[debit.ev_id]
        ):
            used.update((credit.ev_id, debit.ev_id))
            found.append(
                Reversal(
                    credit.ev_id, debit.ev_id, credit.amount_paise, _near_end(credit), "REVERSAL_OF"
                )
            )
    for debit in debits:  # 2. REVERSAL narrations: the nearest earlier credit of the same amount
        if debit.ev_id in used or not narration.matches(narration.REVERSAL, debit.narration):
            continue
        earliest = debit.txn_date - timedelta(days=REVERSAL_MATCH_DAYS)
        for credit in reversed(rows[: position[debit.ev_id]]):
            if credit.txn_date < earliest:
                break
            if (
                is_credit(credit)
                and credit.ev_id not in used
                and credit.amount_paise == debit.amount_paise
            ):
                used.update((credit.ev_id, debit.ev_id))
                found.append(
                    Reversal(
                        credit.ev_id,
                        debit.ev_id,
                        credit.amount_paise,
                        _near_end(credit),
                        "NARRATION",
                    )
                )
                break

    total = sum(t.amount_paise for t in credits.values())
    reversed_paise = sum(r.paise for r in found)
    near = sum(1 for r in found if r.near_period_end)
    reported = (
        len(found) >= MIN_COUNT
        and reversed_paise * BPS_PER_UNIT >= MIN_SHARE_BP * total
        and 2 * near >= len(found)
    )
    if not reported:
        return ReversalResult(tuple(found), None, ())
    share = share_bps(reversed_paise, total)
    assert not isinstance(share, Inconclusive)  # total > 0: there are reversed credits
    high = reversed_paise * BPS_PER_UNIT >= HIGH_SHARE_BP * total
    largest_first = sorted(found, key=lambda r: (-r.paise, r.credit_ev_id))
    pattern = ReversalPattern(
        reversal_count=len(found),
        reversed_paise=reversed_paise,
        share_of_credits_bp=share,
        near_period_end_count=near,
        severity=Severity.HIGH if high else Severity.MEDIUM,
        ev_ids=tuple(e for r in largest_first for e in (r.credit_ev_id, r.debit_ev_id))[
            :EV_IDS_CAP
        ],
    )
    return ReversalResult(tuple(found), pattern, tuple(sorted(r.credit_ev_id for r in found)))
