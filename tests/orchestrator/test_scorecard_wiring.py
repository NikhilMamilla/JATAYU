"""W2-NK-03b: the scorecard is loaded once at worker start and pinned to `SCORECARD_V1_HASH`; a
missing, invalid or changed file refuses to start before any write."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from synthetic.scenarios import build_scenario_a
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle

from saakshya.agents.credit_risk.agent import SCORECARD_V1_HASH
from saakshya.kernel.scoring import ScorecardHashMismatch, ScorecardInvalid
from saakshya.orchestrator import lifecycle as orch_lifecycle
from saakshya.orchestrator import scorecard_wiring
from saakshya.store import lifecycle
from saakshya.store.repos import cases

pytestmark = pytest.mark.unit


def test_the_real_scorecard_loads_and_hashes_to_the_pinned_constant() -> None:
    active = scorecard_wiring.load_scorecard()
    assert active.loaded.hash == SCORECARD_V1_HASH
    assert active.text.strip()


def test_a_changed_threshold_is_refused(tmp_path: Path) -> None:
    text = scorecard_wiring.SCORECARD_PATH.read_text(encoding="utf-8")
    assert "min_scored_weight_pct: 70" in text
    changed = tmp_path / "scorecard.yaml"
    changed.write_text(text.replace("min_scored_weight_pct: 70", "min_scored_weight_pct: 80"))
    with pytest.raises(ScorecardHashMismatch):
        scorecard_wiring.load_scorecard(changed)


def test_comments_and_whitespace_do_not_change_the_pinned_hash(tmp_path: Path) -> None:
    text = scorecard_wiring.SCORECARD_PATH.read_text(encoding="utf-8")
    same = tmp_path / "scorecard.yaml"
    same.write_text("# a new comment\n" + text)
    assert scorecard_wiring.load_scorecard(same).loaded.hash == SCORECARD_V1_HASH


def test_an_invalid_or_missing_file_is_refused(tmp_path: Path) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_text("factors: [unclosed", encoding="utf-8")
    with pytest.raises(ScorecardInvalid):
        scorecard_wiring.load_scorecard(bad)
    with pytest.raises(ScorecardInvalid):
        scorecard_wiring.load_scorecard(tmp_path / "missing.yaml")


def test_start_and_run_with_a_changed_scorecard_refuses_before_any_write(
    conn: sqlite3.Connection, clock: FakeClock, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = scorecard_wiring.SCORECARD_PATH.read_text(encoding="utf-8")
    changed = tmp_path / "scorecard.yaml"
    changed.write_text(text.replace("min_scored_weight_pct: 70", "min_scored_weight_pct: 80"))
    monkeypatch.setattr(scorecard_wiring, "SCORECARD_PATH", changed)
    case = lifecycle.create_case(
        conn, clock, applicant_name="Bad Scorecard Co", created_by="user-1", request_id="req-1"
    )
    before = conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
    with pytest.raises(ScorecardHashMismatch):
        orch_lifecycle.start_and_run(conn, clock, case.case_id, request_id="req-2")
    assert cases.latest_run_no(conn, case.case_id) is None
    assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0] == before


def test_start_and_run_with_the_real_scorecard_still_reaches_the_gate(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case_id = seed_case_from_bundle(conn, clock, build_scenario_a(1)[0])
    state = orch_lifecycle.start_and_run(conn, clock, case_id, request_id="req-1")
    assert state.status.value == "AWAITING_APPROVAL"
