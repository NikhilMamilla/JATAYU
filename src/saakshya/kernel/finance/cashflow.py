"""kernel.finance.cashflow: deterministic cash-flow calculators over bank transactions.

Owner: Sathwik
Allowed imports: contracts, the standard library and ``kernel.finance.*``.
Status: PARTIAL (1 Dec 2026): ``classify_credits`` (rules 1-6 of design note 2.7),
``monthly_flows``, ``range_flows``, ``cash_deposit_share``. Week 2: ``coverage_status``,
``avg_monthly_turnover`` (2.12b) and ``total_inflow_adjusted`` (2.8, ``TOTAL_INFLOW_ADJ``).
W2-SW-10: ``month_end_spikes`` (2.14, ``MONTH_END_SPIKE_RATIO``) and ``inflow_concentration``
(2.16, ``INFLOW_CONCENTRATION``). Bounce count and ABB are in ``bounces.py`` and ``balances.py``.
Rule 7 (EX_RETURNED_PAYMENT) is ``reclassify_returned_payments``, run after bounce detection.

Every function sorts its input with ``canonical_order`` first, so the input order never changes
the output. Inputs are the APPLICANT's de-duplicated transactions (de-duplication of overlapping
statements is a separate step, design note section 4). Definitions: finance_design.md 2.7-2.9.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Literal

from saakshya.contracts.enums import ChannelKind
from saakshya.kernel.finance import narration
from saakshya.kernel.finance.bounces import BounceEvent, ReturnKind
from saakshya.kernel.finance.numeric import (
    BPS_PER_UNIT,
    RATIO_PLACES,
    FinanceInputError,
    Inconclusive,
    InconclusiveReason,
    div_round_half_up,
    share_bps,
)
from saakshya.kernel.finance.periods import (
    Coverage,
    Period,
    coverage_of,
    last_n_days,
    merge_ranges,
    month_period_of,
    period_sort_key,
)
from saakshya.kernel.finance.rows import Transaction, canonical_order, is_credit, narration_text

CLASSIFY_VERSION: Final = 1
REVERSAL_LOOKBACK_DAYS: Final = 30
"""A refund/reversal credit is excluded only if a matching debit exists in the 30 days before it."""

StatementPeriods = Mapping[str, tuple[date, date]]


class CreditClass(StrEnum):
    """Turnover class of a credit. Every non-BUSINESS class is an exclusion reason code."""

    BUSINESS = "BUSINESS"
    EX_OUT_OF_PERIOD = "EX_OUT_OF_PERIOD"
    EX_OWN_TRANSFER = "EX_OWN_TRANSFER"
    EX_REVERSAL = "EX_REVERSAL"
    EX_LOAN_DISBURSAL = "EX_LOAN_DISBURSAL"
    EX_INTEREST = "EX_INTEREST"
    EX_PROMOTER_CAPITAL = "EX_PROMOTER_CAPITAL"
    EX_RETURNED_PAYMENT = "EX_RETURNED_PAYMENT"


def _in_own_period(txn: Transaction, periods: StatementPeriods) -> bool:
    bounds = periods.get(txn.statement_id)
    if bounds is None:
        raise FinanceInputError("transaction refers to an unknown statement_id")
    return bounds[0] <= txn.txn_date <= bounds[1]


def _has_prior_matching_debit(credit: Transaction, debits: tuple[Transaction, ...]) -> bool:
    earliest = credit.txn_date - timedelta(days=REVERSAL_LOOKBACK_DAYS)
    for debit in debits:
        if debit.statement_id != credit.statement_id or not earliest <= debit.txn_date:
            continue
        if (debit.txn_date, debit.seq) >= (credit.txn_date, credit.seq):
            continue
        if credit.instrument_ref and debit.instrument_ref:
            if credit.instrument_ref == debit.instrument_ref:
                return True
        elif debit.amount_paise == credit.amount_paise:
            return True
    return False


def classify_credits(
    txns: Iterable[Transaction],
    statement_periods: StatementPeriods,
    applicant_keys: frozenset[str],
    promoter_keys: frozenset[str],
) -> Mapping[str, CreditClass]:
    """Give every credit exactly one class (design note 2.7, rules version 1; first match wins).

    ``applicant_keys``: party keys of the applicant itself (own-account transfers).
    ``promoter_keys``: EXACT-matched party keys of promoters/directors/partners from KYC.
    Returns a read-only mapping ev_id -> class, in canonical transaction order.
    """
    ordered = canonical_order(txns)
    debits = tuple(t for t in ordered if not is_credit(t))
    result: dict[str, CreditClass] = {}
    for txn in ordered:
        if is_credit(txn):
            result[txn.ev_id] = _classify_one(
                txn, debits, statement_periods, applicant_keys, promoter_keys
            )
        else:
            _in_own_period(
                txn, statement_periods
            )  # unknown statement ids fail loudly for debits too
    return MappingProxyType(result)


def _classify_one(
    txn: Transaction,
    debits: tuple[Transaction, ...],
    periods: StatementPeriods,
    applicant_keys: frozenset[str],
    promoter_keys: frozenset[str],
) -> CreditClass:
    text = narration_text(txn)
    if not _in_own_period(txn, periods):
        return CreditClass.EX_OUT_OF_PERIOD
    if txn.party_key is not None and txn.party_key in applicant_keys:
        return CreditClass.EX_OWN_TRANSFER
    if txn.reversal_of is not None or (
        narration.matches(narration.REVERSAL, text) and _has_prior_matching_debit(txn, debits)
    ):
        return CreditClass.EX_REVERSAL
    if narration.matches(narration.LOAN_DISBURSAL, text):
        return CreditClass.EX_LOAN_DISBURSAL
    if narration.matches(narration.INTEREST_CREDIT, text):
        return CreditClass.EX_INTEREST
    if txn.party_key is not None and txn.party_key in promoter_keys:
        return CreditClass.EX_PROMOTER_CAPITAL
    return CreditClass.BUSINESS


# ------------------------------------------------------------------------------ flows


@dataclass(frozen=True, slots=True)
class Flows:
    """Totals for one period. ``turnover`` = business credits only. ev id tuples are the inputs."""

    period: Period
    total_inflow: int
    total_outflow: int
    turnover: int
    credit_ev_ids: tuple[str, ...]
    debit_ev_ids: tuple[str, ...]
    business_ev_ids: tuple[str, ...]
    out_of_period_ev_ids: tuple[str, ...]

    @property
    def net_inflow(self) -> int:
        return self.total_inflow - self.total_outflow


def _classes_cover(credits: tuple[Transaction, ...], classes: Mapping[str, CreditClass]) -> None:
    missing = [t.ev_id for t in credits if t.ev_id not in classes]
    if missing:
        raise FinanceInputError("credit without a class: run classify_credits on the same input")


def monthly_flows(
    txns: Iterable[Transaction],
    statement_periods: StatementPeriods,
    classes: Mapping[str, CreditClass],
) -> tuple[Flows, ...]:
    """Inflow, outflow, net and turnover per calendar month (design note 2.8).

    Months: every calendar month touched by the statement periods, including months with no
    transactions (they get zeros, never disappear). A transaction counts in the month of its
    ``txn_date`` and only if that date is inside its own statement's stated period; others are
    listed in ``out_of_period_ev_ids`` of the month they fall in, if that month is reported, and
    always by ``out_of_period()``.
    """
    ordered = canonical_order(txns)
    _classes_cover(tuple(t for t in ordered if is_credit(t)), classes)
    coverage = coverage_of(statement_periods.values())
    months = sorted(coverage.full_months + coverage.partial_months, key=period_sort_key)
    by_month: dict[str, list[Transaction]] = {m.label: [] for m in months}
    for txn in ordered:
        label = month_period_of(txn.txn_date).label
        if label in by_month:
            by_month[label].append(txn)
    return tuple(_flows(m, by_month[m.label], statement_periods, classes) for m in months)


def _flows(
    period: Period,
    txns: Iterable[Transaction],
    statement_periods: StatementPeriods,
    classes: Mapping[str, CreditClass],
) -> Flows:
    credits: list[Transaction] = []
    debits: list[Transaction] = []
    business: list[Transaction] = []
    outside: list[str] = []
    for txn in txns:
        if not _in_own_period(txn, statement_periods):
            outside.append(txn.ev_id)
        elif is_credit(txn):
            credits.append(txn)
            if classes[txn.ev_id] is CreditClass.BUSINESS:
                business.append(txn)
        else:
            debits.append(txn)
    return Flows(
        period=period,
        total_inflow=sum(t.amount_paise for t in credits),
        total_outflow=sum(t.amount_paise for t in debits),
        turnover=sum(t.amount_paise for t in business),
        credit_ev_ids=tuple(t.ev_id for t in credits),
        debit_ev_ids=tuple(t.ev_id for t in debits),
        business_ev_ids=tuple(t.ev_id for t in business),
        out_of_period_ev_ids=tuple(outside),
    )


def range_flows(months: Iterable[Flows], period: Period) -> Flows:
    """Sum monthly flows into one RANGE value (partition property: exact, no rounding)."""
    items = sorted(months, key=lambda f: period_sort_key(f.period))
    return Flows(
        period=period,
        total_inflow=sum(f.total_inflow for f in items),
        total_outflow=sum(f.total_outflow for f in items),
        turnover=sum(f.turnover for f in items),
        credit_ev_ids=tuple(e for f in items for e in f.credit_ev_ids),
        debit_ev_ids=tuple(e for f in items for e in f.debit_ev_ids),
        business_ev_ids=tuple(e for f in items for e in f.business_ev_ids),
        out_of_period_ev_ids=tuple(e for f in items for e in f.out_of_period_ev_ids),
    )


# ------------------------------------------------------------------------------ cash share


def is_cash(txn: Transaction) -> bool:
    """Cash credit: channel CASH, or the narration matches the cash-deposit rule."""
    return txn.channel == ChannelKind.CASH or narration.matches(
        narration.CASH_DEPOSIT, narration_text(txn)
    )


@dataclass(frozen=True, slots=True)
class CashShare:
    """CASH_DEPOSIT_SHARE result: basis points of business credits that are cash, or Inconclusive."""

    share: int | Inconclusive
    cash_paise: int
    business_paise: int
    cash_ev_ids: tuple[str, ...]
    business_ev_ids: tuple[str, ...]


def cash_deposit_share(
    txns: Iterable[Transaction], classes: Mapping[str, CreditClass]
) -> CashShare:
    """Cash business credits / business credits in basis points (design note 2.9).

    Business credits of 0 -> share is Inconclusive(ZERO_DENOMINATOR); never 0 % or 100 %.
    """
    ordered = canonical_order(txns)
    credits = tuple(t for t in ordered if is_credit(t))
    _classes_cover(credits, classes)
    business = tuple(t for t in credits if classes[t.ev_id] is CreditClass.BUSINESS)
    cash = tuple(t for t in business if is_cash(t))
    business_paise = sum(t.amount_paise for t in business)
    cash_paise = sum(t.amount_paise for t in cash)
    return CashShare(
        share=share_bps(cash_paise, business_paise),
        cash_paise=cash_paise,
        business_paise=business_paise,
        cash_ev_ids=tuple(t.ev_id for t in cash),
        business_ev_ids=tuple(t.ev_id for t in business),
    )


@dataclass(frozen=True, slots=True)
class MonthEndSpike:
    """``MONTH_END_SPIKE_RATIO`` for one month (design note 2.14)."""

    period: Period
    share: int | Inconclusive
    """Basis points of the month's credits that fall in its last ``last_days`` days."""
    status: Literal["OK", "PARTIAL"]
    """PARTIAL when the statements cover only part of the month (the value is still computed
    when its last days are covered); an Inconclusive ``share`` overrides it."""
    tail_paise: int
    month_paise: int
    tail_ev_ids: tuple[str, ...]


