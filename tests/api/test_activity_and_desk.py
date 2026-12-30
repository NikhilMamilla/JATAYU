"""The log and the desk copy what is stored: nothing is made up, and a case without a run is empty."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from saakshya.api import desk_view as desk_module
from saakshya.api.activity_view import activity_view
from saakshya.api.desk_view import desk_view
from saakshya.contracts.case import CaseRecord
from saakshya.store import db
from saakshya.store.repos import activity

AT = datetime(2026, 12, 24, 9, 0, tzinfo=UTC)


def test_rows_of_one_kind_become_one_line_and_findings_stay_apart(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    conn = db.connect_and_migrate(str(tmp_path / "x.db"))
    rows = [
        activity.Written("2026-12-24T09:00:01+00:00", "cash_flow", "FIGURE", "ABB", ""),
        activity.Written("2026-12-24T09:00:01+00:00", "cash_flow", "FIGURE", "DSCR", ""),
        activity.Written(
            "2026-12-24T09:00:02+00:00", "fraud", "FINDING", "CIRCULAR_TRADING", "CRITICAL"
        ),
        activity.Written("2026-12-24T09:00:02+00:00", "fraud", "FINDING", "ROUND_TRIPPING", "HIGH"),
    ]
    monkeypatch.setattr(activity, "list_written", lambda *a: rows)
    monkeypatch.setattr(
        activity, "run_times", lambda *a: ("2026-12-24T09:00:00+00:00", "2026-12-24T09:00:03+00:00")
    )
    record = CaseRecord.model_construct(
        case_id="CASE-X", status="AWAITING_APPROVAL", current_run_no=1
    )
    view = activity_view(conn, record)
    assert [(x.agent, x.kind, x.count, x.after_ms) for x in view.lines] == [
        ("cash_flow", "FIGURE", 2, 1000), ("fraud", "FINDING", 1, 2000), ("fraud", "FINDING", 1, 2000),
    ]  # fmt: skip
    assert view.lines[1].text == "Money that went in a circle (critical)" and view.total_ms == 3000
    assert [x.codes for x in view.lines] == [
        ["ABB", "DSCR"],
        ["CIRCULAR_TRADING"],
        ["ROUND_TRIPPING"],
    ]


def test_a_case_with_no_run_has_an_empty_log(tmp_path: Path) -> None:
    conn = db.connect_and_migrate(str(tmp_path / "x.db"))
    record = CaseRecord.model_construct(case_id="CASE-X", status="DRAFT", current_run_no=None)
    assert activity_view(conn, record).lines == []


class _NoCases:
    def list_cases(self, *a: object) -> tuple[list[object], int]:
        return [], 0


def test_the_desk_shows_no_measurement_when_the_file_is_missing_or_broken(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(desk_module, "RESULTS", tmp_path / "none.json")
    assert desk_view(_NoCases(), AT).measured is None  # type: ignore[arg-type]
    broken = tmp_path / "broken.json"
    broken.write_text("{", encoding="utf-8")
    monkeypatch.setattr(desk_module, "RESULTS", broken)
    assert desk_view(_NoCases(), AT).measured is None  # type: ignore[arg-type]


def test_every_finding_and_objection_code_has_words_for_the_log() -> None:
    from saakshya.agents.cam_writer.words import FINDINGS, OBJECTIONS
    from saakshya.api.activity_view import MORE_OBJECTIONS, MORE_WORDS
    from saakshya.contracts.codes import FINDING_CODES, OBJECTION_CODES

    assert set(FINDING_CODES) <= FINDINGS.keys() | MORE_WORDS.keys()
    assert set(OBJECTION_CODES) <= OBJECTIONS.keys() | MORE_OBJECTIONS.keys()
