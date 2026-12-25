"""The first page an officer sees: what waits, what was found, and how the system is doing. Counts of stored results
only. Nothing here decides or estimates anything; a figure with no data behind it is left out, not shown as zero."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Final

from pydantic import Field, ValidationError

from saakshya.agents.cam_writer.words import objection_words
from saakshya.api.deps import Services
from saakshya.api.insight_view import nobody_can_approve
from saakshya.api.schemas import ApiModel, CaseStatus, Paise, ReviewPacket

MAX_CASES: Final = 200
RESULTS: Final = Path("docs/results/tricks.json")
"""Written by the measurement script. The page shows it as it is, with its date and its misses."""


class DeskCaseView(ApiModel):
    case_id: str
    name: str
    blocked: bool
    why: str
    amount_paise: Paise | None = None
    grade: str | None = None


class DeskCountView(ApiModel):
    code: str
    cases: int = Field(ge=0)


class TrickResultView(ApiModel):
    trick: str
    tried: int = Field(ge=1)
    right: int = Field(ge=0)


class MeasuredView(ApiModel):
    measured_on: str
    note: str
    tricks: list[TrickResultView]


class DeskView(ApiModel):
    waiting: list[DeskCaseView]
    cases: int
    decided: int
    asked_paise: Paise
    blocked_paise: Paise
    found: list[DeskCountView]
    agents: list[DeskCountView]
    measured: MeasuredView | None = None


def _measured() -> MeasuredView | None:
    try:
        return MeasuredView.model_validate(json.loads(RESULTS.read_text(encoding="utf-8")))
    except (OSError, ValueError, ValidationError):
        return None


def _changed(packet: ReviewPacket) -> bool:
    return any(
        objection_words(o.code, o.blocker_class) == "CHANGED_STATEMENT" for o in packet.objections
    )


def _why(packet: ReviewPacket) -> str:
    circle = next((f.money_circle for f in packet.findings if f.money_circle), None)
    if packet.blocking.blocked:
        if circle is not None:
            return "CIRCLE"
        hard = [
            r.rule_id
            for r in packet.policy_results
            if r.rule_kind == "HARD" and r.outcome != "PASS"
        ]
        if hard:
            return hard[0]
        return "STATEMENT" if packet.blocking.open_hard and _changed(packet) else "OBJECTIONS"
    return "OBJECTIONS" if packet.objections else "CLEAR"


def desk_view(services: Services) -> DeskView:
    items, total = services.list_cases(None, 0, MAX_CASES)
    waiting: list[DeskCaseView] = []
    found: Counter[str] = Counter()
    agents: Counter[str] = Counter()
    asked = blocked = 0
    for item in items:
        asked += item.requested_amount_paise or 0
        packet = services.get_review_packet(item.case_id)
        if packet is None:
            continue
        serious = {
            f.code
            for f in packet.findings
            if f.severity in ("HIGH", "CRITICAL") and f.agent != "policy"
        }
        found.update(serious)
        agents.update({f.agent for f in packet.findings if f.severity in ("HIGH", "CRITICAL")})
        agents.update({"challenger"} if packet.objections else set())
        stopped = nobody_can_approve(packet)
        if stopped:
            blocked += item.requested_amount_paise or 0
        if item.status is CaseStatus.AWAITING_APPROVAL:
            waiting.append(
                DeskCaseView(
                    case_id=item.case_id,
                    name=item.applicant_label or item.case_id,
                    blocked=stopped,
                    why=_why(packet),
                    amount_paise=item.requested_amount_paise,
                    grade=str(packet.proposal.risk_grade),
                )
            )
    decided = sum(
        i.status in (CaseStatus.APPROVED, CaseStatus.REJECTED, CaseStatus.SENT_BACK) for i in items
    )
    return DeskView(
        waiting=waiting,
        cases=total,
        decided=decided,
        asked_paise=asked,
        blocked_paise=blocked,
        found=[DeskCountView(code=c, cases=n) for c, n in found.most_common()],
        agents=[DeskCountView(code=c, cases=n) for c, n in agents.most_common()],
        measured=_measured(),
    )
