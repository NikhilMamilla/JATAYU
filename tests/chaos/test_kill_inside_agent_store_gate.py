"""K11 to K13 of the chaos suite (W3-SW-02), all with the real policy bundle, as the live worker.

K11: SIGKILL inside an agent after N of its writes have committed (Cash-Flow and Fraud; N = 1 and
half of the writes a clean run makes). K12: SIGKILL inside a store write transaction, after its
statements ran and before COMMIT (Cash-Flow, Policy pass 1, CAM Writer). K13: SIGKILL when the graph
is done and the case is at the gate, before the job is marked SUCCEEDED.

None of them needs a change in production code: the child process wraps `StoreAgentWriter.write_*`,
`db.transaction` and `jobs.complete` from outside (see `harness.CHILD`). Assertions A1 to A6 and
decision 70 against a clean run, plus the checks the review of K1 to K10 asked for
(`harness.assert_recovers`)."""

from __future__ import annotations

import dataclasses
import signal
import sqlite3
import sys
from pathlib import Path

import pytest
from tests.chaos import harness

from saakshya.contracts.enums import AgentName
from saakshya.contracts.metrics import Metric

pytestmark = [
    pytest.mark.chaos,
    pytest.mark.skipif(sys.platform == "win32", reason="needs POSIX SIGKILL"),
]

K11_AGENTS = (AgentName.CASH_FLOW, AgentName.FRAUD)
K12_AGENTS = (AgentName.CASH_FLOW, AgentName.POLICY, AgentName.CAM_WRITER)


@pytest.fixture(scope="module")
def clean(tmp_path_factory: pytest.TempPathFactory) -> dict[str, harness.Snapshot]:
    tmp = tmp_path_factory.mktemp("clean")
    return {s: harness.snapshot(harness.clean_run(tmp, s, bundle=True)) for s in harness.SCENARIOS}


def _kill(tmp: Path, scenario: str, target: str, nth: int) -> harness.Killed:
    tmp.mkdir()
    killed = harness.kill_at(tmp, scenario, target, nth=nth, bundle=True)
    assert killed.returncode == -signal.SIGKILL, killed.output[-2000:]
    return killed


def _recover_snapshot(killed: harness.Killed) -> tuple[harness.Killed, harness.Snapshot]:
    """Recover, and return `killed` with the recovery's log output appended, so A6 searches both."""
    recovery = harness.recover(killed.database, bundle=True)
    return dataclasses.replace(killed, output=killed.output + recovery), harness.snapshot(
        killed.database
    )


def _kill_recover_snapshot(
    tmp: Path, scenario: str, target: str, nth: int
) -> tuple[harness.Killed, harness.Snapshot]:
    return _recover_snapshot(_kill(tmp, scenario, target, nth))


def _cash_flow_range_adj(database: Path) -> int:
    """Cash-Flow RANGE `TOTAL_INFLOW_ADJ` rows: the answer to Fraud's re-check (fraud agent 8.6)."""
    conn = sqlite3.connect(str(database))
    try:
        rows = conn.execute(
            "SELECT payload_json FROM metrics WHERE code = 'TOTAL_INFLOW_ADJ'"
        ).fetchall()
    finally:
        conn.close()
    metrics = [Metric.model_validate_json(str(p)) for (p,) in rows]
    return sum(m.agent == AgentName.CASH_FLOW and m.period.kind == "RANGE" for m in metrics)


