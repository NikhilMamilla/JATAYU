"""What would make this a yes, for the officer: the stored results of one case, put through `assistant.way`."""

from __future__ import annotations

from pydantic import Field

from saakshya.api.deps import Services
from saakshya.api.insight_view import policy_numbers
from saakshya.api.schemas import ApiModel, UntrustedText
from saakshya.assistant.way import Kind, Verdict, Who, way_to_yes
from saakshya.orchestrator.scorecard_wiring import load_scorecard


class WayStepView(ApiModel):
    kind: Kind
    text: UntrustedText
    todo: str
    who: Who = Field(description="Who has to act")
    ev_ids: list[str]


class WayView(ApiModel):
    """A calculation, not a promise. Never for a letter, a printed memo or the analyst."""

    verdict: Verdict
    headline: str
    steps: list[WayStepView]
    then: str | None = Field(description="The grade and the loan once the papers are settled")
    moved: list[UntrustedText] = Field(description="What moved the grade")


UNREAD = frozenset({"FAILED", "REJECTED", "NEEDS_PASSWORD"})
"""A paper in one of these was sent but not read (a status of None, for prepared demo data, counts as read)."""


def _counts(doc_type: str, holder_role: str | None) -> bool:
    """A bank statement is the applicant's paper only when it is the applicant's account: the analysis needs that one,
    so a related company's or a promoter's statement does not stand in for it. A role not known counts, as before."""
    return doc_type != "BANK_STATEMENT" or holder_role in (None, "APPLICANT")


def way_view(services: Services, case_id: str) -> WayView | None:
    case, work = services.get_case(case_id), services.get_workflow(case_id)
    if case is None or work is None:
        return None
    packet = services.get_review_packet(case_id)
    papers = {
        (d.doc_type, d.read_status)
        for d in work.documents
        if d.doc_type is not None and _counts(d.doc_type, d.holder_role)
    }
    kinds = {kind for kind, _ in papers}
    read = {kind for kind, status in papers if status not in UNREAD}
    way = way_to_yes(
        case.model_dump(mode="json"),
        kinds,
        packet.model_dump(mode="json") if packet else None,
        work.risk.model_dump(mode="json") if work.risk else None,
        load_scorecard().loaded,
        policy_numbers(),
        unread=kinds - read,
    )
    return WayView(
        verdict=way.verdict,
        headline=way.headline,
        steps=[
            WayStepView(kind=s.kind, text=s.text, todo=s.todo, who=s.who, ev_ids=list(s.ev_ids))
            for s in way.steps
        ],
        then=way.then,
        moved=list(way.moved),
    )