def month_end_spikes(
    txns: Iterable[Transaction],
    months: Iterable[Flows],
    periods: StatementPeriods,
    last_days: int,
) -> tuple[MonthEndSpike, ...]:
    """One ``MONTH_END_SPIKE_RATIO`` per month of ``months`` (``monthly_flows`` of the same rows):
    ``share_bps(credits in the month's last last_days days, the month's credits)``.

    The month's credits are exactly ``Flows.credit_ev_ids`` (the ``TOTAL_INFLOW`` of that month),
    so all credits count: an own-account transfer or a loan landing at month end is the kind of
    inflow window dressing uses. Last days not all covered by a statement -> Inconclusive
    (INSUFFICIENT_PERIOD), never a share of a part-seen tail; no credit -> Inconclusive
    (ZERO_DENOMINATOR). Whether a spike is window dressing is the Fraud agent's call (recon
    note section 3), not this function's.
    """
    if isinstance(last_days, bool) or not isinstance(last_days, int) or not 1 <= last_days <= 28:
        raise FinanceInputError("last_days must be an int in 1..28")
    by_id = {t.ev_id: t for t in canonical_order(txns)}
    covered = merge_ranges(periods.values())
    out: list[MonthEndSpike] = []
    for flows in sorted(months, key=lambda f: period_sort_key(f.period)):
        month = flows.period
        if month.kind != "MONTH":
            raise FinanceInputError("month_end_spikes needs MONTH flows")
        tail = last_n_days(month, last_days)
        whole = any(start <= month.start and month.end <= end for start, end in covered)
        status: Literal["OK", "PARTIAL"] = "OK" if whole else "PARTIAL"
        missing = [e for e in flows.credit_ev_ids if e not in by_id]
        if missing:
            raise FinanceInputError("credit in flows without its row: pass the same input")
        in_tail = tuple(
            e for e in flows.credit_ev_ids if tail.start <= by_id[e].txn_date <= tail.end
        )
        tail_paise = sum(by_id[e].amount_paise for e in in_tail)
        if not any(start <= tail.start and tail.end <= end for start, end in covered):
            share: int | Inconclusive = Inconclusive(
                InconclusiveReason.INSUFFICIENT_PERIOD, "month_end_days"
            )
        else:
            share = share_bps(tail_paise, flows.total_inflow)
        out.append(MonthEndSpike(month, share, status, tail_paise, flows.total_inflow, in_tail))
    return tuple(out)


