"""kernel.recon.gst_bank: GST vs bank reconciliation core (recon_design.md 8.1, W2-SW-04).

Owner: Sathwik
Allowed imports: contracts, the standard library and ``kernel.finance.*``.
Status: IMPLEMENTED (Week 2). Pure functions: no I/O, no clock, no floats.

What it does:
- ``compare``: one GST-side value against one bank-side value. ``diff_bp`` uses the larger side
  as denominator (symmetric, never above 10000 bp). The WITHIN / OUTSIDE decision is made in
  exact integer arithmetic (``abs(l - r) * 10000 <= tolerance_bp * max(l, r)``); the stored
  ``diff_bp`` is rounded half-even for display only. So "exactly 1000 bp" is WITHIN and one paisa
  more is OUTSIDE even though both display as 1000 bp (T-REC-03).
- Unit anomaly: an OUTSIDE pair whose ``max / min`` is within ``band_bp`` of 100, 1,000,
  1,00,000 or 1,00,00,000 is ``UNIT_ANOMALY`` (a unit mistake, not fraud): no mismatch.
- ``severity``: OUTSIDE up to 2 x tolerance MEDIUM, beyond HIGH (exact); one level higher when the
  bank is above GST and a round-trip or cycle sits on the same credits (cap CRITICAL).
- ``reconcile_gst_bank``: period alignment (never pro-rated), one comparison per aligned GST
  return, the gaps and missing filings, and the one RANGE ``BANK_TO_GST_RATIO`` value.

Alignment (8.1 steps 1 to 3, generalised 6 Dec 2026): only FILED GSTR-3B returns are compared
with the bank. A return aligns when every calendar month of its period is a full bank month; its
window is the return's own period (MONTH, QUARTER, or an FY summary such as scenario A's). A
return that only partly overlaps the full bank months is ``NO_ALIGNED_WINDOW``; one wholly outside
them is ignored. Two different FILED returns covering one month are ``DUPLICATE_PERIOD`` (never
first-wins); identical copies count once. A NOT_FILED return inside the bank months is a missing
filing; an UNKNOWN status is ``FILING_STATUS_UNKNOWN``.

Missing periods (board 7.1, decision D-R1): a full bank month covered by no GSTR-3B at all is
``PERIOD_GAP`` when it lies inside the uploaded series (Intake raises that finding; Fraud only
consumes it) and ``MISSING_FILING`` when it lies outside the series. With no GSTR-3B at all, one
``MISSING_FILING`` covers every full bank month. Missing months are grouped by FY quarter when
the uploaded returns are quarterly, else by month.

The ratio (decisions A5, A6; 7.1 (2)): bank business credits (raw ``MONTHLY_TURNOVER``, flagged
credits are not subtracted) over the GST invoice value, both over the aligned months; 4 dp
half-even. Status PARTIAL when any month of the applicant window is not aligned; no aligned
month -> Inconclusive (INSUFFICIENT_PERIOD); GST side 0 -> Inconclusive (ZERO_DENOMINATOR).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Final, Literal

from saakshya.contracts.enums import Severity
from saakshya.contracts.parsed import GstReturn
from saakshya.kernel.finance.cashflow import Flows
from saakshya.kernel.finance.numeric import (
    BPS_PER_UNIT,
    MAX_PAISE,
    FinanceInputError,
    Inconclusive,
    InconclusiveReason,
    div_round_half_even,
    quantize_ratio,
    safe_div,
)
from saakshya.kernel.finance.periods import (
    Period,
    fy_quarter_period_of,
    last_day_of_month,
    month_period,
    month_period_of,
    next_month_start,
    period_sort_key,
    range_period,
)

RECON_VERSION: Final = 1
DEFAULT_TOLERANCE_BP: Final = 1000
DEFAULT_UNIT_ANOMALY_BAND_BP: Final = 500
UNIT_FACTORS: Final = (100, 1_000, 100_000, 10_000_000)
"""Paise vs rupees, thousands, lakh, crore. 10 is deliberately absent: a 10x gap may be fraud."""
INVOICE_PARTS: Final = (
    "taxable_outward_paise",
    "zero_rated_paise",
    "nil_exempt_paise",
    "non_gst_paise",
    "igst_paise",
    "cgst_paise",
    "sgst_paise",
    "cess_paise",
)
"""GST invoice value = every outward part plus every tax (bank credits are tax-inclusive)."""


class ReconStatus(StrEnum):
    WITHIN = "WITHIN"
    OUTSIDE = "OUTSIDE"
    UNIT_ANOMALY = "UNIT_ANOMALY"
    INCONCLUSIVE = "INCONCLUSIVE"


class Direction(StrEnum):
    BANK_ABOVE_GST = "BANK_ABOVE_GST"
    BANK_BELOW_GST = "BANK_BELOW_GST"


class GapReason(StrEnum):
    NO_ALIGNED_WINDOW = "NO_ALIGNED_WINDOW"
    PERIOD_GAP = "PERIOD_GAP"
    DUPLICATE_PERIOD = "DUPLICATE_PERIOD"
    FILING_STATUS_UNKNOWN = "FILING_STATUS_UNKNOWN"
    MISSING_FILING = "MISSING_FILING"


_SEVERITY_ORDER: Final = (Severity.MEDIUM, Severity.HIGH, Severity.CRITICAL)


@dataclass(frozen=True, slots=True)
class Comparison:
    """One GST-side value against one bank-side value."""

    status: ReconStatus
    diff_bp: int | Inconclusive
    direction: Direction | None
    unit_factor: int | None


def _check_paise(*values: int) -> None:
    for value in values:
        if type(value) is not int or not 0 <= value <= MAX_PAISE:
            raise FinanceInputError("reconciliation amounts are int paise in 0..MAX_PAISE")


def diff_bp(left: int, right: int) -> int | Inconclusive:
    """``abs(left - right) / max(left, right)`` in bp, half-even; both 0 -> ZERO_DENOMINATOR."""
    _check_paise(left, right)
    larger = max(left, right)
    if larger == 0:
        return Inconclusive(InconclusiveReason.ZERO_DENOMINATOR, "both_sides_zero")
    return div_round_half_even(abs(left - right) * BPS_PER_UNIT, larger)


def _check_bp(name: str, value: int) -> None:
    if type(value) is not int or not 0 <= value <= BPS_PER_UNIT:
        raise FinanceInputError(f"{name} must be an int in 0..10000")


def _unit_factor(left: int, right: int, band_bp: int) -> int | None:
    low, high = min(left, right), max(left, right)
    if low == 0:
        return None
    for factor in UNIT_FACTORS:
        expected = factor * low
        if abs(high - expected) * BPS_PER_UNIT <= band_bp * expected:
            return factor
    return None


def compare(
    gst_paise: int,
    bank_paise: int,
    *,
    tolerance_bp: int = DEFAULT_TOLERANCE_BP,
    band_bp: int = DEFAULT_UNIT_ANOMALY_BAND_BP,
) -> Comparison:
    """WITHIN, OUTSIDE, UNIT_ANOMALY or INCONCLUSIVE (both sides 0), with the bank's direction."""
    _check_bp("tolerance_bp", tolerance_bp)
    _check_bp("band_bp", band_bp)
    diff = diff_bp(gst_paise, bank_paise)
    if isinstance(diff, Inconclusive):
        return Comparison(ReconStatus.INCONCLUSIVE, diff, None, None)
    direction: Direction | None = None
    if bank_paise > gst_paise:
        direction = Direction.BANK_ABOVE_GST
    elif bank_paise < gst_paise:
        direction = Direction.BANK_BELOW_GST
    larger = max(gst_paise, bank_paise)
    if abs(gst_paise - bank_paise) * BPS_PER_UNIT <= tolerance_bp * larger:
        return Comparison(ReconStatus.WITHIN, diff, direction, None)
    factor = _unit_factor(gst_paise, bank_paise, band_bp)
    if factor is not None:
        return Comparison(ReconStatus.UNIT_ANOMALY, diff, direction, factor)
    return Comparison(ReconStatus.OUTSIDE, diff, direction, None)


