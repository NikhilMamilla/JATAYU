"""kernel.recon.window_dressing: the window-dressing detector (recon_design.md 8.3 item 3).

Owner: Sathwik
Allowed imports: contracts, the standard library and ``kernel.finance.*``.
Status: IMPLEMENTED (W2-SW-08).

Rule: in a month, the credits of its last ``recon.window_dress_last_days`` (3) days are at least
``recon.window_dress_inflow_share_bp`` (4000) of the month's credits (Cash-Flow's
``MONTH_END_SPIKE_RATIO``, ``cashflow.month_end_spikes``), AND at least half of that spike is
paid out to the same parties in the first ``PAYOUT_DAYS`` (5) days of the next month. Both
comparisons are exact integer comparisons (``tail * 10000 >= 4000 * month``, ``2 * out >= tail``),
never on a rounded share. MEDIUM; HIGH for every reported month when 3 or more months are
reported.

"The same parties": EXACT party nodes of ``parties.resolve_parties`` (the same Intake
``party_key`` or an identical canonical name). A POSSIBLE match never counts: window dressing is
a pattern over amounts and dates, and a fuzzy name would let an unrelated payment complete it. A
spike credit naming no counterparty is in the spike but can never be matched, so it only makes a
finding harder to reach.

Not assessable (never a finding, never a guess): a month whose last days are not covered by a
statement (the spike is INCONCLUSIVE), or whose next 5 days are not all covered (the payout cannot
be seen). The result lists those months.

False-positive controls (8.3 and the benign look-alike table): only credits make the spike, so a
month-end salary or rent spike in debits is irrelevant; a genuine month-end sales spike with no
payout to the same parties is not reported.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import timedelta
from typing import Final

from saakshya.contracts.enums import Severity
from saakshya.contracts.period import Period
from saakshya.kernel.finance.cashflow import Flows, StatementPeriods, month_end_spikes
from saakshya.kernel.finance.numeric import (
    BPS_PER_UNIT,
    FinanceInputError,
    Inconclusive,
    InconclusiveReason,
)
from saakshya.kernel.finance.periods import merge_ranges
from saakshya.kernel.finance.rows import Transaction, canonical_order, is_credit
from saakshya.kernel.recon.parties import resolve_parties

DEFAULT_LAST_DAYS: Final = 3
DEFAULT_INFLOW_SHARE_BP: Final = 4000
PAYOUT_DAYS: Final = 5
"""The first days of the next month in which the spike must go back out (8.3; not in
``app.yaml``)."""
HIGH_MONTHS: Final = 3
EV_IDS_CAP: Final = 60


@dataclass(frozen=True, slots=True)
class WindowDressing:
    period: Period
    """The spike month."""
    spike_share_bp: int
    """The month's ``MONTH_END_SPIKE_RATIO`` (half-even bp, as Cash-Flow writes it)."""
    spike_credit_paise: int
    month_credit_paise: int
    payout_paise: int
    """Debits to the spike's parties in the first ``payout_days`` days of the next month."""
    party_keys: tuple[str, ...]
    """The EXACT party nodes paid back, sorted."""
    last_days: int
    payout_days: int
    severity: Severity
    ev_ids: tuple[str, ...]
    """Spike credits of the paid-back parties, the payouts, then the other spike credits; at most
    60 (CCR-003 item 8)."""


@dataclass(frozen=True, slots=True)
class WindowDressingResult:
    detections: tuple[WindowDressing, ...]
    """Reported months, in month order."""
    not_assessable: tuple[Period, ...]
    """Spike months whose last days or next ``payout_days`` days are not covered."""


def _check(name: str, value: int, low: int, high: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise FinanceInputError(f"{name} must be an integer in {low}..{high}")


def find_window_dressing(
    txns: Iterable[Transaction],
    months: Iterable[Flows],
    periods: StatementPeriods,
    *,
    last_days: int = DEFAULT_LAST_DAYS,
    inflow_share_bp: int = DEFAULT_INFLOW_SHARE_BP,
    payout_days: int = PAYOUT_DAYS,
    known_distinct: frozenset[str] = frozenset(),
) -> WindowDressingResult:
    """Window dressing in the applicant's de-duplicated rows (``kernel.finance.applicant``):
    ``months`` is ``monthly_flows`` of the same rows and ``periods`` their statement bounds.
    Input order never changes the result."""
    _check("inflow_share_bp", inflow_share_bp, 1, BPS_PER_UNIT)
    _check("payout_days", payout_days, 1, 28)
    rows = canonical_order(txns)
    spikes = month_end_spikes(rows, months, periods, last_days)  # checks last_days
    node_of = resolve_parties(rows, known_distinct=known_distinct).node_of
    covered = merge_ranges(periods.values())
    debits = [t for t in rows if not is_credit(t)]

    found: list[WindowDressing] = []
    unassessable: list[Period] = []
    for spike in spikes:
        month = spike.period
        if isinstance(spike.share, Inconclusive):
            if spike.share.reason is InconclusiveReason.INSUFFICIENT_PERIOD:
                unassessable.append(month)  # the month's last days are not covered: a gap
            # ZERO_DENOMINATOR (no credit at all): nothing to dress, and not a gap
            continue
        if spike.tail_paise * BPS_PER_UNIT < inflow_share_bp * spike.month_paise:
            continue
        start = month.end + timedelta(days=1)
        end = start + timedelta(days=payout_days - 1)
        if not any(lo <= start and end <= hi for lo, hi in covered):
            unassessable.append(month)
            continue
        parties = {node_of[e] for e in spike.tail_ev_ids if e in node_of}
        payouts = [
            t for t in debits if start <= t.txn_date <= end and node_of.get(t.ev_id) in parties
        ]
        payout_paise = sum(t.amount_paise for t in payouts)
        if 2 * payout_paise < spike.tail_paise:
            continue
        paid = {node_of[t.ev_id] for t in payouts}
        matched = tuple(e for e in spike.tail_ev_ids if node_of.get(e) in paid)
        rest = tuple(e for e in spike.tail_ev_ids if e not in matched)
        found.append(
            WindowDressing(
                period=month,
                spike_share_bp=spike.share,
                spike_credit_paise=spike.tail_paise,
                month_credit_paise=spike.month_paise,
                payout_paise=payout_paise,
                party_keys=tuple(sorted(paid)),
                last_days=last_days,
                payout_days=payout_days,
                severity=Severity.MEDIUM,
                ev_ids=(*matched, *(t.ev_id for t in payouts), *rest)[:EV_IDS_CAP],
            )
        )
    if len(found) >= HIGH_MONTHS:
        found = [replace(d, severity=Severity.HIGH) for d in found]
    return WindowDressingResult(tuple(found), tuple(unassessable))
