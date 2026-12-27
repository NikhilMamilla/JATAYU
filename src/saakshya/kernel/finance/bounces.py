"""kernel.finance.bounces: returned-payment events and BOUNCE_COUNT (finance_design.md 2.10).

Owner: Sathwik
Allowed imports: contracts, the standard library and ``kernel.finance.*``.
Status: IMPLEMENTED (1 Dec 2026), rules version 1.

Definitions
- A return leg is a transaction whose narration matches ``narration.is_return``.
- Legs of one returned instrument form ONE event: grouped by (statement, instrument_ref) when the
  reference is printed, else by (statement, date, amount); a charges leg without a reference
  ("RETURN CHGS 590"), or with a reference no return leg has (many banks number every row), joins
  an event of the same statement and date, or is an event of its own (a bank only charges for a
  return that happened).
- Kind: RECEIVED_CHEQUE if any leg says so explicitly (O/W RTN, DEP RET: a cheque the applicant
  deposited bounced, the payer's problem); otherwise OWN_PAYMENT (the applicant's own cheque or
  mandate). An event with no explicit wording either way is counted as OWN_PAYMENT (conservative)
  and also counted in ``ambiguous_count`` so the CAM can say so.
- BOUNCE_COUNT = OWN_PAYMENT events in the last ``lookback_months`` FULL calendar months covered
  by the statements. Fewer full months, or a gap/partial month inside the window -> PARTIAL.
  No full month at all -> INCONCLUSIVE.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Final, Literal

from saakshya.kernel.finance import narration
from saakshya.kernel.finance.numeric import (
    FinanceInputError,
    Inconclusive,
    InconclusiveReason,
    ensure_int_in_range,
)
from saakshya.kernel.finance.periods import Period, contains, coverage_of, range_period
from saakshya.kernel.finance.rows import Transaction, canonical_order, narration_text

BOUNCE_VERSION: Final = 1
MAX_LOOKBACK_MONTHS: Final = 60
Status = Literal["OK", "PARTIAL", "INCONCLUSIVE"]


class ReturnKind(StrEnum):
    OWN_PAYMENT = "OWN_PAYMENT"
    RECEIVED_CHEQUE = "RECEIVED_CHEQUE"


@dataclass(frozen=True, slots=True)
class BounceEvent:
    kind: ReturnKind
    event_date: date
    ev_ids: tuple[str, ...]
    explicit: bool
    """True if the kind was decided by explicit wording (I/W, NACH, O/W, DEP RET...)."""


def _is_charge(txn: Transaction) -> bool:
    return narration.matches(narration.RETURN_CHARGES, narration_text(txn))


def _kind(legs: list[Transaction]) -> tuple[ReturnKind, bool]:
    texts = [narration_text(leg) for leg in legs]
    if any(narration.matches(narration.RECEIVED_CHEQUE_RETURN, t) for t in texts):
        return ReturnKind.RECEIVED_CHEQUE, True
    if any(narration.matches(narration.OWN_PAYMENT_RETURN, t) for t in texts):
        return ReturnKind.OWN_PAYMENT, True
    return ReturnKind.OWN_PAYMENT, False


def bounce_events(txns: Iterable[Transaction]) -> tuple[BounceEvent, ...]:
    """Group return legs into events, in date order. Pure; input order never matters."""
    legs = [t for t in canonical_order(txns) if narration.is_return(narration_text(t))]
    returned = {(t.statement_id, t.instrument_ref) for t in legs if not _is_charge(t)}
    groups: dict[tuple[str, ...], list[Transaction]] = {}
    loose_charges: list[Transaction] = []
    for leg in legs:
        own_event = not _is_charge(leg) or (leg.statement_id, leg.instrument_ref) in returned
        if leg.instrument_ref and own_event:
            groups.setdefault(("REF", leg.statement_id, leg.instrument_ref), []).append(leg)
        elif _is_charge(leg):
            loose_charges.append(leg)
        else:
            key = ("DAY", leg.statement_id, leg.txn_date.isoformat(), str(leg.amount_paise))
            groups.setdefault(key, []).append(leg)
    for charge in loose_charges:
        same_day = [
            members
            for members in groups.values()
            if members[0].statement_id == charge.statement_id
            and any(m.txn_date == charge.txn_date for m in members)
        ]
        if same_day:
            same_day[0].append(charge)
        else:
            own = ("CHG", charge.statement_id, charge.instrument_ref or charge.ev_id)
            groups.setdefault(own, []).append(charge)
    events = []
    for members in groups.values():
        kind, explicit = _kind(members)
        ordered = canonical_order(members)
        events.append(
            BounceEvent(kind, ordered[0].txn_date, tuple(m.ev_id for m in ordered), explicit)
        )
    return tuple(sorted(events, key=lambda e: (e.event_date, e.ev_ids)))


@dataclass(frozen=True, slots=True)
class BounceResult:
    count: int | Inconclusive
    received_count: int
    ambiguous_count: int
    events: tuple[BounceEvent, ...]
    window: Period | None
    months_used: int
    status: Status


def bounce_count(
    txns: Iterable[Transaction],
    statement_periods: Mapping[str, tuple[date, date]],
    lookback_months: int,
) -> BounceResult:
    """BOUNCE_COUNT over the last ``lookback_months`` full months (config: 6)."""
    lookback = ensure_int_in_range(lookback_months, "lookback_months", 1, MAX_LOOKBACK_MONTHS)
    if isinstance(lookback, Inconclusive):
        raise FinanceInputError("lookback_months must be an int in 1..60")
    coverage = coverage_of(statement_periods.values())
    if not coverage.full_months:
        missing = Inconclusive(InconclusiveReason.MISSING_INPUT, "full_months")
        return BounceResult(missing, 0, 0, (), None, 0, "INCONCLUSIVE")
    used = coverage.full_months[-lookback:]
    window = range_period(used[0].start, used[-1].end)
    holes = [m for m in coverage.gap_months + coverage.partial_months if contains(window, m.start)]
    status: Status = "OK" if len(used) == lookback and not holes else "PARTIAL"
    in_window = []
    for txn in txns:
        bounds = statement_periods.get(txn.statement_id)
        if bounds is None:
            raise FinanceInputError("transaction refers to an unknown statement_id")
        if contains(window, txn.txn_date) and bounds[0] <= txn.txn_date <= bounds[1]:
            in_window.append(txn)
    events = bounce_events(in_window)
    own = [e for e in events if e.kind is ReturnKind.OWN_PAYMENT]
    return BounceResult(
        count=len(own),
        received_count=len(events) - len(own),
        ambiguous_count=sum(1 for e in own if not e.explicit),
        events=events,
        window=window,
        months_used=len(used),
        status=status,
    )