def severity(
    comparison: Comparison,
    gst_paise: int,
    bank_paise: int,
    *,
    tolerance_bp: int = DEFAULT_TOLERANCE_BP,
    round_trip_on_same_credits: bool = False,
) -> Severity | None:
    """Mismatch severity, or None when there is no mismatch finding (WITHIN, UNIT_ANOMALY,
    INCONCLUSIVE). The 2 x tolerance boundary is exact, like the WITHIN decision."""
    if comparison.status is not ReconStatus.OUTSIDE:
        return None
    _check_bp("tolerance_bp", tolerance_bp)
    larger = max(gst_paise, bank_paise)
    medium = abs(gst_paise - bank_paise) * BPS_PER_UNIT <= 2 * tolerance_bp * larger
    level = 0 if medium else 1
    if round_trip_on_same_credits and comparison.direction is Direction.BANK_ABOVE_GST:
        level += 1
    return _SEVERITY_ORDER[min(level, len(_SEVERITY_ORDER) - 1)]


# ------------------------------------------------------------------------------ GST values


@dataclass(frozen=True, slots=True)
class InvoiceValue:
    paise: int
    ev_ids: tuple[str, ...]
    missing_parts: tuple[str, ...]
    """Parts the return does not state (None): listed, never guessed as 0."""


