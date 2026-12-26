"""What the officer's helpers answer with. Built only from stored results and the loaded policy; nothing is saved."""

from __future__ import annotations

import re
from collections.abc import Collection, Sequence
from typing import Any, Literal

from pydantic import Field

from saakshya.api.engine_view import engine_view
from saakshya.api.links_view import LinkView
from saakshya.api.reuse_view import ReuseView
from saakshya.api.schemas import (
    ApiModel,
    CaseDecisionView,
    CaseSummary,
    Paise,
    ReviewPacket,
    UntrustedText,
)
from saakshya.assistant.brief import Brief
from saakshya.assistant.cards import MANDATORY, plain
from saakshya.assistant.desk import CaseRow
from saakshya.assistant.letters.en import PAPERS
from saakshya.assistant.tools import plan
from saakshya.contracts.enums import CaseStatus
from saakshya.store.chain_trial import ChainTrial

_NUMBER = re.compile(r"[0-9]+(?:\.[0-9]+)?")


PageKey = Literal["desk", "cases", "new", "case", "steps", "upload", "sanctions", "audit", "try", "engine", "compare", "log"]  # fmt: skip


class HelperBody(ApiModel):
    question: str = Field(min_length=2, max_length=400)
    case_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9-]{1,64}$")
    page: PageKey | None = Field(default=None, description="The page it was asked on")


class HelperLineView(ApiModel):
    text: UntrustedText
    link: str | None = None


class HelperView(ApiModel):
    how: Literal["CASES", "POLICY", "HELP", "CASE", "MODEL", "NOT_FOUND", "REFUSED", "ONLINE", "STAYS"] = Field(description="ONLINE: a general answer from an online model. STAYS: about a customer, so it was not sent")  # fmt: skip
    lines: list[HelperLineView]
    case_id: str | None = None
    dropped: int = 0
    wider: Literal["", "NOT_SET_UP", "OFF", "LIMIT", "NO_ANSWER"] = Field(
        default="", description="Why there is no online answer. Only with NOT_FOUND"
    )


class GuideSwitchBody(ApiModel):
    on: bool


class GuideSwitchView(ApiModel):
    set_up: bool = Field(description="An online model is in the settings file")
    on: bool = Field(description="The admin allows it")


class AskOwnerView(ApiModel):
    question: str
    why: UntrustedText
    ev_ids: list[str]


class BriefView(ApiModel):
    asks: list[AskOwnerView]
    papers: list[str]
    links: list[LinkView]
    reuse: list[ReuseView] = Field(
        description="Other cases that used this case's bank statement. A warning only: no grade changes, nothing blocks"
    )


class SalesFallView(ApiModel):
    """The costs fall with the sales, so the free cash falls by the same percent. `strict_until_pct`: no cost falls."""

    pct: int
    month_paise: Paise = Field(description="Average sales of a month, without suspicious money")
    months: int = Field(description="The full months that the average comes from")
    lost_paise: Paise = Field(description="The free cash that is missing in a year")
    cover_text: str
    holds: bool
    holds_until_pct: int | None = Field(
        default=None, description="The last whole percent that still holds; null: not even today"
    )
    strict_until_pct: int | None = Field(
        default=None, description="The same, when no cost falls at all"
    )


class PlanView(ApiModel):
    amount_paise: Paise
    months: int
    rate_bps: int
    emi_paise: Paise
    cover_text: str
    cover_needed: str
    fits_cover: bool
    fits_cap: bool
    offered_tenure: bool
    largest_paise: Paise = Field(
        description="The largest loan for these months, in whole Rs 10,000"
    )
    blocked: bool = Field(description="A hard rule stopped the case, whatever the amount is")
    tenures_months: list[int]
    cap_paise: Paise
    ev_ids: list[str]
    sales: SalesFallView | None = Field(
        default=None, description="null: the sales of an average month are not known"
    )


class ChainTrialView(ApiModel):
    events: int
    changed_seq: int
    action: str
    before: str | None
    after: str
    found_at: int | None
    found_at_with_new_code: int | None


class IdentifiedView(ApiModel):
    doc_type: str
    sure: bool
    points: int = Field(ge=0, le=100)
    next_best: str | None = None
    next_points: int = Field(default=0, ge=0, le=100)
    pages: int | None = None
    name: UntrustedText | None = None
    period: list[str] | None = None
    ifsc: str | None = None
    warnings: list[str]
    error_code: str | None = None


def policy_numbers() -> dict[str, Any]:
    """The figures the what-if sums need, from the policy the worker runs with."""
    engine = engine_view()
    text = {r.rule_id: r.threshold_text.split()[-1] for r in engine.rules}
    return {
        "rate_by_grade": engine.rate_bps_by_grade,
        "tenures": engine.tenures_months,
        "floor_text": text.get("POL-DSCR-001", "1.25"),
        "cap_paise": int(text.get("POL-AMT-001", "500000000")),
    }


