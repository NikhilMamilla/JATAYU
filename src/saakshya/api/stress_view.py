"""The stress test for the officer (night build S6): a higher rate on the new loan and higher costs, beside today.

A sum on the side, like the what-if plan: it reads the review packet and the policy the worker runs with, and writes
nothing. The proposal, the decision, the findings and the grade never change. The figures come from
`assistant.tools.stress`, in integer paise. Only the two rules this sum can check are named: the cover rule
(`POL-DSCR-001`) and the amount cap (`POL-AMT-001`).
"""

from __future__ import annotations

from typing import Final

from pydantic import Field

from saakshya.api.engine_view import engine_view
from saakshya.api.insight_view import nobody_can_approve, policy_numbers
from saakshya.api.schemas import ApiModel, EvidenceId, Paise, ReviewPacket
from saakshya.assistant.tools import StressSide, stress

COVER_RULE: Final = "POL-DSCR-001"
CAP_RULE: Final = "POL-AMT-001"

NOTE: Final = "A sum on the side. It does not change the proposal, the decision or any finding."
RATE_ASSUMPTION: Final = (
    "The rate change is added to the rate for this grade and applies to the new loan only. "
    "The present loans keep what they cost today."
)
COST_ASSUMPTION: Final = (
    "Costs are taken as one year of sales seen in the bank, without suspicious money, less the yearly free cash. "
    "A cost rise takes that percent of these costs off the free cash. Sales, the present loans and the months "
    "stay as they are."
)
COST_UNKNOWN: Final = "The sales of an average month are not known, so the costs are not known and no cost rise was applied."


class StressSideView(ApiModel):
    rate_bps: int = Field(ge=0)
    free_paise: int = Field(description="The yearly free cash used; can be below zero")
    emi_paise: Paise
    cover_text: str
    fits_cover: bool
    largest_paise: Paise = Field(
        description="The largest loan for these months, in whole Rs 10,000"
    )


class StressRuleView(ApiModel):
    rule_id: str
    reason: str
    needed: str = Field(description="What the rule asks, as the policy writes it")
    fails_today: bool = Field(description="True: the rule fails already without any stress")


class StressView(ApiModel):
    amount_paise: Paise
    months: int
    rate_change_bps: int = Field(ge=0, le=600)
    cost_rise_pct: int = Field(ge=0, le=30)
    today: StressSideView
    stressed: StressSideView
    cover_needed: str
    costs_paise: Paise | None = Field(
        default=None, description="null: the sales are not known, so no cost rise was applied"
    )
    extra_cost_paise: Paise
    failing: list[StressRuleView] = Field(
        description="The rules this sum can check that would fail under stress"
    )
    blocked: bool = Field(description="A hard rule stopped the case, whatever the stress is")
    assumptions: list[str]
    note: str = NOTE
    ev_ids: list[EvidenceId]


def _side(side: StressSide) -> StressSideView:
    return StressSideView(
        rate_bps=side.rate_bps,
        free_paise=side.free_paise,
        emi_paise=side.emi_paise,
        cover_text=side.cover_text,
        fits_cover=side.fits_cover,
        largest_paise=side.largest_paise,
    )


def stress_view(
    packet: ReviewPacket,
    amount_paise: int,
    months: int,
    rate_change_bps: int = 0,
    cost_rise_pct: int = 0,
) -> StressView | None:
    """None when the yearly cash of the business is not known, as for the plan."""
    numbers = policy_numbers()
    done = stress(
        packet.model_dump(mode="json"),
        amount_paise,
        months,
        rate_by_grade=numbers["rate_by_grade"],
        floor_text=numbers["floor_text"],
        cap_paise=numbers["cap_paise"],
        rate_change_bps=rate_change_bps,
        cost_rise_pct=cost_rise_pct,
    )
    if done is None:
        return None
    rules = {r.rule_id: r for r in engine_view().rules}
    checks = (
        (COVER_RULE, done.stressed.fits_cover, done.today.fits_cover),
        (CAP_RULE, done.fits_cap, done.fits_cap),
    )
    failing = [
        StressRuleView(
            rule_id=rule_id,
            reason=rules[rule_id].reason if rule_id in rules else rule_id,
            needed=rules[rule_id].threshold_text if rule_id in rules else "",
            fails_today=not today_ok,
        )
        for rule_id, stressed_ok, today_ok in checks
        if not stressed_ok
    ]
    return StressView(
        amount_paise=amount_paise,
        months=months,
        rate_change_bps=rate_change_bps,
        cost_rise_pct=cost_rise_pct,
        today=_side(done.today),
        stressed=_side(done.stressed),
        cover_needed=numbers["floor_text"],
        costs_paise=done.costs_paise,
        extra_cost_paise=done.extra_cost_paise,
        failing=failing,
        blocked=nobody_can_approve(packet),
        assumptions=[
            RATE_ASSUMPTION,
            COST_ASSUMPTION if done.costs_paise is not None else COST_UNKNOWN,
        ],
        ev_ids=list(done.ev_ids),
    )
