"""kernel.finance.emi: recurring loan-instalment detection and ``EMI_OUTFLOW`` (design note 2.11).

Owner: Sathwik
Allowed imports: contracts, the standard library and ``kernel.finance.*``.
Status: IMPLEMENTED (Week 2), formula ``EMI_OUTFLOW`` v1.

A series is a run of debits that look like one loan's instalments:
(a) one group: the same ``party_key`` if the row has one, else the same narration family (the
    normalised narration without tokens that contain a digit and without the reference label
    words ``REF``, ``REFNO``, ``UTR``, ``TXN``, ``NO``, so reference numbers and dates do not
    split a series);
(b) at least ``min_occurrences`` (config ``cashflow.emi_min_occurrences``, 3) occurrences in
    distinct, consecutive calendar months;
(c) every amount within ``amount_tolerance_bp`` (``cashflow.emi_amount_tolerance_bp``, 200) of
    the group's median amount;
(d) every day of month within ``day_tolerance_days`` (``cashflow.emi_day_tolerance_days``, 3) of
    the median day, the median day clamped to the month's last day (a 31st instalment is paid on
    28 or 29 February);
(e) at least one occurrence matches the EMI narration rule or has channel ``ECS_NACH``, and no
    occurrence matches the SIP/insurance veto (a mutual-fund SIP is also a monthly NACH debit).
Condition (e) keeps regular supplier and rent payments out.

Choices written down (design note 2.11 leaves them open):
- Medians are exact (``Fraction``, mean of the two middle values for an even count).
- One pass, no iteration: amount filter on the group median, then day filter on the median day
  of the rows that passed the amount filter.
- At most one instalment per month and series: if two rows of one group pass both filters in
  one month, the one nearest the median day counts (ties: canonical order); the other is not
  an instalment of this series.
- A group can hold several series (a loan closed and a new one started later): every maximal
  run of consecutive months with at least ``min_occurrences`` months is its own series.
Every function sorts its input with ``canonical_order`` first; the input order never changes the
result. No floats; amounts are integer paise; the range value is rounded half-up to the paise.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Final

from saakshya.contracts.enums import ChannelKind
from saakshya.kernel.finance import narration
from saakshya.kernel.finance.numeric import (
    BPS_PER_UNIT,
    FinanceInputError,
    Inconclusive,
    InconclusiveReason,
    div_round_half_up,
)
from saakshya.kernel.finance.periods import (
    Period,
    last_day_of_month,
    month_period,
    period_sort_key,
)
from saakshya.kernel.finance.rows import Transaction, canonical_order, is_credit, narration_text

EMI_VERSION: Final = 1
DEFAULT_MIN_OCCURRENCES: Final = 3
DEFAULT_DAY_TOLERANCE_DAYS: Final = 3
DEFAULT_AMOUNT_TOLERANCE_BP: Final = 200


@dataclass(frozen=True, slots=True)
class EmiSeries:
    """One detected instalment series: one debit per month over consecutive months."""

    group_key: str
    ev_ids: tuple[str, ...]
    months: tuple[Period, ...]
    total_paise: int


@dataclass(frozen=True, slots=True)
class MonthEmi:
    """Detected instalments paid in one calendar month (all series together)."""

    period: Period
    emi_paise: int
    ev_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class EmiOutflow:
    """``EMI_OUTFLOW``: per month and the RANGE monthly average over the months given."""

    monthly: tuple[MonthEmi, ...]
    range_value: int | Inconclusive
    ev_ids: tuple[str, ...]


REFERENCE_WORDS: Final = frozenset({"REF", "REFNO", "UTR", "TXN", "NO"})
"""Label words that only introduce a reference number; dropped with the number itself."""


def narration_family(text: str) -> str:
    """The normalised narration without reference numbers: every token that contains a digit,
    and the label words that introduce one (``REFERENCE_WORDS``), are removed."""
    tokens = narration.normalise_narration(text).replace(":", " ").split(" ")
    return " ".join(
        t for t in tokens if t and t not in REFERENCE_WORDS and not any(c.isdigit() for c in t)
    )


def group_key(txn: Transaction) -> str:
    """Condition (a): the canonical counterparty if known, else the narration family."""
    if txn.party_key is not None:
        return f"P:{txn.party_key}"
    return f"N:{narration_family(txn.narration)}"


def _median(values: Sequence[int]) -> Fraction:
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return Fraction(ordered[mid])
    return Fraction(ordered[mid - 1] + ordered[mid], 2)


def _within_bp(amount: int, median: Fraction, tolerance_bp: int) -> bool:
    return abs(amount - median) * BPS_PER_UNIT <= tolerance_bp * median


def _day_offset(txn: Transaction, median_day: Fraction) -> Fraction:
    day = txn.txn_date
    expected = min(median_day, Fraction(last_day_of_month(day.year, day.month)))
    return abs(day.day - expected)


def _has_emi_marker(txn: Transaction) -> bool:
    return txn.channel == ChannelKind.ECS_NACH or narration.matches(
        narration.EMI_DEBIT, narration_text(txn)
    )


def _is_vetoed(txn: Transaction) -> bool:
    return narration.matches(narration.EMI_VETO, narration_text(txn))


def _month_index(txn: Transaction) -> int:
    return txn.txn_date.year * 12 + txn.txn_date.month - 1


def _check_params(min_occurrences: int, day_tolerance_days: int, amount_tolerance_bp: int) -> None:
    for name, value in (
        ("min_occurrences", min_occurrences),
        ("day_tolerance_days", day_tolerance_days),
        ("amount_tolerance_bp", amount_tolerance_bp),
    ):
        if type(value) is not int:
            raise FinanceInputError(f"{name} must be an int")
    if min_occurrences < 2:
        raise FinanceInputError("min_occurrences must be at least 2")
    if not 0 <= day_tolerance_days <= 15:
        raise FinanceInputError("day_tolerance_days must be between 0 and 15")
    if not 0 <= amount_tolerance_bp <= BPS_PER_UNIT:
        raise FinanceInputError("amount_tolerance_bp must be between 0 and 10000")


def _series_in_group(
    key: str,
    debits: Sequence[Transaction],
    min_occurrences: int,
    day_tolerance_days: int,
    amount_tolerance_bp: int,
) -> list[EmiSeries]:
    if len(debits) < min_occurrences:
        return []
    median_amount = _median([t.amount_paise for t in debits])
    by_amount = [
        t for t in debits if _within_bp(t.amount_paise, median_amount, amount_tolerance_bp)
    ]
    if len(by_amount) < min_occurrences:
        return []
    median_day = _median([t.txn_date.day for t in by_amount])
    kept = [t for t in by_amount if _day_offset(t, median_day) <= day_tolerance_days]
    per_month: dict[int, Transaction] = {}
    for txn in kept:  # canonical order, so the first of two equally near rows wins
        index = _month_index(txn)
        best = per_month.get(index)
        if best is None or _day_offset(txn, median_day) < _day_offset(best, median_day):
            per_month[index] = txn
    runs: list[list[Transaction]] = []
    for index in sorted(per_month):
        if runs and _month_index(runs[-1][-1]) == index - 1:
            runs[-1].append(per_month[index])
        else:
            runs.append([per_month[index]])
    found: list[EmiSeries] = []
    for run in runs:
        if len(run) < min_occurrences:
            continue
        if not any(_has_emi_marker(t) for t in run) or any(_is_vetoed(t) for t in run):
            continue
        found.append(
            EmiSeries(
                group_key=key,
                ev_ids=tuple(t.ev_id for t in run),
                months=tuple(month_period(t.txn_date.year, t.txn_date.month) for t in run),
                total_paise=sum(t.amount_paise for t in run),
            )
        )
    return found


def detect_emi_series(
    txns: Iterable[Transaction],
    *,
    min_occurrences: int = DEFAULT_MIN_OCCURRENCES,
    day_tolerance_days: int = DEFAULT_DAY_TOLERANCE_DAYS,
    amount_tolerance_bp: int = DEFAULT_AMOUNT_TOLERANCE_BP,
) -> tuple[EmiSeries, ...]:
    """Every instalment series among the debits of ``txns`` (APPLICANT rows; credits ignored).

    Sorted by group key, then first month. The defaults equal ``config/app.yaml`` ``cashflow.*``;
    the agent passes the configured values.
    """
    _check_params(min_occurrences, day_tolerance_days, amount_tolerance_bp)
    groups: dict[str, list[Transaction]] = {}
    for txn in canonical_order(txns):
        if not is_credit(txn):
            groups.setdefault(group_key(txn), []).append(txn)
    found: list[EmiSeries] = []
    for key in sorted(groups):
        found.extend(
            _series_in_group(
                key, groups[key], min_occurrences, day_tolerance_days, amount_tolerance_bp
            )
        )
    return tuple(found)


def emi_outflow(
    series: Iterable[EmiSeries],
    txns: Iterable[Transaction],
    months: Iterable[Period],
) -> EmiOutflow:
    """``EMI_OUTFLOW`` per month for ``months`` and their monthly average (half-up paise).

    ``months`` are the months to report and average over (the agent passes the full months
    covered, design note 2.12). No month -> the range value is Inconclusive
    (INSUFFICIENT_PERIOD). No series in a month -> 0 for that month: "no instalment detected" is
    a true statement, never a guess. ``txns`` must contain every row the series name.
    """
    month_list = sorted(set(months), key=period_sort_key)
    if any(m.kind != "MONTH" for m in month_list):
        raise FinanceInputError("emi_outflow needs MONTH periods")
    by_id = {t.ev_id: t for t in canonical_order(txns)}
    rows: list[Transaction] = []
    for one in series:
        for ev_id in one.ev_ids:
            if ev_id not in by_id:
                raise FinanceInputError("series names a row that is not in the input")
            rows.append(by_id[ev_id])
    ordered = canonical_order(rows)  # also refuses a row named by two series
    monthly: list[MonthEmi] = []
    for month in month_list:
        inside = [t for t in ordered if month.start <= t.txn_date <= month.end]
        monthly.append(
            MonthEmi(month, sum(t.amount_paise for t in inside), tuple(t.ev_id for t in inside))
        )
    if not monthly:
        empty = Inconclusive(InconclusiveReason.INSUFFICIENT_PERIOD, "months")
        return EmiOutflow((), empty, ())
    total = sum(m.emi_paise for m in monthly)
    return EmiOutflow(
        monthly=tuple(monthly),
        range_value=div_round_half_up(total, len(monthly)),
        ev_ids=tuple(e for m in monthly for e in m.ev_ids),
    )
