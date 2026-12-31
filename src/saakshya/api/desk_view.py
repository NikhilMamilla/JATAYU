"""The first page an officer sees: what waits, what was found, and how the system is doing. Counts of stored results
only. Nothing here decides or estimates anything; a figure with no data behind it is left out, not shown as zero."""

from __future__ import annotations

import json
import threading
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Final, Literal

from pydantic import Field, ValidationError

from saakshya.agents.cam_writer.words import objection_words
from saakshya.api.deps import Services
from saakshya.api.insight_view import nobody_can_approve
from saakshya.api.schemas import ApiModel, CaseStatus, CaseSummary, Paise, ReviewPacket
from saakshya.assistant.cards import MANDATORY
from saakshya.assistant.desk import DeskLine

PAGE: Final = 200
"""Cases read per store call. The totals read page after page until every case is in."""
MAX_WAITING: Final = 200
"""Lines of the waiting list sent to the page, the most urgent first. `waiting_total` says how many wait in all."""
_ONE_AT_A_TIME: Final = threading.Lock()
"""The Desk makes hundreds of small reads. Ten at once were 20 times slower than ten in a row (docs/results/load_test.md)."""
RESULTS: Final = Path("docs/results/tricks.json")
"""Written by the measurement script. The page shows it as it is, with its date and its misses."""


Group = Literal["STUCK", "READY", "ANSWERS", "BLOCKED"]
ORDER: Final[tuple[Group, ...]] = ("STUCK", "READY", "ANSWERS", "BLOCKED")
"""What an officer should look at first."""
_STOPPED: Final = (CaseStatus.AGENT_FAILED, CaseStatus.INTERRUPTED)
_BEFORE: Final = (CaseStatus.DRAFT, CaseStatus.UPLOADED, CaseStatus.NEEDS_DOCS)


class DeskCaseView(ApiModel):
    case_id: str
    name: str
    group: Group
    blocked: bool
    why: str
    missing: list[str] = Field(default=[], description="Kinds of papers that are not there yet")
    waited: str = Field(description='In words, for example "waiting for 2 days"')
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
    waiting: list[DeskCaseView] = Field(description="The most urgent cases that wait, at most 200")
    waiting_total: int = Field(ge=0, description="How many cases wait in all")
    cases: int
    decided: int
    asked_paise: Paise
    blocked_paise: Paise
    found: list[DeskCountView]
    agents: list[DeskCountView]
    measured: MeasuredView | None = None


def every_case(services: Services) -> list[CaseSummary]:
    """Every case, newest first, read page by page. A case created while this reads moves the others down by one,
    so the same case can come back on the next page: it is kept once."""
    seen: dict[str, CaseSummary] = {}
    offset = 0
    while True:
        page, total = services.list_cases(None, offset, PAGE)
        for item in page:
            seen.setdefault(item.case_id, item)
        offset += len(page)
        if not page or offset >= total:
            return list(seen.values())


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
    return "ANSWERED" if packet.objections else "CLEAR"


def waited(since: datetime, now: datetime) -> str:
    """The one place for these words. A clock that runs behind gives "just now", never a minus."""
    minutes = int((now - since).total_seconds() // 60)
    if minutes < 1:
        return "just now"
    n, unit = next((minutes // size, u) for size, u in ((1440, "day"), (60, "hour"), (1, "minute")) if minutes >= size)  # fmt: skip
    return f"waiting for {n} {unit}{'' if n == 1 else 's'}"


def _waiting(
    services: Services, item: CaseSummary, packet: ReviewPacket | None, now: datetime
) -> DeskCaseView | None:
    """The line of a case that can't go on without a person, or `None`."""
    missing: list[str] = []
    group: Group
    if item.status in _STOPPED:
        group, why = "STUCK", "STOPPED"
    elif item.status in _BEFORE:
        work = services.get_workflow(item.case_id)
        here = {d.doc_type for d in work.documents} if work else set()
        missing = [d for d in MANDATORY if d not in here]
        group, why = "STUCK", "MISSING" if missing else "NOT_STARTED"
    elif item.status is not CaseStatus.AWAITING_APPROVAL:
        return None
    elif packet is None:  # the agents left no loan, so there is nothing to approve
        group, why = "BLOCKED", "NO_LOAN"
    else:
        why = _why(packet)
        group = (
            "BLOCKED" if nobody_can_approve(packet)
            else "ANSWERS" if packet.blocking.blocked
            else "READY"
        )  # fmt: skip
    return DeskCaseView(
        case_id=item.case_id,
        name=item.applicant_label or item.case_id,
        group=group,
        blocked=group == "BLOCKED",
        why=why,
        missing=missing,
        waited=waited(item.updated_at, now),
        amount_paise=item.requested_amount_paise,
        grade=str(packet.proposal.risk_grade) if packet else None,
    )


def call_first(services: Services, now: datetime) -> DeskLine | None:
    """The first line of the Desk in words, for the question whom to call first."""
    waiting = desk_view(services, now).waiting
    if not waiting:
        return None
    c = waiting[0]
    n = len(c.missing)
    state = {
        "STOPPED": "the analysis stopped",
        "MISSING": f"{n} paper{' is' if n == 1 else 's are'} missing",
        "NOT_STARTED": "all papers are in, but the analysis has not started",
    }.get(c.why) or {
        "READY": "ready for a decision",
        "ANSWERS": "an objection needs an answer first",
    }.get(c.group, "nobody can approve it as it is")
    return DeskLine(f"Call {c.name} first. It is the first line of your Desk: {state}, {c.waited}.", f"/cases/{c.case_id}")  # fmt: skip


def desk_view(services: Services, now: datetime) -> DeskView:
    with _ONE_AT_A_TIME:
        return _desk_view(services, now)


def _desk_view(services: Services, now: datetime) -> DeskView:
    items = every_case(services)
    waiting: list[tuple[int, datetime, DeskCaseView]] = []
    found: Counter[str] = Counter()
    agents: Counter[str] = Counter()
    asked = blocked = 0
    for item in items:
        asked += item.requested_amount_paise or 0
        # A case with no run can't have a packet, so there is nothing to read.
        packet = services.get_review_packet(item.case_id) if item.current_run_no else None
        line = _waiting(services, item, packet, now)
        if line is not None:
            waiting.append((ORDER.index(line.group), item.updated_at, line))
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
        if nobody_can_approve(packet):
            blocked += item.requested_amount_paise or 0
    decided = sum(
        i.status in (CaseStatus.APPROVED, CaseStatus.REJECTED, CaseStatus.SENT_BACK) for i in items
    )
    return DeskView(
        waiting=[w[2] for w in sorted(waiting, key=lambda w: w[:2])][:MAX_WAITING],
        waiting_total=len(waiting),
        cases=len(items),
        decided=decided,
        asked_paise=asked,
        blocked_paise=blocked,
        found=[DeskCountView(code=c, cases=n) for c, n in found.most_common()],
        agents=[DeskCountView(code=c, cases=n) for c, n in agents.most_common()],
        measured=_measured(),
    )
