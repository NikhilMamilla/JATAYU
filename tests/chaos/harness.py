"""W3-SW-02 chaos suite harness (design: docs/architecture/benchmarks/chaos_suite_design.md).

A worker process is SIGKILLed at a chosen point of the graph, from outside the code under test:
the child replaces `registry.resolve` with a wrapper that kills the process when a given agent
is asked for (the technique of `tests/orchestrator/test_kill9_recovery.py`). A sweeper then
requeues the job, a second worker runs it, and the result is compared with a clean, uninterrupted
run of the same case (assertions A1 to A6 of the design note, section 3).

Development seed 1 only. Never a hold-out seed."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from synthetic.generator.bundle import CaseBundle
from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle

from saakshya.contracts.enums import AgentName, CaseStatus
from saakshya.orchestrator import sweeper, worker
from saakshya.store import audit_chain, db, lifecycle
from saakshya.store.case_reader import StoreCaseReader

REPO = Path(__file__).resolve().parents[2]
SEED = 1
SCENARIOS = ("A", "B", "B_single", "C")
REPLACED_EVENTS = ("RECORD_REPLACED", "POLICY_RESULTS_REPLACED")
OFFICER_STATES = frozenset({CaseStatus.APPROVED, CaseStatus.REJECTED})

CHILD = """
import os, signal, sys
from tests.chaos.harness import build
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle
from saakshya.contracts.enums import AgentName
from saakshya.orchestrator import registry, worker
from saakshya.store import db, lifecycle

database, scenario, kill_agent, kill_at = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
real = registry.resolve
asked = {"n": 0}


def resolve(agent):
    if agent is AgentName(kill_agent):
        asked["n"] += 1
        if asked["n"] == kill_at:
            os.kill(os.getpid(), signal.SIGKILL)
    return real(agent)


registry.resolve = resolve
conn = db.connect_and_migrate(database)
clock = FakeClock()
case_id = seed_case_from_bundle(conn, clock, build(scenario))
lifecycle.start_run(conn, clock, case_id, request_id="req-1")
worker.run_one_job(conn, clock, worker_id="worker-killed")
"""


def build(scenario: str) -> CaseBundle:
    if scenario == "A":
        return build_scenario_a(SEED)[0]
    if scenario == "B":
        return build_scenario_b(SEED)[0]
    if scenario == "B_single":
        return build_scenario_b(SEED, include_related_statements=False)[0]
    if scenario == "C":
        return build_scenario_c(SEED)[0]
    raise ValueError(scenario)


@dataclass(frozen=True)
class Killed:
    database: Path
    case_id: str
    returncode: int
    output: str  # everything the killed process printed, stdout and stderr


@dataclass(frozen=True)
class Snapshot:
    """What a finished run leaves in the store, by payload (A1), plus its audit trail (A3)."""

    status: CaseStatus
    payloads: dict[str, list[str]]
    audit_actions: list[str]
    replaced_events: int
    replaced_ev_ids: dict[str, tuple[str, ...]]  # replaced finding -> its evidence ids
    chain_break: int | None
    job: tuple[str, int]  # (status, attempt)
    narrations: frozenset[str]


def kill_at(tmp: Path, scenario: str, agent: AgentName, *, nth: int = 1) -> Killed:
    database = tmp / f"killed-{scenario}-{agent.value}-{nth}.db"
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}
    child = subprocess.run(
        [sys.executable, "-c", CHILD, str(database), scenario, agent.value, str(nth)],
        cwd=REPO,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    conn = db.connect_and_migrate(str(database))
    try:
        row = conn.execute("SELECT case_id FROM jobs").fetchone()
    finally:
        conn.close()
    return Killed(database, row["case_id"], child.returncode, child.stdout + child.stderr)


def recover(database: Path, *, workers: int = 1) -> None:
    """The sweeper requeues the stuck job an hour later; a second worker runs it."""
    clock = FakeClock(datetime(2026, 12, 2, 21, 0, 0, tzinfo=UTC))
    conn = db.connect_and_migrate(str(database))
    try:
        sweeper.run_once(conn, clock, abandoned_after_s=60, max_attempts=5)
        for n in range(workers):
            worker.run_one_job(conn, clock, worker_id=f"worker-recovered-{n}")
    finally:
        conn.close()


def clean_run(tmp: Path, scenario: str) -> Path:
    database = tmp / f"clean-{scenario}.db"
    conn = db.connect_and_migrate(str(database))
    try:
        clock = FakeClock()
        case_id = seed_case_from_bundle(conn, clock, build(scenario))
        lifecycle.start_run(conn, clock, case_id, request_id="req-1")
        worker.run_one_job(conn, clock, worker_id="worker-clean")
    finally:
        conn.close()
    return database


def snapshot(database: Path) -> Snapshot:
    conn = db.connect_and_migrate(str(database))
    try:
        case_id = conn.execute("SELECT case_id FROM jobs").fetchone()["case_id"]
        reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
        parts = {
            "metrics": reader.metrics(),
            "findings": reader.findings(),
            "policy_results": reader.policy_results(),
            "objections": reader.objections(),
            "proposals": reader.proposals(),
            "cam_versions": reader.cam_versions(),
        }
        payloads = {
            name: sorted(json.dumps(r.model_dump(mode="json"), sort_keys=True) for r in rows)
            for name, rows in parts.items()
        }
        actions = [r["action"] for r in conn.execute("SELECT action FROM audit_log ORDER BY seq")]
        refs = [
            r["subject_ref"]
            for r in conn.execute(
                "SELECT subject_ref FROM audit_log WHERE action IN (?, ?) ORDER BY seq",
                REPLACED_EVENTS,
            )
        ]
        ev_by_finding = {f.finding_id: tuple(f.ev_ids) for f in reader.findings()}
        replaced_ev_ids = {ref: ev_by_finding.get(ref.split(":", 1)[-1], ()) for ref in refs}
        job = conn.execute("SELECT status, attempt FROM jobs").fetchone()
        status = lifecycle.get_status(conn, case_id)
        assert status is not None
        return Snapshot(
            status=status.status,
            payloads=payloads,
            audit_actions=actions,
            replaced_events=sum(a in REPLACED_EVENTS for a in actions),
            replaced_ev_ids=replaced_ev_ids,
            chain_break=audit_chain.verify_chain(conn),
            job=(job["status"], job["attempt"]),
            narrations=frozenset(t.narration for t in reader.transactions()),
        )
    finally:
        conn.close()
