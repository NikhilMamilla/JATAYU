"""K5 to K8 of the chaos suite (W3-SW-02): SIGKILL when the graph asks for Policy (pass 1,
K5), Structuring (K6), Policy (pass 2, K7) and the Challenger (K8), on scenarios A, B, B-single
and C (development seed 1), with the real policy bundle wired as the live worker does.

With a bundle the graph builds these three agents through its own factories and does not call
`registry.resolve`, so the child wraps `graph.make_policy_run`, `make_structuring_run` and
`make_challenger_run` (the same outside placement as group 1; no production code changes). Policy
is built once per pass, so K7 is the second call. The assertions are those of
`test_kill_each_node.py` (A1 to A6, decision 70), against a clean run with the same bundle."""

from __future__ import annotations

import signal
import sys
from pathlib import Path

import pytest
from tests.chaos import harness

pytestmark = [
    pytest.mark.chaos,
    pytest.mark.skipif(sys.platform == "win32", reason="needs POSIX SIGKILL"),
]

# (where, nth): Policy is built twice per run, so pass 1 is the first call and pass 2 the second
KILL_POINTS = {
    "K5_policy_pass1": ("graph:make_policy_run", 1),
    "K6_structuring": ("graph:make_structuring_run", 1),
    "K7_policy_pass2": ("graph:make_policy_run", 2),
    "K8_challenger": ("graph:make_challenger_run", 1),
}


@pytest.fixture(scope="module")
def clean(tmp_path_factory: pytest.TempPathFactory) -> dict[str, harness.Snapshot]:
    tmp = tmp_path_factory.mktemp("clean")
    return {s: harness.snapshot(harness.clean_run(tmp, s, bundle=True)) for s in harness.SCENARIOS}


@pytest.mark.parametrize("scenario", harness.SCENARIOS)
@pytest.mark.parametrize("point", sorted(KILL_POINTS))
def test_a_kill_at_each_node_recovers_to_the_clean_run(
    point: str, scenario: str, tmp_path: Path, clean: dict[str, harness.Snapshot]
) -> None:
    where, nth = KILL_POINTS[point]
    expected = clean[scenario]
    if expected.status.value == "NEEDS_DOCS":
        pytest.skip(
            f"scenario {scenario} stops for documents before {point}: kill point not reached"
        )
    killed = harness.kill_at(tmp_path, scenario, where, nth=nth, bundle=True)
    assert killed.returncode == -signal.SIGKILL, killed.output[-2000:]
    recovery = harness.recover(killed.database, bundle=True)
    after = harness.snapshot(killed.database)

    assert after.payloads == expected.payloads  # A1
    assert after.replaced_events == expected.replaced_events  # A2 (decision 70), RECORD_REPLACED
    assert after.replaced_ev_ids == expected.replaced_ev_ids
    assert after.chain_break is None  # A3
    assert after.status == expected.status and after.status not in harness.OFFICER_STATES  # A4
    assert after.job == ("SUCCEEDED", 2)  # A5
    # A6: no narration or amount in the killed worker's output or the recovery's logs
    found = harness.document_text_in(
        killed.output + recovery, expected.narrations, expected.amounts
    )
    assert not found, f"{len(found)} document strings in the logs"


def test_the_clean_baseline_with_the_bundle(clean: dict[str, harness.Snapshot]) -> None:
    """Pinned so a change in the baseline shows up here and not as a surprise in the cases above."""
    assert {s: c.replaced_events for s, c in clean.items()} == {
        "A": 0,
        "B": 1,
        "B_single": 0,
        "C": 0,
    }
    assert {c.policy_replaced_events for c in clean.values()} == {0}


@pytest.mark.xfail(
    strict=True,
    reason=(
        "FINDING (hardening 43, decision 74): write_policy_results deletes and re-inserts its rows and audits one "
        "POLICY_RESULTS_REPLACED per existing rule even when the payload is identical, so a replay "
        "of Policy pass 1 after a kill at K6, K7 or K8 logs one event per rule (15 on scenario C) "
        "for rows that did not change. Other writes skip an identical rewrite. Reported, not "
        "accepted: Nikhil fixes it on Thu 24 Dec 2026 and this flips to a pass when the Policy write skips identical rows."
    ),
)
@pytest.mark.parametrize("point", ["K6_structuring", "K7_policy_pass2", "K8_challenger"])
def test_a_policy_replay_logs_no_replacement_for_identical_rows(
    point: str, tmp_path: Path, clean: dict[str, harness.Snapshot]
) -> None:
    where, nth = KILL_POINTS[point]
    killed = harness.kill_at(tmp_path, "A", where, nth=nth, bundle=True)
    harness.recover(killed.database, bundle=True)
    after = harness.snapshot(killed.database)
    assert after.policy_replaced_events == clean["A"].policy_replaced_events
