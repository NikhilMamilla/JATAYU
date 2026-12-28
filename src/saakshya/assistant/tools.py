"""Answers worked out by code: payments in the statements, and "what if the loan were different".

A language model is never asked to add, compare or count. The question is read with fixed patterns; when a pattern does
not fit, the tool says nothing and the ordinary search answers.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_DOWN, ROUND_FLOOR, Decimal
from typing import Any

from saakshya.assistant.cards import money
from saakshya.contracts.formulas import DscrReq, EmiAmortReq
from saakshya.contracts.parsed import BankStatement
from saakshya.contracts.transactions import Transaction
from saakshya.kernel.finance import registry
from saakshya.kernel.finance.bounces import bounce_events

MONTHS = {
    m: i
    for i, m in enumerate(
        [
            "january",
            "february",
            "march",
            "april",
            "may",
            "june",
            "july",
            "august",
            "september",
            "october",
            "november",
            "december",
        ],
        1,
    )
}
MONTHS |= {k[:3]: v for k, v in MONTHS.items()}
UNITS = {
    "crore": 10_000_000,
    "cr": 10_000_000,
    "lakh": 100_000,
    "lakhs": 100_000,
    "lac": 100_000,
    "l": 100_000,
    "thousand": 1000,
    "k": 1000,
}
_AMOUNT = re.compile(
    r"(?:rs\.?|inr|₹)?\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*(crore|cr|lakhs?|lac|l|thousand|k)?\b(?!\s*(?:months?|years?|%|percent|days?))",
    re.I,
)
_TENURE = re.compile(r"([0-9]+)\s*(months?|years?)", re.I)
_PAYMENT_WORDS = re.compile(
    r"\b(payments?|paid|pay|received?|transactions?|transfers?|credits?|debits?|deposits?|withdrawals?|sent|rows?|money (?:from|to)|entries|came (?:from|in)|went (?:to|out)|payers?|customers?|buyers?|suppliers?)\b",
    re.I,
)
_WHAT_IF = re.compile(
    r"\b(what if|if (?:the |we |they )?(?:loan|amount|tenure|ask|take|give|reduce|increase)|instead of|suppose|reduce the loan|increase the loan|for how much|maximum loan|max loan|how much (?:loan )?can|afford|if (?:we|i|they))\b",
    re.I,
)


@dataclass(frozen=True, slots=True)
class ToolAnswer:
    tool: str
    text: str
    ev_ids: tuple[str, ...]
    rows: tuple[Mapping[str, Any], ...] = ()


def _amount(text: str) -> int | None:
    best = None
    for m in _AMOUNT.finditer(text):
        number = m[1].replace(",", "")
        unit = UNITS.get((m[2] or "").lower(), 1)
        if unit == 1 and float(number) < 100:
            continue
        best = round(float(number) * unit * 100)
    return best


def payments(question: str, statements: Sequence[BankStatement]) -> ToolAnswer | None:
    if not _PAYMENT_WORDS.search(question):
        return None
    low = question.lower()
    rows = [(s, t) for s in statements if s.holder_role == "APPLICANT" for t in s.transactions]
    parties = {
        t.party_key: (t.counterparty_raw or t.party_key).title() for _, t in rows if t.party_key
    }
    flat = re.sub(r"[^a-z0-9 ]", " ", low)
    named = sorted(
        (
            k
            for k in parties
            if k
            and (
                k.lower() in flat
                or (len(k.split()[0]) > 4 and k.split()[0].lower() in flat.split())
            )
        ),
        key=len,
        reverse=True,
    )
    month = next(
        (
            MONTHS[w]
            for w in flat.split()
            if w in MONTHS and (w != "may" or re.search(r"\b(in|of|during) may\b|\bmay 20", flat))
        ),
        None,
    )
    over = re.search(r"\b(above|over|more than|greater than|at least|bigger than)\b", low)
    under = re.search(r"\b(below|under|less than|smaller than)\b", low)
    amount = _amount(low) if over or under else None
    largest = re.search(r"\b(largest|biggest|highest|top)\b", low)
    if not (named or month or amount or largest):
        return None
    out = re.search(
        r"\b(paid to|pay to|to|sent|debits?|withdrawals?|went out|paid out)\b", low
    ) and not re.search(r"\b(from|received?|credits?|deposits?|came in)\b", low)
    into = re.search(r"\b(from|received?|credits?|deposits?|came in)\b", low) and not re.search(
        r"\b(paid to|sent|debits?|withdrawals?|went out)\b", low
    )
    found = [
        t
        for _, t in rows
        if (not named or t.party_key in named)
        and (month is None or t.txn_date.month == month)
        and (amount is None or (t.amount_paise > amount if over else t.amount_paise < amount))
        and (not out or t.direction == "DR")
        and (not into or t.direction == "CR")
    ]
    if largest:
        found = sorted(found, key=lambda t: -t.amount_paise)[:5]
    came, went = (sum(t.amount_paise for t in found if t.direction == d) for d in ("CR", "DR"))
    about = [f"with {' and '.join(parties[k] for k in named[:3])}"] if named else []
    if month:
        about.append(
            "in "
            + next(
                k
                for k, v in MONTHS.items()
                if (v == month and len(k) > 3) or (k == "may" and month == 5)
            ).title()
        )
    if amount:
        about.append(("above " if over else "below ") + money(amount))
    where = " ".join(about) or "in the statement"
    if not found:
        return ToolAnswer(
            "payments", f"No such payment {where} in the applicant's bank statement.", ()
        )
    parts = [
        p
        for p in (
            f"{money(came)} came in" if came else "",
            f"{money(went)} went out" if went else "",
        )
        if p
    ]
    head = (
        f"The {len(found)} largest payments {where}"
        if largest
        else f"{len(found)} payment{'s' if len(found) > 1 else ''} {where}"
    )
    table = tuple(table_row(t) for t in found[:50])
    return ToolAnswer(
        "payments", f"{head}: {' and '.join(parts)}.", tuple(t.ev_id for t in found[:50]), table
    )


def returned(question: str, statements: Sequence[BankStatement]) -> ToolAnswer | None:
    """The dates of the returned cheques and mandates, as the Cash flow agent counts them."""
    if not re.search(r"\b(when|dates?|which (?:day|month)s?)\b", question, re.I) or not re.search(
        r"\b(bounc\w*|return(?:ed|s)?|dishonou?red)\b", question, re.I
    ):
        return None
    rows = {t.ev_id: t for s in statements if s.holder_role == "APPLICANT" for t in s.transactions}
    events = bounce_events(rows.values())
    if not events:
        return ToolAnswer(
            "returned", "No cheque or mandate was returned in the bank statement.", ()
        )
    days = ", ".join(f"{e.event_date.day} {e.event_date:%B %Y}" for e in events[:12])
    ev_ids = tuple(i for e in events for i in e.ev_ids)
    table = tuple(table_row(rows[i]) for i in ev_ids[:50])
    one = len(events) == 1
    return ToolAnswer(
        "returned",
        f"{len(events)} cheque{' or mandate was' if one else 's or mandates were'} returned in the whole statement: {days}.",
        ev_ids[:50],
        table,
    )


def table_row(t: Transaction) -> Mapping[str, Any]:
    return {
        "date": t.txn_date.isoformat(),
        "party": (t.counterparty_raw or "").title(),
        "text": t.narration,
        "way": "in" if t.direction == "CR" else "out",
        "paise": t.amount_paise,
        "ev_id": t.ev_id,
    }


def top_parties(question: str, statements: Sequence[BankStatement]) -> ToolAnswer | None:
    """Who paid the most, or who was paid the most: added up per party."""
    low = question.lower()
    if not re.search(
        r"\b(whom?|which (?:customer|buyer|supplier|company|party|payer)|top|largest|biggest|main)\b",
        low,
    ) or not re.search(
        r"\b(paid|pays?|payers?|customers?|buyers?|suppliers?|received?|pay|money)\b", low
    ):
        return None
    if re.search(
        r"\b(largest|biggest|top) (?:[0-9]+ )?(payments?|deposits?|transactions?|withdrawals?|credits?|debits?)\b",
        low,
    ):
        return None
    way = (
        "DR"
        if re.search(
            r"\b(suppliers?|paid (?:the most )?to|(?:do|does|did) (?:they|it|he|she|the business) pay|they paid|we paid|did (?:they|it|the business) pay|received? the most)\b",
            low,
        )
        else "CR"
    )
    total: dict[str, int] = {}
    label: dict[str, str] = {}
    ev: dict[str, list[str]] = {}
    everything = 0
    for s in statements:
        if s.holder_role != "APPLICANT":
            continue
        for t in s.transactions:
            if t.direction != way:
                continue
            everything += t.amount_paise
            if t.party_key:
                total[t.party_key] = total.get(t.party_key, 0) + t.amount_paise
                label.setdefault(t.party_key, (t.counterparty_raw or t.party_key).title())
                ev.setdefault(t.party_key, []).append(t.ev_id)
    if not total or not everything:
        return None
    best = sorted(total, key=lambda k: (-total[k], k))[:3]
    words = ", ".join(
        f"{label[k]} ({money(total[k])}, {total[k] * 100 // everything}%)" for k in best
    )
    return ToolAnswer(
        "payments",
        f"{'Money received from' if way == 'CR' else 'Money paid to'}, largest first: {words}. Names that are spelt differently are counted separately.",
        tuple(e for k in best for e in ev[k])[:50],
    )


Cover = tuple[int, str, bool]
"""(EMI in paise, the cover after the loan, does it reach the limit)"""


def _cover(
    free: int, debt: int, principal: int, rate: int, months: int, floor_text: str
) -> Cover | None:
    try:
        loan = EmiAmortReq(principal_paise=principal, rate_bps=rate, tenure_months=months)
        emi = registry.calc(loan)
        after = registry.dscr_proforma(
            DscrReq(
                profit_after_tax_paise=free - debt,
                depreciation_paise=0,
                finance_cost_paise=debt,
                principal_repayment_paise=0,
            ),
            loan,
        )
    except ValueError:
        return None
    if (
        emi.value_text is None
        or after.value_text is None
        or emi.status != "OK"
        or after.status != "OK"
    ):
        return None
    return int(emi.value_text), after.value_text, Decimal(after.value_text) >= Decimal(floor_text)


def _largest(cover: Callable[[int], Cover | None], cap_paise: int) -> int:
    """The largest whole Rs 10,000 whose cover stays at or above the limit, as a count of Rs 10,000."""
    low, high = 0, cap_paise // 10_000_00
    while low < high:
        mid = (low + high + 1) // 2
        r = cover(mid * 10_000_00)
        low, high = (mid, high) if r and r[2] else (low, mid - 1)
    return low


@dataclass(frozen=True, slots=True)
class SalesFall:
    """Falling sales. The main view: the costs fall with the sales, so the free cash falls by the same percent. The
    strict view: no cost falls at all, so every lost rupee of sales is missing. The truth lies between the two."""

    month_paise: int
    months: int
    lost_paise: int
    cover_text: str
    holds: bool
    holds_until_pct: int | None  # the last whole percent that still holds; None: not even today
    strict_until_pct: (
        int | None
    )  # the same, when no cost falls; None: the bank shows less sales than free cash


MAX_FALL_PCT = 50


@dataclass(frozen=True, slots=True)
class Plan:
    emi_paise: int
    cover_text: str
    fits_cover: bool
    fits_cap: bool
    offered_tenure: bool
    largest_paise: int
    rate_bps: int
    ev_ids: tuple[str, ...]
    sales: SalesFall | None  # None: the sales of a month are not known


def _monthly_sales(metrics: Sequence[Mapping[str, Any]]) -> tuple[int, int] | None:
    """The average month, and the full months it comes from. Money that Fraud took out does not
    count as sales."""
    found = {m["code"]: m for m in metrics}

    def value(code: str) -> int | None:
        m = found.get(code)
        usable = m is not None and m["status"] != "INCONCLUSIVE" and m["value_text"]
        return int(m["value_text"]) if m and usable else None

    average, months = value("AVG_MONTHLY_TURNOVER"), value("MONTHS_COVERED")
    if average is None or not months:
        return None
    if "TOTAL_INFLOW_ADJ" not in found:
        return average, months
    clean = value("TOTAL_INFLOW_ADJ")
    return None if clean is None else (min(average, clean // months), months)


def _sales_fall(
    cover: Callable[[int], Cover | None], free: int, sales: tuple[int, int], fall_pct: int
) -> SalesFall | None:
    """`cover`: the cover for another yearly free cash. The free cash that is left is rounded down to whole paise, as
    in the stress question of the Challenger."""

    def with_costs(pct: int) -> int:
        return free * (100 - pct) // 100

    def until(left: Callable[[int], int]) -> int | None:
        last = None
        for pct in range(MAX_FALL_PCT + 1):
            r = cover(left(pct))
            if r is None or not r[2]:
                break
            last = pct
        return last

    now = cover(with_costs(fall_pct))
    if now is None:
        return None
    shown = Decimal(now[1]).quantize(Decimal("0.01"), rounding=ROUND_FLOOR)
    year = sales[0] * 12
    strict = until(lambda pct: free - -(-year * pct // 100)) if year >= free else None
    return SalesFall(
        *sales, free - with_costs(fall_pct), str(shown), now[2], until(with_costs), strict
    )


def plan(
    review: Mapping[str, Any],
    amount_paise: int,
    months: int,
    *,
    rate_by_grade: Mapping[str, int],
    tenures: Sequence[int],
    floor_text: str,
    cap_paise: int,
    sales_fall_pct: int = 0,
) -> Plan | None:
    """The what-if slider: the same sums as `what_if`, as figures. None when the yearly cash is not known."""
    proposal = review.get("proposal")
    figures = {
        m["code"]: m
        for m in review.get("metrics", [])
        if m["code"] in ("CFADS_ANNUAL", "DEBT_SERVICE_ANNUAL") and m["status"] == "OK"
    }
    if not proposal or len(figures) < 2:
        return None
    free = int(figures["CFADS_ANNUAL"]["value_text"])
    debt = int(figures["DEBT_SERVICE_ANNUAL"]["value_text"])
    rate = rate_by_grade.get(proposal["risk_grade"], proposal["rate_bp"])

    def cover(principal: int) -> Cover | None:
        return _cover(free, debt, principal, rate, months, floor_text)

    done = cover(amount_paise)
    if done is None:
        return None
    shown = Decimal(done[1]).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
    sales = _monthly_sales(review.get("metrics", []))
    return Plan(
        emi_paise=done[0],
        cover_text=str(shown),
        fits_cover=done[2],
        fits_cap=amount_paise <= cap_paise,
        offered_tenure=months in tenures,
        largest_paise=_largest(cover, cap_paise) * 10_000_00,
        rate_bps=rate,
        ev_ids=tuple(dict.fromkeys(e for m in figures.values() for e in m["ev_ids"])),
        sales=None
        if sales is None
        else _sales_fall(
            lambda cash: _cover(cash, debt, amount_paise, rate, months, floor_text),
            free,
            sales,
            sales_fall_pct,
        ),
    )


MAX_RATE_CHANGE_BPS = 600
MAX_COST_RISE_PCT = 30


@dataclass(frozen=True, slots=True)
class StressSide:
    """One column of the stress test: the figures for the asked amount and months at one rate and one free cash."""

    rate_bps: int
    free_paise: int
    emi_paise: int
    cover_text: str
    fits_cover: bool
    largest_paise: int


@dataclass(frozen=True, slots=True)
class Stress:
    """Today and under stress, side by side. The rate change is on the new loan only. The costs are one year's sales
    in the bank less the yearly free cash; a cost rise takes its percent of them off the free cash, rounded up."""

    today: StressSide
    stressed: StressSide
    costs_paise: (
        int | None
    )  # None: the sales of a month are not known, so no cost rise could be applied
    extra_cost_paise: int
    fits_cap: bool
    ev_ids: tuple[str, ...]


def _side(
    free: int, debt: int, amount_paise: int, rate: int, months: int, floor_text: str, cap_paise: int
) -> StressSide | None:
    def cover(principal: int) -> Cover | None:
        return _cover(free, debt, principal, rate, months, floor_text)

    done = cover(amount_paise)
    if done is None:
        return None
    shown = Decimal(done[1]).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
    return StressSide(
        rate, free, done[0], str(shown), done[2], _largest(cover, cap_paise) * 10_000_00
    )


def stress(
    review: Mapping[str, Any],
    amount_paise: int,
    months: int,
    *,
    rate_by_grade: Mapping[str, int],
    floor_text: str,
    cap_paise: int,
    rate_change_bps: int = 0,
    cost_rise_pct: int = 0,
) -> Stress | None:
    """The stress test: the same sums as `plan`, once as today and once with a higher rate and higher costs. Integer
    paise throughout. None when the yearly cash is not known, as for `plan`. It changes nothing in the case."""
    if not 0 <= rate_change_bps <= MAX_RATE_CHANGE_BPS:
        raise ValueError(f"rate change {rate_change_bps} bps is outside 0..{MAX_RATE_CHANGE_BPS}")
    if not 0 <= cost_rise_pct <= MAX_COST_RISE_PCT:
        raise ValueError(f"cost rise {cost_rise_pct}% is outside 0..{MAX_COST_RISE_PCT}")
    proposal = review.get("proposal")
    figures = {
        m["code"]: m
        for m in review.get("metrics", [])
        if m["code"] in ("CFADS_ANNUAL", "DEBT_SERVICE_ANNUAL") and m["status"] == "OK"
    }
    if not proposal or len(figures) < 2:
        return None
    free = int(figures["CFADS_ANNUAL"]["value_text"])
    debt = int(figures["DEBT_SERVICE_ANNUAL"]["value_text"])
    rate = rate_by_grade.get(proposal["risk_grade"], proposal["rate_bp"])
    sales = _monthly_sales(review.get("metrics", []))
    costs = None if sales is None else max(0, sales[0] * 12 - free)
    extra = 0 if costs is None else -(-costs * cost_rise_pct // 100)
    today = _side(free, debt, amount_paise, rate, months, floor_text, cap_paise)
    stressed = _side(
        free - extra, debt, amount_paise, rate + rate_change_bps, months, floor_text, cap_paise
    )
    if today is None or stressed is None:
        return None
    sales_codes = ("AVG_MONTHLY_TURNOVER", "MONTHS_COVERED", "TOTAL_INFLOW_ADJ")
    used = [*figures.values()] + (
        [m for m in review.get("metrics", []) if m["code"] in sales_codes]
        if costs is not None and cost_rise_pct
        else []
    )
    return Stress(
        today=today,
        stressed=stressed,
        costs_paise=costs,
        extra_cost_paise=extra,
        fits_cap=amount_paise <= cap_paise,
        ev_ids=tuple(dict.fromkeys(e for m in used for e in m["ev_ids"])),
    )


def what_if(
    question: str,
    review: Mapping[str, Any],
    *,
    rate_by_grade: Mapping[str, int],
    tenures: Sequence[int],
    floor_text: str,
    cap_paise: int,
) -> ToolAnswer | None:
    proposal = review.get("proposal")
    if not _WHAT_IF.search(question) or not proposal:
        return None
    figures = {
        m["code"]: m
        for m in review["metrics"]
        if m["code"] in ("CFADS_ANNUAL", "DEBT_SERVICE_ANNUAL") and m["status"] == "OK"
    }
    if len(figures) < 2:
        return ToolAnswer(
            "what-if",
            "I can't work that out: the yearly free cash of the business is not known in this case.",
            (),
        )
    free, debt = (
        int(figures["CFADS_ANNUAL"]["value_text"]),
        int(figures["DEBT_SERVICE_ANNUAL"]["value_text"]),
    )
    months = proposal["tenure_months"]
    if t := _TENURE.search(question):
        months = int(t[1]) * (12 if t[2].lower().startswith("y") else 1)
    rate = rate_by_grade.get(proposal["risk_grade"], proposal["rate_bp"])

    def cover(principal: int) -> tuple[int, str, bool] | None:
        return _cover(free, debt, principal, rate, months, floor_text)

    ev = tuple(dict.fromkeys(e for m in figures.values() for e in m["ev_ids"]))
    failed = any(
        p["rule_kind"] == "HARD" and p["outcome"] != "PASS"
        for p in review.get("policy_results", [])
    )
    blocking = review.get("blocking") or {}
    blocked = (
        " The case stays blocked, whatever the amount is: a hard rule did not pass."
        if blocking.get("blocked") and failed
        else " The case stays blocked, whatever the amount is: an objection that nobody can answer away is open."
        if blocking.get("open_hard")
        else ""
    )
    if re.search(r"\b(maximum|max|how much|for how much)\b", question, re.I):
        low = _largest(cover, cap_paise)
        if low == 0:
            return ToolAnswer(
                "what-if", "No loan amount keeps the cover at or above the limit." + blocked, ev
            )
        r = cover(low * 10_000_00)
        assert r
        return ToolAnswer(
            "what-if",
            f"Over {months} months at {rate / 100:g}% a year, the largest loan that keeps the cover at {floor_text} or more is {money(low * 10_000_00)}, with an EMI of {money(r[0])}. The cover would be {Decimal(r[1]).quantize(Decimal('0.01'), rounding=ROUND_DOWN)}.{blocked}",
            ev,
        )
    amount = _amount(re.sub(_TENURE, " ", question)) or proposal["amount_paise"]
    r = cover(amount)
    if r is None:
        return ToolAnswer("what-if", "I can't work that out for this amount and time.", ())
    notes = []
    if months not in tenures:
        notes.append(
            f"{months} months is not a tenure our policy offers ({', '.join(map(str, tenures))})."
        )
    if amount > cap_paise:
        notes.append(f"It is above the policy limit of {money(cap_paise)}.")
    text = f"A loan of {money(amount)} over {months} months at {rate / 100:g}% a year has an EMI of {money(r[0])}. The free cash would cover the debt {Decimal(r[1]).quantize(Decimal('0.01'), rounding=ROUND_DOWN)} times; the limit is {floor_text}, so this {'fits' if r[2] else 'does not fit'}."
    return ToolAnswer("what-if", " ".join([text, *notes]) + blocked, ev)