def nobody_can_approve(packet: ReviewPacket) -> bool:
    """A hard rule did not pass, or an objection is open that nobody can answer away."""
    return packet.blocking.open_hard > 0 or any(
        r.rule_kind == "HARD" and r.outcome != "PASS" for r in packet.policy_results
    )


def plan_view(
    packet: ReviewPacket, amount_paise: int, months: int, sales_fall_pct: int = 0
) -> PlanView | None:
    numbers = policy_numbers()
    done = plan(
        packet.model_dump(mode="json"),
        amount_paise,
        months,
        sales_fall_pct=sales_fall_pct,
        **numbers,
    )
    if done is None:
        return None
    return PlanView(
        amount_paise=amount_paise,
        months=months,
        rate_bps=done.rate_bps,
        emi_paise=done.emi_paise,
        cover_text=done.cover_text,
        cover_needed=numbers["floor_text"],
        fits_cover=done.fits_cover,
        fits_cap=done.fits_cap,
        offered_tenure=done.offered_tenure,
        largest_paise=done.largest_paise,
        blocked=nobody_can_approve(packet),
        tenures_months=list(numbers["tenures"]),
        cap_paise=numbers["cap_paise"],
        ev_ids=list(done.ev_ids),
        sales=None
        if done.sales is None
        else SalesFallView(
            pct=sales_fall_pct,
            month_paise=done.sales.month_paise,
            months=done.sales.months,
            lost_paise=done.sales.lost_paise,
            cover_text=done.sales.cover_text,
            holds=done.sales.holds,
            holds_until_pct=done.sales.holds_until_pct,
            strict_until_pct=done.sales.strict_until_pct,
        ),
    )


def _stored(packet: ReviewPacket, code: str) -> str | None:
    return next((m.value_text for m in packet.metrics if m.code == code and m.value_text), None)


def _gst_gap(packet: ReviewPacket) -> tuple[int, str]:
    """The widest gap between bank and GST: its size, and the finding in everyday words."""
    found = [
        (int(m[1]), plain(f.text))
        for f in packet.findings
        if f.code == "GST_BANK_MISMATCH" and (m := re.search(r"(\d+) bp apart", f.text))
    ]
    return max(found, default=(0, ""))


def case_row(
    case: CaseSummary,
    packet: ReviewPacket | None,
    decision: CaseDecisionView | None = None,
    papers: Collection[str] = (),
    run_ms: int = 0,
) -> CaseRow:
    """`papers`: the kinds of documents the case holds. `decision`: the last one, when it still stands."""
    if packet is None:
        waits = case.status in (CaseStatus.DRAFT, CaseStatus.UPLOADED, CaseStatus.NEEDS_DOCS)
        missing = tuple(d for d in MANDATORY if d not in papers) if waits else ()
        return CaseRow(case.case_id, case.applicant_label or case.case_id, case.status.value, case.requested_amount_paise, missing=missing, run_ms=run_ms)  # fmt: skip
    return CaseRow(
        case_id=case.case_id,
        name=case.applicant_label or case.case_id,
        status=case.status.value,
        amount_paise=case.requested_amount_paise,
        blocked=nobody_can_approve(packet),
        grade=str(packet.proposal.risk_grade),
        points=None,
        findings=tuple(
            f.code
            for f in packet.findings
            if f.severity in ("MEDIUM", "HIGH", "CRITICAL") and f.agent != "policy"
        ),
        serious=any(
            f.severity in ("HIGH", "CRITICAL") and f.agent != "policy" for f in packet.findings
        ),
        to_answer=packet.blocking.blocked,
        cover=_stored(packet, "DSCR_PROFORMA"),
        bounces=int(_stored(packet, "BOUNCE_COUNT") or 0),
        reason=decision.reason_text if decision is not None else "",
        decided_by=(decision.decided_by_name or "") if decision is not None else "",
        decided_at=decision.decided_at if decision is not None else None,
        figures={
            r.rule_id: r.observed_text
            for r in packet.policy_results
            if _NUMBER.fullmatch(r.observed_text)
        },
        failed=frozenset(r.rule_id for r in packet.policy_results if r.outcome == "FAIL"),
        gst_gap=_gst_gap(packet),
        circle=tuple(
            p.label
            for f in packet.findings
            if f.money_circle
            for p in f.money_circle.parties
            if not p.is_applicant
        ),
        run_ms=run_ms,
    )


def brief_view(
    brief: Brief, links: Sequence[LinkView], reuse: Sequence[ReuseView] = ()
) -> BriefView:
    return BriefView(
        asks=[
            AskOwnerView(question=a.question, why=a.why, ev_ids=list(a.ev_ids)) for a in brief.asks
        ],
        papers=[PAPERS[p] for p in brief.papers],
        links=list(links),
        reuse=list(reuse),
    )


def trial_view(done: ChainTrial) -> ChainTrialView:
    return ChainTrialView(
        events=done.events,
        changed_seq=done.changed_seq,
        action=done.action,
        before=done.before,
        after=done.after,
        found_at=done.found_at,
        found_at_with_new_code=done.found_at_with_new_code,
    )
