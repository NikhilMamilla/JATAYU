"""The first page puts what is stuck first, then the quick ones, then the ones with questions, then the blocked ones."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as Obj
from typing import Any

import pytest

from saakshya.api.desk_view import desk_view, waited
from saakshya.assistant.cards import MANDATORY
from saakshya.contracts.enums import CaseStatus

pytestmark = pytest.mark.unit
NOW = datetime(2026, 12, 26, 9, 0, tzinfo=UTC)
PAPERS = list(MANDATORY)


def _packet(blocked: bool = False, hard: int = 0, objections: int = 0) -> Any:
    return Obj(
        blocking=Obj(blocked=blocked, open_hard=hard),
        policy_results=[],
        findings=[],
        objections=[Obj(code="CHK_NEAR_LIMIT", blocker_class="OVERRIDABLE")] * objections,
        proposal=Obj(risk_grade="A"),
    )


READY = _packet()
ANSWERS = _packet(blocked=True, objections=1)
BLOCKED = _packet(blocked=True, hard=1, objections=1)


class _Cases:
    def __init__(self, *rows: tuple[str, CaseStatus, int, Any, list[str]]) -> None:
        self.rows = {r[0]: r for r in rows}

    def list_cases(self, *_: object) -> tuple[list[Any], int]:
        items = [
            Obj(case_id=i, applicant_label=i, status=s, requested_amount_paise=100, updated_at=NOW - timedelta(minutes=m),
                current_run_no=1 if packet else None)
            for i, s, m, packet, _ in self.rows.values()
        ]  # fmt: skip
        return items, len(items)

    def get_review_packet(self, case_id: str) -> Any:
        assert self.rows[case_id][3], "a case with no run has no packet to read"
        return self.rows[case_id][3]

    def get_workflow(self, case_id: str) -> Any:
        return Obj(documents=[Obj(doc_type=d) for d in self.rows[case_id][4]])


def _desk(*rows: tuple[str, CaseStatus, int, Any, list[str]]) -> Any:
    return desk_view(_Cases(*rows), NOW)  # type: ignore[arg-type]


S = CaseStatus


def test_one_case_of_every_kind_stands_in_the_order_of_what_is_urgent() -> None:
    desk = _desk(
        ("blocked", S.AWAITING_APPROVAL, 9000, BLOCKED, PAPERS),
        ("no-loan", S.AWAITING_APPROVAL, 20, None, PAPERS),
        ("answers", S.AWAITING_APPROVAL, 50, ANSWERS, PAPERS),
        ("ready-new", S.AWAITING_APPROVAL, 5, READY, PAPERS),
        ("ready-old", S.AWAITING_APPROVAL, 3000, READY, PAPERS),
        ("failed", S.AGENT_FAILED, 10, None, PAPERS),
        ("interrupted", S.INTERRUPTED, 11, None, PAPERS),
        ("missing", S.NEEDS_DOCS, 30, None, [d for d in PAPERS if d != "BANK_STATEMENT"]),
        ("no-start", S.UPLOADED, 1, None, PAPERS),
        ("running", S.RUNNING, 1, None, PAPERS),
        ("queued", S.QUEUED, 1, None, PAPERS),
        ("approved", S.APPROVED, 1, READY, PAPERS),
        ("rejected", S.REJECTED, 1, BLOCKED, PAPERS),
        ("sent-back", S.SENT_BACK, 1, BLOCKED, PAPERS),
    )
    assert [(c.group, c.case_id, c.why) for c in desk.waiting] == [
        ("STUCK", "missing", "MISSING"),
        ("STUCK", "interrupted", "STOPPED"),
        ("STUCK", "failed", "STOPPED"),
        ("STUCK", "no-start", "NOT_STARTED"),
        ("READY", "ready-old", "CLEAR"),
        ("READY", "ready-new", "CLEAR"),
        ("ANSWERS", "answers", "OBJECTIONS"),
        ("BLOCKED", "blocked", "OBJECTIONS"),
        ("BLOCKED", "no-loan", "NO_LOAN"),
    ]
    assert desk.waiting[0].missing == ["BANK_STATEMENT"]
    assert desk.waiting[0].waited == "waiting for 30 minutes"
    assert desk.waiting[4].waited == "waiting for 2 days"


def test_a_case_with_every_objection_answered_is_ready_and_says_so() -> None:
    (line,) = _desk(("a", S.AWAITING_APPROVAL, 1, _packet(objections=1), PAPERS)).waiting
    assert (line.group, line.why) == ("READY", "ANSWERED")


def test_an_analysis_that_is_still_running_needs_nobody() -> None:
    assert _desk(("r", S.RUNNING, 500, None, PAPERS)).waiting == []


@pytest.mark.parametrize(
    ("minutes", "words"),
    [
        (-3, "just now"), (0, "just now"), (1, "waiting for 1 minute"), (59, "waiting for 59 minutes"),
        (60, "waiting for 1 hour"), (150, "waiting for 2 hours"), (1440, "waiting for 1 day"), (4000, "waiting for 2 days"),
    ],
)  # fmt: skip
def test_how_long_it_waited_in_words(minutes: int, words: str) -> None:
    assert waited(NOW - timedelta(minutes=minutes), NOW) == words
