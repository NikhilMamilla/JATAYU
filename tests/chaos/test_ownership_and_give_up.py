"""K14 to K16 of the chaos suite (W3-SW-02), scenario A, development seed 1.

K14: lost ownership. The first worker is paused (SIGSTOP) when an agent is asked for, the sweeper
requeues the job, a second worker finishes it, and the first worker is resumed (SIGCONT). It must
return False and leave the job alone (A5). K15: the same SIGKILL on every attempt; after
`max_attempts` the job is ABANDONED, the run FAILED and the case INTERRUPTED (decision 69).
K16: a real SQLite write lock, held by a second connection past the busy timeout of one agent
write: the write fails as a store error and the run fails closed.

Nothing here changes production code: the child process pauses itself, is killed, or holds the
lock from outside (see `harness.CHILD`)."""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import pytest
from tests.chaos import harness

from saakshya.contracts.enums import AgentName, CaseStatus

pytestmark = [
    pytest.mark.chaos,
    pytest.mark.skipif(sys.platform == "win32", reason="needs POSIX signals"),
]


@pytest.fixture(scope="module")
def clean(tmp_path_factory: pytest.TempPathFactory) -> harness.Snapshot:
    return harness.snapshot(harness.clean_run(tmp_path_factory.mktemp("clean"), "A", bundle=True))


def _rows(database: Path, query: str) -> list[tuple[object, ...]]:
    conn = sqlite3.connect(str(database))
    try:
        return [tuple(r) for r in conn.execute(query)]
    finally:
        conn.close()


@pytest.mark.parametrize("agent", [AgentName.CASH_FLOW, AgentName.FRAUD], ids=lambda a: a.value)
def test_k14_a_worker_that_lost_the_job_leaves_it_alone(
    agent: AgentName, tmp_path: Path, clean: harness.Snapshot
) -> None:
    database, output = harness.pause_and_resume(tmp_path, "A", agent, bundle=True)
    after = harness.snapshot(database)
    harness.assert_recovers(after, clean, output)
    assert "RESULT False" in output, output[-1500:]  # the resumed worker returned False
    assert _rows(database, "SELECT locked_by FROM jobs") == [("worker-recovered-0",)]


@pytest.mark.xfail(
    strict=True,
    reason=(
        "FINDING (hardening 42, decision 73): a recovered run writes a second CASE_STATUS_CHANGED. "
        "Fixed Wed 23 Dec 2026; this flips to a pass then."
    ),
)
def test_k14_the_audit_sequence_is_the_clean_one_plus_one_requeue(
    tmp_path: Path, clean: harness.Snapshot
) -> None:
    database, _ = harness.pause_and_resume(tmp_path, "A", AgentName.FRAUD, bundle=True)
    after = harness.snapshot(database)
    assert harness.clean_plus_one_requeue(clean.audit_actions, after.audit_actions)


def test_k15_the_same_kill_on_every_attempt_abandons_the_job_and_interrupts_the_case(
    tmp_path: Path,
) -> None:
    database, kills = harness.kill_every_attempt(
        tmp_path, "A", AgentName.CREDIT_RISK, max_attempts=3
    )
    after = harness.snapshot(database)
    actions = after.audit_actions

    assert kills == 3
    assert after.job == ("ABANDONED", 3)
    assert actions.count("JOB_ABANDONED") == 1
    assert actions.count("RUN_FAILED") == 1
    assert actions.index("RUN_FAILED") > actions.index("JOB_ABANDONED"), actions  # decision 69
    assert "RUN_COMPLETED" not in actions
    assert after.status is CaseStatus.INTERRUPTED  # never approvable (E-DEC-001)
    assert after.status not in harness.OFFICER_STATES
    assert _rows(database, "SELECT status FROM runs") == [("FAILED",)]
    assert after.chain_break is None
    assert (after.job_count, after.job_open) == (1, 0)


def test_k15_a_new_run_can_start_from_interrupted(tmp_path: Path) -> None:
    database, _ = harness.kill_every_attempt(tmp_path, "A", AgentName.CREDIT_RISK, max_attempts=3)
    status = harness.start_new_run(database)
    assert status not in {CaseStatus.INTERRUPTED, *harness.OFFICER_STATES}, status
    assert harness.snapshot(database).chain_break is None


@pytest.mark.parametrize(
    ("agent", "nth", "table", "rows_before"),
    [
        (AgentName.CASH_FLOW, 3, "metrics", 2),
        (AgentName.CAM_WRITER, 1, "cam_versions", 0),
    ],
    ids=["cash_flow_3", "cam_1"],
)
def test_k16_a_write_lock_fails_the_run_closed_without_a_partial_row(
    agent: AgentName, nth: int, table: str, rows_before: int, tmp_path: Path
) -> None:
    """The write that meets the lock fails with 'database is locked'. The agent failure is
    recorded (RUN_FAILED), the case is AGENT_FAILED and not approvable, the job ran to its end so
    the sweeper does not retry it (FINDING: a transient lock is not retried; an officer starts a
    new run), the chain verifies. No partial row: the table holds exactly the rows of the writes
    before the locked one, and every payload in it is whole JSON."""
    killed = harness.kill_at(tmp_path, "A", f"lock:{agent.value}", nth=nth, bundle=True)
    assert killed.returncode == 0, killed.output[-2000:]
    after = harness.snapshot(killed.database)

    assert after.status is CaseStatus.AGENT_FAILED
    assert after.status not in harness.OFFICER_STATES
    assert after.job == ("SUCCEEDED", 1)
    assert after.audit_actions.count("RUN_FAILED") == 1
    assert "RUN_COMPLETED" not in after.audit_actions
    assert after.chain_break is None
    found = harness.document_text_in(killed.output, after.narrations, after.amounts)
    assert not found, f"{len(found)} document strings in the logs"  # A6
    assert after.table_counts[table] == rows_before
    stored = _rows(killed.database, f"SELECT payload_json FROM {table}")
    assert len(stored) == rows_before
    assert all(isinstance(json.loads(str(p)), dict) for (p,) in stored)
    assert harness.start_new_run(killed.database) not in {
        CaseStatus.AGENT_FAILED,
        *harness.OFFICER_STATES,
    }
