"""W2-NK-12 part 1: the worker's start-up gate. An invalid policy bundle, an unreadable or invalid
scorecard, or a scorecard that does not hash to the pinned one refuses to start, before any job is
claimed and before any store write. The pinned hash is passed in: no test pins a literal hash."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from synthetic.scenarios import build_scenario_a
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle

from saakshya.agents.credit_risk.agent import SCORECARD_V1_HASH
from saakshya.orchestrator import main, policy_wiring, scorecard_wiring
from saakshya.store import lifecycle

pytestmark = pytest.mark.unit


def _queued_job(conn: sqlite3.Connection, clock: FakeClock) -> str:
    case_id = seed_case_from_bundle(conn, clock, build_scenario_a(1)[0])
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    return case_id


def _refuses(conn: sqlite3.Connection, clock: FakeClock, code: str, **kw: object) -> None:
    _queued_job(conn, clock)
    before = [tuple(r) for r in conn.execute("SELECT job_id, status, attempt FROM jobs")]
    audit_before = conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
    with pytest.raises(main.StartupRefused) as refused:
        main.prepare(**kw)  # type: ignore[arg-type]
    assert refused.value.code == code
    # no job was claimed and nothing was written
    assert [tuple(r) for r in conn.execute("SELECT job_id, status, attempt FROM jobs")] == before
    assert all(row[1] == "QUEUED" for row in before)
    assert conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0] == audit_before


def test_a_good_start_returns_the_bundle_and_the_scorecard() -> None:
    started = main.prepare()
    assert started.bundle.policy_hash
    assert started.scorecard.loaded.hash == SCORECARD_V1_HASH
    assert started.scorecard.text.strip()


def test_an_invalid_policy_file_refuses_to_start(
    conn: sqlite3.Connection, clock: FakeClock, tmp_path: Path
) -> None:
    (tmp_path / "bad.yaml").write_text("rules: [unclosed", encoding="utf-8")
    _refuses(conn, clock, main.POLICY_INVALID, policy_dir=tmp_path)


def test_two_policy_files_refuse_to_start(
    conn: sqlite3.Connection, clock: FakeClock, tmp_path: Path
) -> None:
    for name in ("a.yaml", "b.yaml"):
        (tmp_path / name).write_text("x: 1", encoding="utf-8")
    _refuses(conn, clock, main.POLICY_INVALID, policy_dir=tmp_path)


def test_a_missing_scorecard_refuses_to_start(
    conn: sqlite3.Connection, clock: FakeClock, tmp_path: Path
) -> None:
    _refuses(conn, clock, main.SCORECARD_INVALID, scorecard_path=tmp_path / "missing.yaml")


def test_an_invalid_scorecard_refuses_to_start(
    conn: sqlite3.Connection, clock: FakeClock, tmp_path: Path
) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_text("factors: [unclosed", encoding="utf-8")
    _refuses(conn, clock, main.SCORECARD_INVALID, scorecard_path=bad)


def test_a_scorecard_that_is_not_the_pinned_one_refuses_to_start(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    # a valid scorecard against a different pin: the pin is an argument, never a literal here
    _refuses(conn, clock, main.SCORECARD_HASH_MISMATCH, pinned_hash="0" * 64)


def test_the_refusal_message_carries_no_policy_or_scorecard_content(tmp_path: Path) -> None:
    secret = "TOP-SECRET-THRESHOLD-9999"
    (tmp_path / "bad.yaml").write_text(f"rules: [{secret}", encoding="utf-8")
    with pytest.raises(main.StartupRefused) as refused:
        main.prepare(policy_dir=tmp_path)
    assert secret not in str(refused.value)
    assert policy_wiring.POLICY_DIR.name == "policy"  # the real directory is untouched
    assert scorecard_wiring.SCORECARD_PATH.exists()