@pytest.mark.parametrize("scenario", harness.SCENARIOS)
@pytest.mark.parametrize("agent", K11_AGENTS, ids=lambda a: a.value)
def test_k11_a_kill_after_n_writes_of_an_agent_recovers_to_the_clean_run(
    agent: AgentName, scenario: str, tmp_path: Path, clean: dict[str, harness.Snapshot]
) -> None:
    (tmp_path / "count").mkdir()
    total = harness.count_calls(tmp_path / "count", scenario, harness.writes(agent), bundle=True)
    assert total >= 1, f"{agent.value} makes no write on scenario {scenario}"
    for nth in sorted({1, max(1, total // 2)}):
        killed, after = _kill_recover_snapshot(
            tmp_path / f"n{nth}", scenario, harness.writes(agent), nth
        )
        harness.assert_recovers(after, clean[scenario], killed.output)


def test_k11_a_kill_at_the_last_cash_flow_write_on_b_recovers_to_the_clean_run(
    tmp_path: Path, clean: dict[str, harness.Snapshot]
) -> None:
    """Scenario B only: Cash-Flow runs twice (first pass and Fraud's re-check). The last write of
    the second run is the last one before Fraud's second pass, the gap Sathwik raised on #321.

    Pinned: before recovery the killed store already holds Cash-Flow's RANGE `TOTAL_INFLOW_ADJ`,
    the re-check answer, so this fails if scenario B stops doing a re-check."""
    (tmp_path / "count").mkdir()
    total = harness.count_calls(
        tmp_path / "count", "B", harness.writes(AgentName.CASH_FLOW), bundle=True
    )
    killed = _kill(tmp_path / "k", "B", harness.writes(AgentName.CASH_FLOW), total)
    assert _cash_flow_range_adj(killed.database) == 1, "the kill is not inside the re-check"
    killed, after = _recover_snapshot(killed)
    harness.assert_recovers(after, clean["B"], killed.output)


@pytest.mark.parametrize("scenario", harness.SCENARIOS)
@pytest.mark.parametrize("agent", (AgentName.CASH_FLOW, AgentName.POLICY), ids=lambda a: a.value)
def test_k12_a_kill_before_commit_leaves_nothing_behind(
    agent: AgentName, scenario: str, tmp_path: Path, clean: dict[str, harness.Snapshot]
) -> None:
    killed, after = _kill_recover_snapshot(tmp_path / "k", scenario, harness.txn(agent), 1)
    harness.assert_recovers(after, clean[scenario], killed.output)


@pytest.mark.parametrize("scenario", harness.SCENARIOS)
def test_k12_a_kill_before_commit_of_the_cam_writer_recovers_to_the_clean_run(
    scenario: str, tmp_path: Path, clean: dict[str, harness.Snapshot]
) -> None:
    """Policy has written both passes by then; its replay count is the xfail below (hardening 43)."""
    killed, after = _kill_recover_snapshot(
        tmp_path / "k", scenario, harness.txn(AgentName.CAM_WRITER), 1
    )
    harness.assert_recovers(after, clean[scenario], killed.output, policy_replay=False)


@pytest.mark.xfail(
    strict=True,
    reason=(
        "FINDING (hardening 43, decision 74): after a kill before the CAM Writer commits, Policy "
        "has written both passes and the replay logs one POLICY_RESULTS_REPLACED per rule for rows "
        "that did not change. Fixed Thu 24 Dec 2026; this flips to a pass then."
    ),
)
@pytest.mark.parametrize("scenario", harness.SCENARIOS)
def test_k12_a_policy_replay_logs_no_replacement_for_identical_rows(
    scenario: str, tmp_path: Path, clean: dict[str, harness.Snapshot]
) -> None:
    _, after = _kill_recover_snapshot(
        tmp_path / "k", scenario, harness.txn(AgentName.CAM_WRITER), 1
    )
    assert after.policy_replaced_events == clean[scenario].policy_replaced_events


@pytest.mark.parametrize("scenario", harness.SCENARIOS)
def test_k13_a_kill_at_the_gate_before_the_job_succeeds_recovers_to_the_clean_run(
    scenario: str, tmp_path: Path, clean: dict[str, harness.Snapshot]
) -> None:
    """The case is already at the gate. The second worker must not run the graph again: the run is
    complete, so the job ends SUCCEEDED as superseded, and the audit trail is the clean one plus
    exactly one JOB_REQUEUED (so this one does not meet hardening 42)."""
    killed, after = _kill_recover_snapshot(tmp_path / "k", scenario, harness.GATE, 1)
    harness.assert_recovers(after, clean[scenario], killed.output)
    assert harness.clean_plus_one_requeue(clean[scenario].audit_actions, after.audit_actions)
    conn = sqlite3.connect(str(killed.database))
    try:
        assert conn.execute("SELECT last_error_code FROM jobs").fetchone()[0] == "SUPERSEDED"
    finally:
        conn.close()


@pytest.mark.parametrize(
    ("target", "agent"),
    [
        ("write", AgentName.CASH_FLOW),
        ("write", AgentName.FRAUD),
        ("txn", AgentName.CASH_FLOW),
        ("txn", AgentName.POLICY),
        pytest.param(
            "txn",
            AgentName.CAM_WRITER,
            marks=pytest.mark.xfail(
                strict=True,
                reason=(
                    "FINDING (hardening 43, decision 74): after this kill, Policy (already written) replays and logs "
                    "POLICY_RESULTS_REPLACED for identical rows. Flips to a pass when hardening 43 "
                    "is fixed (Thu 24 Dec 2026)."
                ),
            ),
        ),
    ],
    ids=lambda p: p if isinstance(p, str) else p.value,
)
def test_the_audit_sequence_is_the_clean_one_plus_one_requeue(
    target: str, agent: AgentName, tmp_path: Path, clean: dict[str, harness.Snapshot]
) -> None:
    where = harness.writes(agent) if target == "write" else harness.txn(agent)
    _, after = _kill_recover_snapshot(tmp_path / "k", "A", where, 1)
    assert harness.clean_plus_one_requeue(clean["A"].audit_actions, after.audit_actions)