def gst_invoice_value(ret: GstReturn) -> InvoiceValue:
    """Taxable + zero-rated + nil/exempt + non-GST + IGST + CGST + SGST + cess (8.1 matrix)."""
    total = 0
    ev_ids: list[str] = []
    missing: list[str] = []
    for part in INVOICE_PARTS:
        value = getattr(ret, part)
        if value is None:
            missing.append(part)
            continue
        total += value
        if part in ret.field_ev_ids:
            ev_ids.append(ret.field_ev_ids[part])
    return InvoiceValue(total, tuple(ev_ids), tuple(missing))


# ------------------------------------------------------------------------------ alignment


def months_of(period: Period) -> tuple[Period, ...] | None:
    """The calendar months a period consists of; None if it does not start on day 1 and end on
    a month's last day (such a period cannot be compared month by month)."""
    if period.start.day != 1:
        return None
    end = period.end
    if end.day != last_day_of_month(end.year, end.month):
        return None
    months: list[Period] = []
    cursor: date = period.start
    while cursor <= end:
        months.append(month_period(cursor.year, cursor.month))
        cursor = next_month_start(cursor)
    return tuple(months)


@dataclass(frozen=True, slots=True)
class Window:
    """One aligned comparison: a FILED GSTR-3B against the bank over the same months."""

    period: Period
    months: tuple[Period, ...]
    gst: InvoiceValue
    bank_paise: int
    bank_ev_ids: tuple[str, ...]
    comparison: Comparison

    @property
    def ev_ids(self) -> tuple[str, ...]:
        return (*self.bank_ev_ids, *self.gst.ev_ids)


@dataclass(frozen=True, slots=True)
class Gap:
    """A period that is not compared, and why."""

    period: Period
    reason: GapReason


@dataclass(frozen=True, slots=True)
class Ratio:
    """The run's one RANGE ``BANK_TO_GST_RATIO`` (period: the applicant statement window)."""

    value: Decimal | Inconclusive
    status: Literal["OK", "PARTIAL", "INCONCLUSIVE"]
    period: Period
    aligned_months: tuple[Period, ...]
    ev_ids: tuple[str, ...]
    comparison: Comparison | None
    """The comparison over all aligned months together (None without an aligned month)."""


@dataclass(frozen=True, slots=True)
class GstBankResult:
    windows: tuple[Window, ...]
    gaps: tuple[Gap, ...]
    """NO_ALIGNED_WINDOW, PERIOD_GAP, DUPLICATE_PERIOD, FILING_STATUS_UNKNOWN: no finding of ours."""
    missing_filings: tuple[Gap, ...]
    """MISSING_FILING: Fraud's finding (basis MISSING)."""
    ratio: Ratio


def _group_missing(months: Sequence[Period], quarterly: bool) -> tuple[Period, ...]:
    groups: dict[str, Period] = {}
    for month in months:
        group = fy_quarter_period_of(month.start) if quarterly else month
        groups.setdefault(group.label, group)
    return tuple(sorted(groups.values(), key=period_sort_key))


def _gap_sort(gap: Gap) -> tuple[date, date, str]:
    return (*period_sort_key(gap.period), gap.reason.value)