@dataclass(frozen=True, slots=True)
class InflowConcentration:
    """``INFLOW_CONCENTRATION`` v1 (design note 2.16)."""

    value: Decimal | Inconclusive
    top_party: str | None
    top_paise: int
    business_paise: int
    top_ev_ids: tuple[str, ...]
    """The top counterparty's credits (the numerator), in canonical order."""
    business_ev_ids: tuple[str, ...]
    """Every business credit (the denominator), in canonical order."""


def inflow_concentration(
    txns: Iterable[Transaction],
    classes: Mapping[str, CreditClass],
    party_of: Mapping[str, str],
) -> InflowConcentration:
    """Share of business credits from the single largest counterparty, 4 dp rounded UP.

    ``party_of`` maps a credit's ev id to its counterparty (the caller's EXACT party resolution,
    ``kernel.recon.parties``); a POSSIBLE match never merges, so the value is a lower bound when
    one buyer appears under spellings that only POSSIBLE-match. The denominator is every business
    credit (the ``CASH_DEPOSIT_SHARE`` base); cash credits and credits naming no counterparty
    count there but are never attributed to a party, even if ``party_of`` names one. Rounded up so
    a share just above a "less than or equal" limit is never shown at the limit (2,000,001 of
    4,000,000 -> 0.5001, not 0.5000). Ties: the smaller party key, the value is the same.
    Business credits 0 -> Inconclusive (ZERO_DENOMINATOR); no attributable credit ->
    Inconclusive (MISSING_INPUT): 0 would claim "no concentration" with nothing measured.
    """
    credits = tuple(t for t in canonical_order(txns) if is_credit(t))
    _classes_cover(credits, classes)
    business = tuple(t for t in credits if classes[t.ev_id] is CreditClass.BUSINESS)
    business_paise = sum(t.amount_paise for t in business)
    if business_paise == 0:
        missing = Inconclusive(InconclusiveReason.ZERO_DENOMINATOR, "business_credits")
        return InflowConcentration(missing, None, 0, 0, (), ())
    per_party: dict[str, list[Transaction]] = {}
    for txn in business:
        party = party_of.get(txn.ev_id)
        if party is not None and not is_cash(txn):
            per_party.setdefault(party, []).append(txn)
    if not per_party:
        unnamed = Inconclusive(InconclusiveReason.MISSING_INPUT, "counterparty")
        ids = tuple(t.ev_id for t in business)
        return InflowConcentration(unnamed, None, 0, business_paise, (), ids)
    totals = {party: sum(t.amount_paise for t in rows) for party, rows in per_party.items()}
    top = min(totals, key=lambda party: (-totals[party], party))
    scaled = -((-totals[top] * BPS_PER_UNIT) // business_paise)  # ceiling, exact integers
    return InflowConcentration(
        value=Decimal(scaled).scaleb(-RATIO_PLACES),
        top_party=top,
        top_paise=totals[top],
        business_paise=business_paise,
        top_ev_ids=tuple(t.ev_id for t in per_party[top]),
        business_ev_ids=tuple(t.ev_id for t in business),
    )


def out_of_period(
    txns: Iterable[Transaction], statement_periods: StatementPeriods
) -> tuple[str, ...]:
    """Ev ids of every transaction dated outside its own statement's stated period.

    These are excluded from all flows; the agent lists them so nothing disappears silently.
    """
    return tuple(t.ev_id for t in canonical_order(txns) if not _in_own_period(t, statement_periods))


# ------------------------------------------------------------------------------ Week 2 metrics

RangeStatus = Literal["OK", "PARTIAL"]


def coverage_status(coverage: Coverage, required_months: int) -> RangeStatus:
    """Status of a RANGE bank metric (design note 4): PARTIAL with fewer full months than
    ``required_months`` (config ``cashflow.required_months``) or with a gap month, else OK."""
    if type(required_months) is not int or required_months < 1:
        raise FinanceInputError("required_months must be a positive int")
    if len(coverage.full_months) < required_months or coverage.gap_months:
        return "PARTIAL"
    return "OK"


@dataclass(frozen=True, slots=True)
class AvgTurnover:
    """``AVG_MONTHLY_TURNOVER`` (design note 2.12b) over the full months covered."""

    value: int | Inconclusive
    months: tuple[Period, ...]
    business_ev_ids: tuple[str, ...]


def avg_monthly_turnover(flows: Iterable[Flows], full_months: Iterable[Period]) -> AvgTurnover:
    """Sum of ``MONTHLY_TURNOVER`` over the full months / their number, rounded half-up.

    No full month -> Inconclusive (INSUFFICIENT_PERIOD). A full month without a ``Flows`` entry
    is a programmer error (``monthly_flows`` reports every month the statements touch).
    """
    by_label = {f.period.label: f for f in flows}
    months = tuple(sorted(set(full_months), key=period_sort_key))
    if not months:
        return AvgTurnover(Inconclusive(InconclusiveReason.INSUFFICIENT_PERIOD, "months"), (), ())
    if any(m.label not in by_label for m in months):
        raise FinanceInputError("full month without flows: pass monthly_flows of the same input")
    used = [by_label[m.label] for m in months]
    total = sum(f.turnover for f in used)
    return AvgTurnover(
        value=div_round_half_up(total, len(used)),
        months=months,
        business_ev_ids=tuple(e for f in used for e in f.business_ev_ids),
    )


@dataclass(frozen=True, slots=True)
class InflowAdjusted:
    """``TOTAL_INFLOW_ADJ`` (design note 2.8): business credits minus Fraud's flagged credits."""

    value: int | Inconclusive
    business_paise: int
    excluded_paise: int
    kept_ev_ids: tuple[str, ...]
    """Business credits that stay in the value (the metric's inputs)."""
    excluded_ev_ids: tuple[str, ...]
    """Flagged business credits that were subtracted."""
    already_excluded_ev_ids: tuple[str, ...]
    """Flagged credits that were not business credits anyway (nothing subtracted twice)."""
    bad_ev_ids: tuple[str, ...]
    """Flagged ids that are unknown in the input or are debits: the value is then Inconclusive."""


def total_inflow_adjusted(
    txns: Iterable[Transaction],
    classes: Mapping[str, CreditClass],
    flagged_ev_ids: Iterable[str],
) -> InflowAdjusted:
    """Business credits minus the credits named in Fraud's ``RECHECK_INFLOW_EXCLUDING`` message.

    ``flagged_ev_ids`` is a set (duplicates ignored); an empty set gives the plain business
    total. An id that is not a row of ``txns`` or that is a debit makes the value Inconclusive
    (MISSING_INPUT, detail ``recheck_ev_ids``) and is listed in ``bad_ev_ids`` so the agent
    reports it as an error; it is never silently skipped (fail closed).
    """
    ordered = canonical_order(txns)
    credits = tuple(t for t in ordered if is_credit(t))
    _classes_cover(credits, classes)
    flagged = frozenset(flagged_ev_ids)
    known_credits = {t.ev_id for t in credits}
    bad = tuple(sorted(e for e in flagged if e not in known_credits))
    business = tuple(t for t in credits if classes[t.ev_id] is CreditClass.BUSINESS)
    kept = tuple(t for t in business if t.ev_id not in flagged)
    excluded = tuple(t for t in business if t.ev_id in flagged)
    already = tuple(
        t.ev_id
        for t in credits
        if t.ev_id in flagged and classes[t.ev_id] is not CreditClass.BUSINESS
    )
    business_paise = sum(t.amount_paise for t in business)
    excluded_paise = sum(t.amount_paise for t in excluded)
    value: int | Inconclusive = business_paise - excluded_paise
    if bad:
        value = Inconclusive(InconclusiveReason.MISSING_INPUT, "recheck_ev_ids")
    return InflowAdjusted(
        value=value,
        business_paise=business_paise,
        excluded_paise=excluded_paise,
        kept_ev_ids=tuple(t.ev_id for t in kept),
        excluded_ev_ids=tuple(t.ev_id for t in excluded),
        already_excluded_ev_ids=already,
        bad_ev_ids=bad,
    )


def reclassify_returned_payments(
    classes: Mapping[str, CreditClass], events: Iterable[BounceEvent]
) -> Mapping[str, CreditClass]:
    """Rule 7 of design note 2.7 (``EX_RETURNED_PAYMENT``), applied after bounce detection.

    A credit leg of an OWN_PAYMENT return event gives back the applicant's own failed payment:
    it is not business turnover. Only BUSINESS credits change class (an earlier rule's reason is
    kept); RECEIVED_CHEQUE events are left alone (that money never arrived in the first place, so
    its credit leg is the deposit itself, already counted once). Returns a new read-only mapping.
    """
    result = dict(classes)
    for event in events:
        if event.kind is not ReturnKind.OWN_PAYMENT:
            continue
        for ev_id in event.ev_ids:
            if result.get(ev_id) is CreditClass.BUSINESS:
                result[ev_id] = CreditClass.EX_RETURNED_PAYMENT
    return MappingProxyType(result)
