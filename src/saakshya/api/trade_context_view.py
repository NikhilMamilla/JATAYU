"""What the applicant's own bank rows show about each other party of a money circle, for the officer (night build S3).

Context only. It reads the stored findings and bank statements of the case's current run and writes nothing: no
finding, objection, grade or audit line changes, and no agent reads it. The circles are the CIRCULAR_TRADING findings
the screen already draws (`money_circle_view`, the same parties in the same order); the figures come from
`kernel.recon.trade_context`. Every figure carries the evidence ids of the rows it comes from.
"""

from __future__ import annotations

import sqlite3
from datetime import date
from typing import Final

from pydantic import Field

from saakshya.api.deps import Services
from saakshya.api.money_circle import money_circle_view
from saakshya.api.schemas import ApiModel, EvidenceId, Paise, UntrustedText
from saakshya.kernel.finance.numeric import FinanceInputError
from saakshya.kernel.recon.trade_context import Months, Payment, Side, trade_context
from saakshya.store.repos import bank_statements, cases, findings

NOTE: Final = "Context for the officer. It does not change any finding, objection or grade."


class TradeSideView(ApiModel):
    count: int = Field(ge=0)
    total_paise: Paise
    ev_ids: list[EvidenceId] = Field(description="The rows, in date order")


class TradePaymentView(ApiModel):
    amount_paise: Paise
    date: date
    ev_id: EvidenceId


class TradeMonthsView(ApiModel):
    months: list[str] = Field(description="Calendar months as YYYY-MM, in order")
    ev_ids: list[EvidenceId] = Field(description="The rows in those months, in date order")


class TradePartyView(ApiModel):
    """One other party of the circle, from the applicant's statements only. `label` is the party key read from
    documents: untrusted text, shown as plain text."""

    label: UntrustedText
    paid_out: TradeSideView = Field(description="Payments from the applicant to this party")
    paid_in: TradeSideView = Field(description="Payments from this party to the applicant")
    first: TradePaymentView | None = Field(description="Null when the party has no row")
    last: TradePaymentView | None
    months_any: TradeMonthsView = Field(description="Months with any payment either way")
    months_both: TradeMonthsView = Field(description="Months with payments both ways")
    smallest: TradePaymentView | None
    middle: TradePaymentView | None = Field(
        description="The lower middle payment in amount order: one real payment, never an average"
    )
    largest: TradePaymentView | None


class TradeCircleView(ApiModel):
    finding_id: str
    parties: list[TradePartyView]


class TradeContextView(ApiModel):
    case_id: str
    run_no: int | None = Field(description="Null when the case has no run yet")
    circles: list[TradeCircleView] = Field(
        description="One per money circle finding; empty when there is none"
    )
    note: str = NOTE


def _side(side: Side) -> TradeSideView:
    return TradeSideView(count=side.count, total_paise=side.total_paise, ev_ids=list(side.ev_ids))


def _pay(pay: Payment | None) -> TradePaymentView | None:
    if pay is None:
        return None
    return TradePaymentView(amount_paise=pay.amount_paise, date=pay.txn_date, ev_id=pay.ev_id)


def _months(months: Months) -> TradeMonthsView:
    return TradeMonthsView(months=list(months.labels), ev_ids=list(months.ev_ids))


def trade_context_view(conn: sqlite3.Connection, case_id: str) -> TradeContextView | None:
    """None for an unknown case. Reads only."""
    case = cases.get_case(conn, case_id)
    if case is None:
        return None
    run_no = case.current_run_no
    if run_no is None:
        return TradeContextView(case_id=case_id, run_no=None, circles=[])
    statements = bank_statements.list_bank_statements(conn, case_id, run_no)
    applicant = frozenset(s.account_holder_key for s in statements if s.holder_role == "APPLICANT")
    drawn = [
        (f.finding_id, view)
        for f in findings.list_findings(conn, case_id, run_no)
        if (view := money_circle_view(f, applicant)) is not None
    ]
    try:
        found = trade_context(statements, [[p.label for p in view.parties] for _, view in drawn])
    except FinanceInputError:  # the Fraud agent refuses the same statements, so it drew no circle
        found = tuple(() for _ in drawn)
    circles = [
        TradeCircleView(
            finding_id=finding_id,
            parties=[
                TradePartyView(
                    label=p.party_key,
                    paid_out=_side(p.paid_out),
                    paid_in=_side(p.paid_in),
                    first=_pay(p.first),
                    last=_pay(p.last),
                    months_any=_months(p.months_any),
                    months_both=_months(p.months_both),
                    smallest=_pay(p.smallest),
                    middle=_pay(p.middle),
                    largest=_pay(p.largest),
                )
                for p in parties
            ],
        )
        for (finding_id, _), parties in zip(drawn, found, strict=True)
    ]
    return TradeContextView(case_id=case_id, run_no=run_no, circles=circles)


def trade_context_for(services: Services, case_id: str) -> TradeContextView | None:
    """The store's view, or an empty one on services that hold no bank rows (the DEV ONLY stand-in)."""
    from saakshya.api.lifecycle_services import LifecycleServices

    if isinstance(services, LifecycleServices):
        return trade_context_view(services._conn(), case_id)
    if services.get_case(case_id) is None:
        return None
    return TradeContextView(case_id=case_id, run_no=None, circles=[])