def reconcile_gst_bank(
    month_flows: Iterable[Flows],
    full_months: Iterable[Period],
    returns: Iterable[GstReturn],
    window: Period,
    *,
    tolerance_bp: int = DEFAULT_TOLERANCE_BP,
    band_bp: int = DEFAULT_UNIT_ANOMALY_BAND_BP,
) -> GstBankResult:
    """GST vs bank over aligned periods (module docstring). ``month_flows`` are
    ``cashflow.monthly_flows`` of the APPLICANT rows; ``full_months`` their full months;
    ``window`` the applicant statement window (the ratio's period). The input order of
    ``returns`` never changes the result."""
    _check_bp("tolerance_bp", tolerance_bp)
    flows = {f.period.label: f for f in month_flows}
    full = {m.label: m for m in full_months}
    if any(label not in flows for label in full):
        raise FinanceInputError("full month without flows: pass monthly_flows of the same rows")
    unique = {r.model_dump_json(): r for r in returns if r.form == "GSTR3B"}
    gst3b = [unique[k] for k in sorted(unique)]

    gaps: list[Gap] = []
    missing: list[Gap] = []
    covered: dict[str, list[GstReturn]] = {}
    for ret in gst3b:
        months = months_of(ret.period)
        if months is None:
            gaps.append(Gap(ret.period, GapReason.NO_ALIGNED_WINDOW))
            continue
        for month in months:
            covered.setdefault(month.label, []).append(ret)
    candidates: list[GstReturn] = []
    for ret in gst3b:
        months = months_of(ret.period)
        if months is None:
            continue
        inside = [m for m in months if m.label in full]
        if not inside:
            continue  # wholly outside the bank months: nothing to compare
        if any(len(covered[m.label]) > 1 for m in months):
            gaps.append(Gap(ret.period, GapReason.DUPLICATE_PERIOD))
        elif ret.filing_status == "NOT_FILED":
            missing.append(Gap(ret.period, GapReason.MISSING_FILING))
        elif ret.filing_status == "UNKNOWN":
            gaps.append(Gap(ret.period, GapReason.FILING_STATUS_UNKNOWN))
        elif len(inside) != len(months):
            gaps.append(Gap(ret.period, GapReason.NO_ALIGNED_WINDOW))
        else:
            candidates.append(ret)

    uncovered = [full[label] for label in sorted(full) if label not in covered]
    uncovered.sort(key=period_sort_key)
    if not gst3b:
        if uncovered:
            span = range_period(uncovered[0].start, uncovered[-1].end)
            missing.append(Gap(span, GapReason.MISSING_FILING))
    else:
        first = min(r.period.start for r in gst3b)
        last = max(r.period.end for r in gst3b)
        quarterly = all(r.filing_frequency == "QUARTERLY" for r in gst3b)
        inside_series = [m for m in uncovered if first <= m.start and m.end <= last]
        outside_series = [m for m in uncovered if not (first <= m.start and m.end <= last)]
        gaps.extend(Gap(p, GapReason.PERIOD_GAP) for p in _group_missing(inside_series, quarterly))
        missing.extend(
            Gap(p, GapReason.MISSING_FILING) for p in _group_missing(outside_series, quarterly)
        )

    windows: list[Window] = []
    for ret in sorted(candidates, key=lambda r: period_sort_key(r.period)):
        months = months_of(ret.period) or ()
        used = [flows[m.label] for m in months]
        bank = sum(f.turnover for f in used)
        value = gst_invoice_value(ret)
        windows.append(
            Window(
                period=ret.period,
                months=months,
                gst=value,
                bank_paise=bank,
                bank_ev_ids=tuple(e for f in used for e in f.business_ev_ids),
                comparison=compare(value.paise, bank, tolerance_bp=tolerance_bp, band_bp=band_bp),
            )
        )
    return GstBankResult(
        windows=tuple(windows),
        gaps=tuple(sorted(gaps, key=_gap_sort)),
        missing_filings=tuple(sorted(missing, key=_gap_sort)),
        ratio=_ratio(windows, window, tolerance_bp, band_bp),
    )


def _window_months(window: Period) -> tuple[Period, ...]:
    months: list[Period] = []
    cursor = window.start.replace(day=1)
    while cursor <= window.end:
        months.append(month_period_of(cursor))
        cursor = next_month_start(cursor)
    return tuple(months)


def _ratio(windows: Sequence[Window], window: Period, tolerance_bp: int, band_bp: int) -> Ratio:
    aligned = tuple(sorted({m for w in windows for m in w.months}, key=period_sort_key))
    if not windows:
        no_window = Inconclusive(InconclusiveReason.INSUFFICIENT_PERIOD, "aligned_months")
        return Ratio(no_window, "INCONCLUSIVE", window, (), (), None)
    bank = sum(w.bank_paise for w in windows)
    gst = sum(w.gst.paise for w in windows)
    ev_ids = tuple(e for w in windows for e in w.ev_ids)
    overall = (
        compare(gst, bank, tolerance_bp=tolerance_bp, band_bp=band_bp)
        if max(gst, bank) <= MAX_PAISE
        else None
    )
    quotient = safe_div(bank, gst)
    if isinstance(quotient, Inconclusive):
        return Ratio(quotient, "INCONCLUSIVE", window, aligned, ev_ids, overall)
    value = quantize_ratio(quotient)
    if isinstance(value, Inconclusive):  # pragma: no cover - bounded by MAX_PAISE sums
        return Ratio(value, "INCONCLUSIVE", window, aligned, ev_ids, overall)
    labels = {m.label for m in aligned}
    complete = all(m.label in labels for m in _window_months(window))
    return Ratio(value, "OK" if complete else "PARTIAL", window, aligned, ev_ids, overall)
