"""kernel.recon.round_trip: the round-tripping detector (recon_design.md 8.3 item 1).

Owner: Sathwik
Allowed imports: contracts, the standard library and ``kernel.finance.*``.
Status: IMPLEMENTED (W2-SW-05).

Rule: a pair is a debit to party P and a credit from P, in either order, at most
``recon.round_trip_window_days`` (30) apart, with amounts within
``recon.round_trip_amount_tolerance_bp`` (1000) of the larger. Pairs are matched greedily in
date order and each row is used at most once. A party is reported when it has at least
``recon.round_trip_min_pairs`` (2) pairs or its paired credits reach
``recon.round_trip_min_share_bp`` (500) of business turnover; MEDIUM, HIGH at 5 pairs or
1500 bp. Every boundary is an exact integer comparison.

Parties come from ``parties.resolve_parties``: EXACT parties first (in key order), then each
POSSIBLE link (strongest first) over the rows still unused, where a pair must join the two sides
of the link. A POSSIBLE detection carries ``match_level = POSSIBLE`` and is capped at MEDIUM.

False-positive controls (8.3 and the benign look-alike table): a credit takes part only if it is
business turnover or promoter capital (a refund ``EX_REVERSAL``, loan disbursal, interest, own
transfer, returned payment or out-of-period credit never does); a debit never takes part if its
narration is an EMI or it goes to one of the applicant's own accounts. A supplier paid every
month with nothing coming back makes no pair.

Reversals (R-SW-11(b), agreed by Nikhil Tue 8 Dec 2026; D-R1, one fact one finding): a credit
that a later debit reverses, and that debit, never take part. The links are exactly the ones
``reversals.find_reversal_pattern`` makes (the debit's ``reversal_of``, else a REVERSAL narration
of the same amount at most 30 days after the credit), whether or not the reversal pattern is
reported, so such a pair is ``REVERSAL_PATTERN``'s fact and never also ``ROUND_TRIPPING``. The
severity rules are unchanged.

The result lists the credit legs of every reported pair (``recheck_credit_ev_ids``): the set
the Fraud agent sends in ``REQUEST_RECHECK`` (W2-SW-07 sends it; this module only computes it).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from saakshya.contracts.enums import Severity
from saakshya.kernel.finance import narration
from saakshya.kernel.finance.cashflow import CreditClass
from saakshya.kernel.finance.numeric import (
    BPS_PER_UNIT,
    FinanceInputError,
    Inconclusive,
    share_bps,
)
from saakshya.kernel.finance.rows import Transaction, canonical_order, is_credit
from saakshya.kernel.recon.parties import (
    DEFAULT_POSSIBLE_SCORE_BP,
    MatchLevel,
    PartyIndex,
    resolve_parties,
)
from saakshya.kernel.recon.reversals import find_reversal_pattern

DEFAULT_WINDOW_DAYS: Final = 30
DEFAULT_AMOUNT_TOLERANCE_BP: Final = 1000
DEFAULT_MIN_PAIRS: Final = 2
DEFAULT_MIN_SHARE_BP: Final = 500
HIGH_PAIRS: Final = 5
HIGH_SHARE_BP: Final = 1500
EV_IDS_CAP: Final = 60
ELIGIBLE_CREDIT_CLASSES: Final = frozenset({CreditClass.BUSINESS, CreditClass.EX_PROMOTER_CAPITAL})


@dataclass(frozen=True, slots=True)
class Pair:
    debit_ev_id: str
    credit_ev_id: str
    debit_paise: int
    credit_paise: int
    days_apart: int


@dataclass(frozen=True, slots=True)
class RoundTrip:
    party_key: str
    """The party node key; for a POSSIBLE link, ``left|right``."""
    match_level: MatchLevel
    pairs: tuple[Pair, ...]
    total_paise: int
    """Sum of the paired credit legs."""
    share_of_turnover_bp: int | None
    """Paired credits over business turnover, half-even; None when turnover is 0."""
    reported: bool
    severity: Severity | None
    """None when not reported."""
    ev_ids: tuple[str, ...]
    """Both legs of every pair, largest pair first, at most 60 (CCR-003 item 8)."""


@dataclass(frozen=True, slots=True)
class RoundTripResult:
    round_trips: tuple[RoundTrip, ...]
    """Reported detections, party key order (EXACT first, then POSSIBLE)."""
    below_threshold: tuple[RoundTrip, ...]
    """Parties with at least one pair that do not reach the reporting rule: never a finding."""
    recheck_credit_ev_ids: tuple[str, ...]
    parties: PartyIndex


def _check(name: str, value: int, low: int, high: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise FinanceInputError(f"{name} must be an integer in {low}..{high}")


def _within(a: int, b: int, tolerance_bp: int) -> bool:
    return abs(a - b) * BPS_PER_UNIT <= tolerance_bp * max(a, b)


def _eligible(
    txns: Sequence[Transaction], classes: Mapping[str, CreditClass], own_keys: frozenset[str]
) -> dict[str, Transaction]:
    out: dict[str, Transaction] = {}
    for txn in txns:
        if is_credit(txn):
            if txn.ev_id not in classes:
                raise FinanceInputError("credit without a class: pass classify_credits output")
            if classes[txn.ev_id] in ELIGIBLE_CREDIT_CLASSES:
                out[txn.ev_id] = txn
        elif not narration.is_emi(txn.narration) and txn.party_key not in own_keys:
            out[txn.ev_id] = txn
    return out


def _pair_greedily(
    legs: Sequence[Transaction],
    side: Mapping[str, str] | None,
    window_days: int,
    tolerance_bp: int,
) -> list[Pair]:
    """Date order; each leg pairs with the earliest later unused leg of the other direction
    (and, for a POSSIBLE link, the other side of the link)."""
    ordered = canonical_order(legs)
    used: set[str] = set()
    pairs: list[Pair] = []
    for i, first in enumerate(ordered):
        if first.ev_id in used:
            continue
        for second in ordered[i + 1 :]:
            days = (second.txn_date - first.txn_date).days
            if days > window_days:
                break
            if second.ev_id in used or second.direction == first.direction:
                continue
            if side is not None and side[second.ev_id] == side[first.ev_id]:
                continue
            if not _within(first.amount_paise, second.amount_paise, tolerance_bp):
                continue
            debit, credit = (second, first) if is_credit(first) else (first, second)
            pairs.append(
                Pair(debit.ev_id, credit.ev_id, debit.amount_paise, credit.amount_paise, days)
            )
            used.update((first.ev_id, second.ev_id))
            break
    return pairs


def _detection(
    party_key: str,
    level: MatchLevel,
    pairs: Sequence[Pair],
    turnover_paise: int,
    *,
    min_pairs: int,
    min_share_bp: int,
) -> RoundTrip:
    total = sum(p.credit_paise for p in pairs)
    share = share_bps(total, turnover_paise) if turnover_paise > 0 else None
    share_bp = None if isinstance(share, Inconclusive) else share
    by_share = turnover_paise > 0 and total * BPS_PER_UNIT >= min_share_bp * turnover_paise
    reported = len(pairs) >= min_pairs or by_share
    high = len(pairs) >= HIGH_PAIRS or (
        turnover_paise > 0 and total * BPS_PER_UNIT >= HIGH_SHARE_BP * turnover_paise
    )
    severity: Severity | None = None
    if reported:
        severity = Severity.HIGH if high and level is MatchLevel.EXACT else Severity.MEDIUM
    largest_first = sorted(
        pairs, key=lambda p: (-max(p.debit_paise, p.credit_paise), p.debit_ev_id, p.credit_ev_id)
    )
    ev_ids = tuple(e for p in largest_first for e in (p.debit_ev_id, p.credit_ev_id))
    return RoundTrip(
        party_key=party_key,
        match_level=level,
        pairs=tuple(pairs),
        total_paise=total,
        share_of_turnover_bp=share_bp,
        reported=reported,
        severity=severity,
        ev_ids=ev_ids[:EV_IDS_CAP],
    )


def find_round_trips(
    txns: Iterable[Transaction],
    classes: Mapping[str, CreditClass],
    turnover_paise: int,
    *,
    own_keys: frozenset[str] = frozenset(),
    window_days: int = DEFAULT_WINDOW_DAYS,
    amount_tolerance_bp: int = DEFAULT_AMOUNT_TOLERANCE_BP,
    min_pairs: int = DEFAULT_MIN_PAIRS,
    min_share_bp: int = DEFAULT_MIN_SHARE_BP,
    possible_score_bp: int = DEFAULT_POSSIBLE_SCORE_BP,
    known_distinct: frozenset[str] = frozenset(),
) -> RoundTripResult:
    """Round-trips in the applicant's de-duplicated rows (``kernel.finance.applicant``).
    ``classes`` are its credit classes, ``turnover_paise`` its business turnover over the same
    rows (the sum of ``MONTHLY_TURNOVER``), ``own_keys`` the applicant's account holder keys.
    ``known_distinct`` (party keys of account holders with their own statement) is passed to
    ``resolve_parties``: such parties are never linked as POSSIBLE. Input order never changes the
    result."""
    _check("window_days", window_days, 0, 366)
    _check("amount_tolerance_bp", amount_tolerance_bp, 0, BPS_PER_UNIT)
    _check("min_pairs", min_pairs, 1, 10**6)
    _check("min_share_bp", min_share_bp, 0, BPS_PER_UNIT)
    _check("turnover_paise", turnover_paise, 0, 10**18)
    rows = canonical_order(txns)
    reversal_legs = {
        e for r in find_reversal_pattern(rows).reversals for e in (r.credit_ev_id, r.debit_ev_id)
    }
    eligible = {
        e: t for e, t in _eligible(rows, classes, own_keys).items() if e not in reversal_legs
    }
    parties = resolve_parties(
        rows, possible_score_bp=possible_score_bp, known_distinct=known_distinct
    )
    used: set[str] = set()
    found: list[RoundTrip] = []
    rule = {"min_pairs": min_pairs, "min_share_bp": min_share_bp}

    for node in parties.nodes:
        legs = [eligible[e] for e in node.ev_ids if e in eligible]
        pairs = _pair_greedily(legs, None, window_days, amount_tolerance_bp)
        if pairs:
            used.update(e for p in pairs for e in (p.debit_ev_id, p.credit_ev_id))
            found.append(_detection(node.key, MatchLevel.EXACT, pairs, turnover_paise, **rule))

    nodes = {n.key: n for n in parties.nodes}
    for link in parties.possible:
        side = dict.fromkeys(nodes[link.left].ev_ids, link.left) | dict.fromkeys(
            nodes[link.right].ev_ids, link.right
        )
        legs = [eligible[e] for e in side if e in eligible and e not in used]
        pairs = _pair_greedily(legs, side, window_days, amount_tolerance_bp)
        if pairs:
            used.update(e for p in pairs for e in (p.debit_ev_id, p.credit_ev_id))
            key = f"{link.left}|{link.right}"
            found.append(_detection(key, MatchLevel.POSSIBLE, pairs, turnover_paise, **rule))

    reported = tuple(r for r in found if r.reported)
    return RoundTripResult(
        round_trips=reported,
        below_threshold=tuple(r for r in found if not r.reported),
        recheck_credit_ev_ids=tuple(sorted({p.credit_ev_id for r in reported for p in r.pairs})),
        parties=parties,
    )
