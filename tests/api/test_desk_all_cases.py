"""R1: the Desk totals and the stricter-limit counts read every case, not only the newest 200. The fake store below
returns one page per call, newest first, the way `services.list_cases` does."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as Obj
from typing import Any

import pytest

from saakshya.api.desk_view import desk_view
from saakshya.api.limits_view import limits_view
from saakshya.contracts.enums import CaseStatus

pytestmark = pytest.mark.unit
NOW = datetime(2026, 12, 31, 9, 0, tzinfo=UTC)
MANY = 201


def _packet(*, critical: bool = False, cover: str = "1.5") -> Any:
    finding = Obj(code="CIRCULAR_TRADING", severity="CRITICAL", agent="fraud", money_circle=None)
    return Obj(
        blocking=Obj(blocked=critical, open_hard=1 if critical else 0),
        policy_results=[
            Obj(rule_id="POL-DSCR-001", rule_kind="HARD", outcome="PASS", observed_text=cover)
        ],
        findings=[finding] if critical else [],
        objections=[],
        proposal=Obj(risk_grade="E" if critical else "A"),
    )


class _Store:
    """`rows` newest first. `arrives` is put at the top after the first page, as a case created while the Desk reads."""

    def __init__(
        self,
        rows: list[tuple[str, CaseStatus, Any]],
        arrives: tuple[str, CaseStatus, Any] | None = None,
    ):
        self.rows, self.arrives, self.calls = list(rows), arrives, 0

    def _item(self, n: int, row: tuple[str, CaseStatus, Any]) -> Any:
        case_id, status, packet = row
        return Obj(case_id=case_id, applicant_label=case_id, status=status, requested_amount_paise=100,
                   updated_at=NOW - timedelta(minutes=n), current_run_no=1 if packet else None)  # fmt: skip

    def list_cases(self, status: object, offset: int, limit: int) -> tuple[list[Any], int]:
        assert status is None
        if self.calls == 1 and self.arrives:
            self.rows.insert(0, self.arrives)
        self.calls += 1
        items = [self._item(n, r) for n, r in enumerate(self.rows)]
        return items[offset : offset + limit], len(items)

    def get_review_packet(self, case_id: str) -> Any:
        return next(r[2] for r in self.rows if r[0] == case_id)

    def get_workflow(self, case_id: str) -> Any:
        return Obj(documents=[])


def _decided(n: int) -> list[tuple[str, CaseStatus, Any]]:
    return [(f"CASE-{i:03}", CaseStatus.APPROVED, None) for i in range(n)]


def test_the_totals_count_all_201_cases() -> None:
    rows = [
        *_decided(MANY - 1),
        ("CASE-OLDEST", CaseStatus.AWAITING_APPROVAL, _packet(critical=True)),
    ]
    desk = desk_view(_Store(rows), NOW)  # type: ignore[arg-type]
    assert desk.cases == MANY
    assert desk.decided == MANY - 1
    assert desk.asked_paise == MANY * 100
    assert desk.blocked_paise == 100  # the oldest case, the 201st
    assert [(f.code, f.cases) for f in desk.found] == [("CIRCULAR_TRADING", 1)]


def test_the_oldest_waiting_case_is_not_dropped_and_the_list_says_how_many_wait() -> None:
    rows = [(f"CASE-{i:03}", CaseStatus.DRAFT, None) for i in range(MANY)]
    desk = desk_view(_Store(rows), NOW)  # type: ignore[arg-type]
    assert desk.waiting_total == MANY
    assert len(desk.waiting) == 200
    assert desk.waiting[0].case_id == f"CASE-{MANY - 1:03}"  # waited longest, so it comes first


def test_a_case_that_arrives_while_the_desk_reads_is_not_counted_twice() -> None:
    store = _Store(_decided(MANY), arrives=("CASE-NEW", CaseStatus.APPROVED, None))
    desk = desk_view(store, NOW)  # type: ignore[arg-type]
    assert store.calls == 2
    # The new case pushed the 200th down onto the second page: read twice, counted once. The new case itself is on
    # no later page; the next refresh of the Desk counts it.
    assert desk.decided == MANY
    assert desk.asked_paise == MANY * 100


def test_a_stricter_limit_counts_the_figures_of_all_201_cases() -> None:
    rows = [(f"CASE-{i:03}", CaseStatus.AWAITING_APPROVAL, _packet()) for i in range(MANY)]
    cover = next(r for r in limits_view(_Store(rows)).rules if r.rule_id == "POL-DSCR-001")  # type: ignore[arg-type]
    assert cover.cases == MANY
