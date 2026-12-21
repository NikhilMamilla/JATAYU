"""K9 and K10 of the chaos suite (W3-SW-02).

K9: SIGKILL when the graph asks for the CAM Writer (the last agent before the gate), on scenarios
A, B, B-single and C. K10: SIGKILL when Cash-Flow is resolved the SECOND time, that is the
`cash_flow_recheck` node that Fraud's REQUEST_RECHECK loop reaches, on scenario B only (the
other scenarios send no re-check; if one did, the kill would not fire and the test would fail).

Both run with the real policy bundle, as the live worker does. The CAM Writer is resolved through
`registry.resolve` even with a bundle (only Policy, Structuring and the Challenger have factories),
so the kill is placed the same way as in `test_kill_each_node.py`. Assertions A1 to A6 and
decision 70, against a clean run with the same bundle."""

from __future__ import annotations

import signal
import sqlite3
import sys
from pathlib import Path

import pytest
from tests.chaos import harness

from saakshya.contracts.enums import AgentName

pytestmark = [
    pytest.mark.chaos,
    pytest.mark.skipif(sys.platform == "win32", reason="needs POSIX SIGKILL"),
]


@pytest.fixture(scope="module")
def clean_db(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    tmp = tmp_path_factory.mktemp("clean")
    return {s: harness.clean_run(tmp, s, bundle=True) for s in harness.SCENARIOS}


@pytest.fixture(scope="module")
def clean(clean_db: dict[str, Path]) -> dict[str, harness.Snapshot]:
    return {s: harness.snapshot(db_path) for s, db_path in clean_db.items()}


def _messages(database: Path) -> list[tuple[str, str, str, str, str]]:
    """Every agent message row, sorted: a replay must neither add nor change one (hardening 44)."""
    conn = sqlite3.connect(str(database))
    try:
        rows = conn.execute("SELECT msg_id, frm, to_agent, kind, payload_json FROM messages")
        return sorted(tuple(r) for r in rows)
    finally:
        conn.close()


def _recovers_to_the_clean_run(
    tmp_path: Path,
    scenario: str,
    agent: AgentName,
    nth: int,
    expected: harness.Snapshot,
    *,
    policy_not_yet_written: bool,
) -> Path:
    killed = harness.kill_at(tmp_path, scenario, agent, nth=nth, bundle=True)
    assert killed.returncode == -signal.SIGKILL, killed.output[-2000:]
    harness.recover(killed.database, bundle=True)
    after = harness.snapshot(killed.database)

    assert after.payloads == expected.payloads  # A1
    assert after.replaced_events == expected.replaced_events  # A2 (decision 70), RECORD_REPLACED
    assert after.replaced_ev_ids == expected.replaced_ev_ids
    if policy_not_yet_written:  # K10 only: after K9 Policy has written, see the xfail below
        assert after.policy_replaced_events == expected.policy_replaced_events
    assert after.chain_break is None  # A3
    assert after.status == expected.status and after.status not in harness.OFFICER_STATES  # A4
    assert after.job == ("SUCCEEDED", 2)  # A5
    assert not [n for n in expected.narrations if n and n in killed.output]  # A6
    return killed.database


@pytest.mark.parametrize("scenario", harness.SCENARIOS)
def test_k9_a_kill_when_the_cam_writer_is_asked_for_recovers_to_the_clean_run(
    scenario: str, tmp_path: Path, clean: dict[str, harness.Snapshot]
) -> None:
    expected = clean[scenario]
    if expected.status.value == "NEEDS_DOCS":
        pytest.skip(f"scenario {scenario} stops for documents before the CAM Writer")
    _recovers_to_the_clean_run(
        tmp_path, scenario, AgentName.CAM_WRITER, 1, expected, policy_not_yet_written=False
    )


def test_k10_a_kill_at_the_recheck_node_recovers_to_the_clean_run(
    tmp_path: Path, clean: dict[str, harness.Snapshot], clean_db: dict[str, Path]
) -> None:
    """Cash-Flow is resolved twice on scenario B: the first pass and the re-check pass. Hardening
    44 (decision 77): the replayed Fraud asks for the re-check again, so the recovered store equals
    the clean one, and its `REQUEST_RECHECK` is the same single message row."""
    killed = _recovers_to_the_clean_run(
        tmp_path, "B", AgentName.CASH_FLOW, 2, clean["B"], policy_not_yet_written=True
    )
    assert _messages(killed) == _messages(clean_db["B"])
    assert sum(kind == "REQUEST_RECHECK" for _, _, _, kind, _ in _messages(killed)) == 1


@pytest.mark.xfail(
    strict=True,
    reason=(
        "FINDING (hardening 43, decision 74): after a kill at the CAM Writer, Policy has already "
        "written both passes, and the replay logs one POLICY_RESULTS_REPLACED per rule for rows "
        "that did not change. Nikhil fixes it Thu 24 Dec 2026; this flips to a pass then."
    ),
)
def test_k9_a_policy_replay_logs_no_replacement_for_identical_rows(
    tmp_path: Path, clean: dict[str, harness.Snapshot]
) -> None:
    killed = harness.kill_at(tmp_path, "A", AgentName.CAM_WRITER, nth=1, bundle=True)
    harness.recover(killed.database, bundle=True)
    after = harness.snapshot(killed.database)
    assert after.policy_replaced_events == clean["A"].policy_replaced_events
