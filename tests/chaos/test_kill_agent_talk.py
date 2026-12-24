"""K17 of the chaos suite: a crash in the middle of a talk between two agents (decision 99).

Scenario B holds the stress question (its cover, 1.3188, is close to the limit of 1.25). Scenario A_ROW is scenario A with
one bank row that does not add up, so Intake tells Cash flow about it. The worker is killed right after each message is
stored, before the transaction that stores it commits, and when the next agent is asked for. Assertions A1 to A6."""

from __future__ import annotations

import json
import signal
import sys
from pathlib import Path

import pytest
from tests.chaos import harness

from saakshya.contracts.enums import AgentName
from saakshya.store import db

pytestmark = [
    pytest.mark.chaos,
    pytest.mark.skipif(sys.platform == "win32", reason="needs POSIX SIGKILL"),
]

TALK = {"B": ["STRESS_COVER", "STRESS_COVER_ANSWER"], "A_ROW": ["ROW_IN_DOUBT", "ROW_IN_DOUBT_ANSWER"]}  # fmt: skip
KILLS = {
    "question stored": ("B", "said:STRESS_COVER", 1),
    "question not committed": ("B", "saying:STRESS_COVER", 1),
    "structuring asked again": ("B", "graph:make_structuring_run", 2),
    "answer stored": ("B", "said:STRESS_COVER_ANSWER", 1),
    "answer not committed": ("B", "saying:STRESS_COVER_ANSWER", 1),
    "policy after the answer": ("B", "graph:make_policy_run", 3),
    "second challenger round": ("B", "graph:make_challenger_run", 2),
    "row told": ("A_ROW", "said:ROW_IN_DOUBT", 1),
    "row not committed": ("A_ROW", "saying:ROW_IN_DOUBT", 1),
    "cash flow asked": ("A_ROW", f"registry:{AgentName.CASH_FLOW.value}", 1),
    "row answered": ("A_ROW", "said:ROW_IN_DOUBT_ANSWER", 1),
    "row answer not committed": ("A_ROW", "saying:ROW_IN_DOUBT_ANSWER", 1),
}


@pytest.fixture(scope="module")
def clean(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    tmp = tmp_path_factory.mktemp("clean")
    return {s: harness.clean_run(tmp, s, bundle=True) for s in TALK}


def _said(database: Path) -> list[str]:
    conn = db.connect_and_migrate(str(database))
    try:
        rows = conn.execute("SELECT payload_json FROM messages ORDER BY seq")
        return [json.loads(r["payload_json"])["code"] for r in rows]
    finally:
        conn.close()


@pytest.mark.parametrize("name", list(KILLS))
def test_k17_a_kill_inside_a_talk_recovers_to_the_clean_run(
    name: str, tmp_path: Path, clean: dict[str, Path]
) -> None:
    scenario, where, nth = KILLS[name]
    expected = _said(clean[scenario])
    assert [c for c in expected if c in TALK[scenario]] == TALK[scenario]
    killed = harness.kill_at(tmp_path, scenario, where, nth=nth, bundle=True)
    assert killed.returncode == -signal.SIGKILL, killed.output[-2000:]
    recovery = harness.recover(killed.database, bundle=True, ingest=harness.ingest_for(scenario))
    harness.assert_recovers(
        harness.snapshot(killed.database),
        harness.snapshot(clean[scenario]),
        killed.output,
        policy_replay=False,
        recovery_output=recovery,
    )
    assert _said(killed.database) == expected  # the same messages, once, in the same order
