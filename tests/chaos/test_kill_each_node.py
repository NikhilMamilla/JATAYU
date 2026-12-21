"""K1 to K4 of the chaos suite (W3-SW-02): SIGKILL when the graph asks for Intake, Cash-Flow,
Fraud and Credit Risk, on scenarios A, B, B-single and C (development seed 1).

After the kill, a sweeper requeues the job and a second worker finishes it. Then, against a clean
uninterrupted run of the same case (design note, section 3): A1 equal payloads, A2 no duplicate
rows and no `RECORD_REPLACED` / `POLICY_RESULTS_REPLACED` beyond the clean run's, A3 the chain verifies and the audit
sequence is the clean one plus exactly one `JOB_REQUEUED`, A4 the same final status and never an
officer decision, A5 the job `SUCCEEDED` once with attempt 2, A6 nothing from the documents on the
killed process's output."""

from __future__ import annotations

import signal
import sys
from pathlib import Path

import pytest
from tests.chaos import harness

from saakshya.contracts.enums import AgentName

pytestmark = [
    pytest.mark.chaos,
    pytest.mark.skipif(sys.platform == "win32", reason="needs POSIX SIGKILL"),
]

KILL_POINTS = {
    "K1_intake": AgentName.INTAKE,
    "K2_cash_flow": AgentName.CASH_FLOW,
    "K3_fraud": AgentName.FRAUD,
    "K4_credit_risk": AgentName.CREDIT_RISK,
}


@pytest.fixture(scope="module")
def clean(tmp_path_factory: pytest.TempPathFactory) -> dict[str, harness.Snapshot]:
    tmp = tmp_path_factory.mktemp("clean")
    return {s: harness.snapshot(harness.clean_run(tmp, s)) for s in harness.SCENARIOS}


@pytest.mark.parametrize("scenario", harness.SCENARIOS)
@pytest.mark.parametrize("point", sorted(KILL_POINTS))
def test_a_kill_at_each_node_recovers_to_the_clean_run(
    point: str, scenario: str, tmp_path: Path, clean: dict[str, harness.Snapshot]
) -> None:
    expected = clean[scenario]
    killed = harness.kill_at(tmp_path, scenario, KILL_POINTS[point])
    assert killed.returncode == -signal.SIGKILL, killed.output[-2000:]
    recovery = harness.recover(killed.database)
    after = harness.snapshot(killed.database)

    assert after.payloads == expected.payloads  # A1
    # A2: the replay replaces nothing the clean run did not. Scenario B's clean run itself has one
    # RECORD_REPLACED (Fraud's re-check loop rewrites its GST_BANK_MISMATCH finding), so the
    # check is "equal to the clean run" and the baseline is pinned below. A1 counts rows too.
    assert after.replaced_events == expected.replaced_events
    assert after.policy_replaced_events == expected.policy_replaced_events  # none written yet
    # decision 70: the same records, and the evidence ids of a replaced record are unchanged
    assert after.replaced_ev_ids == expected.replaced_ev_ids
    assert after.chain_break is None  # A3
    assert after.status == expected.status and after.status not in harness.OFFICER_STATES  # A4
    assert after.job == ("SUCCEEDED", 2)  # A5
    # A6: no narration or amount in the killed worker's output or the recovery's logs
    found = harness.document_text_in(
        killed.output + recovery, expected.narrations, expected.amounts
    )
    assert not found, f"{len(found)} document strings in the logs"


def _clean_plus_one_requeue(clean_actions: list[str], got: list[str]) -> bool:
    """True if `got` is the clean sequence with exactly one `JOB_REQUEUED` inserted somewhere."""
    return any(
        [*clean_actions[:k], "JOB_REQUEUED", *clean_actions[k:]] == got
        for k in range(len(clean_actions) + 1)
    )


@pytest.mark.xfail(
    strict=True,
    reason=(
        "FINDING (hardening 42, decision 73): a recovered run writes a second CASE_STATUS_CHANGED, because "
        "lifecycle.begin_run appends the audit event on every call, also when the case is already "
        "RUNNING. Reported, not accepted: this flips to a pass when begin_run stops doing that."
    ),
)
@pytest.mark.parametrize("point", sorted(KILL_POINTS))
def test_the_audit_sequence_is_the_clean_one_plus_one_requeue(
    point: str, tmp_path: Path, clean: dict[str, harness.Snapshot]
) -> None:
    killed = harness.kill_at(tmp_path, "A", KILL_POINTS[point])
    harness.recover(killed.database)
    got = harness.snapshot(killed.database).audit_actions
    assert _clean_plus_one_requeue(clean["A"].audit_actions, got), got


def test_the_clean_baseline_of_replaced_events(clean: dict[str, harness.Snapshot]) -> None:
    """Only scenario B has one, from Fraud's re-check loop; if this changes, A2 above changes."""
    assert {s: c.replaced_events for s, c in clean.items()} == {
        "A": 0,
        "B": 1,
        "B_single": 0,
        "C": 0,
    }
