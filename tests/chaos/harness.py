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
import sqlite3
import subprocess
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from synthetic.generator.bundle import CaseBundle
from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle

from saakshya.contracts.enums import AgentName, CaseStatus
from saakshya.orchestrator import policy_wiring, sweeper, worker
from saakshya.store import audit_chain, db, lifecycle
from saakshya.store.case_reader import StoreCaseReader

REPO = Path(__file__).resolve().parents[2]
SEED = 1
SCENARIOS = ("A", "B", "B_single", "C")
REPLACED_EVENTS = ("RECORD_REPLACED", "POLICY_RESULTS_REPLACED")
POLICY_REPLACED = "POLICY_RESULTS_REPLACED"
OFFICER_STATES = frozenset({CaseStatus.APPROVED, CaseStatus.REJECTED})

CHILD = """
import contextlib, os, signal, sys
from tests.chaos.harness import build
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle
from saakshya.contracts.enums import AgentName
from saakshya.orchestrator import graph, policy_wiring, registry, worker
from saakshya.store import agent_writer, db, jobs, lifecycle

database, scenario, target, kill_at, with_bundle = sys.argv[1:6]
kind, name = target.split(":")
asked = {"n": 0}


def maybe_kill():
    asked["n"] += 1
    if asked["n"] == int(kill_at):
        os.kill(os.getpid(), signal.SIGKILL)


if kind == "registry":
    real = registry.resolve

    def resolve(agent):
        if agent is AgentName(name):
            maybe_kill()
        return real(agent)

    registry.resolve = resolve
elif kind == "graph":  # a factory the graph calls when a policy bundle is wired
    real_factory = getattr(graph, name)

    def factory(*args, **kwargs):
        maybe_kill()
        return real_factory(*args, **kwargs)

    setattr(graph, name, factory)
elif kind in ("write", "txn"):
    # "write": die right after the nth write_* call of this agent has committed.
    # "txn": die inside the nth write transaction of this agent, after its statements ran and
    # before COMMIT (the process dies with the transaction open; SQLite rolls it back).
    target_agent = AgentName(name)
    inside = {"on": False}

    def wrap(fn):
        def method(self, *args, **kwargs):
            mine = self._agent is target_agent
            inside["on"] = mine and kind == "txn"
            try:
                result = fn(self, *args, **kwargs)
            finally:
                inside["on"] = False
            if mine and kind == "write":
                maybe_kill()
            return result

        return method

    for attr in dir(agent_writer.StoreAgentWriter):
        if attr.startswith("write_"):
            setattr(
                agent_writer.StoreAgentWriter,
                attr,
                wrap(getattr(agent_writer.StoreAgentWriter, attr)),
            )
    if kind == "txn":
        real_tx = db.transaction

        @contextlib.contextmanager
        def tx(conn):
            with real_tx(conn) as inner:
                yield inner
                if inside["on"]:
                    maybe_kill()

        db.transaction = tx
elif kind == "gate":  # the graph reached the gate; die before the job is marked SUCCEEDED
    real_complete = jobs.complete

    def complete(conn, job_id, **kwargs):
        if kwargs.get("status") == "SUCCEEDED":
            maybe_kill()
        return real_complete(conn, job_id, **kwargs)

    jobs.complete = complete
else:
    raise SystemExit("unknown kill kind " + kind)
bundle = policy_wiring.load_active_bundle() if with_bundle == "1" else None
conn = db.connect_and_migrate(database)
clock = FakeClock()
case_id = seed_case_from_bundle(conn, clock, build(scenario))
lifecycle.start_run(conn, clock, case_id, request_id="req-1")
worker.run_one_job(conn, clock, worker_id="worker-killed", policy_bundle=bundle)
print("COUNT", asked["n"])
"""


# Rows that a finished run leaves besides the contract payloads; no timestamp column (a recovery
# runs on another clock). `evidence` and `messages` are the ones a payload-only compare misses.
EXTRA_PAYLOADS = {
    "messages": "SELECT msg_id, frm, to_agent, kind, payload_json FROM messages",
    "evidence": "SELECT * FROM evidence",
    "risk_assessments": "SELECT payload_json FROM risk_assessments",
}
COUNTED_TABLES = (
    "metrics",
    "findings",
    "objections",
    "messages",
    "risk_assessments",
    "policy_results",
    "proposals",
    "cam_versions",
    "evidence",
    "runs",
    "jobs",
)
# RECORD_REPLACED subject refs are "<table>:<id>"; these are the tables whose rows carry ev_ids.
EV_ID_TABLES = {"findings": "finding_id", "metrics": "metric_id", "objections": "objection_id"}


def _replaced_ev_ids(conn: sqlite3.Connection) -> dict[str, tuple[str, ...]]:
    """Evidence ids of every record a RECORD_REPLACED names, read from the raw rows (SUPERSEDED
    ones included). It fails on a table or an id it cannot resolve, so it cannot pass vacuously."""
    refs = [
        r["subject_ref"]
        for r in conn.execute(
            "SELECT subject_ref FROM audit_log WHERE action = ? ORDER BY seq", ("RECORD_REPLACED",)
        )
    ]
    out: dict[str, tuple[str, ...]] = {}
    for ref in refs:
        table, _, record_id = ref.partition(":")
        if table not in EV_ID_TABLES or not record_id:
            raise AssertionError(f"harness cannot read the evidence ids of {ref!r}")
        id_column = EV_ID_TABLES[table]
        rows = [
            r["payload_json"]
            for r in conn.execute(f"SELECT {id_column}, payload_json FROM {table}")
            if r[id_column].startswith(record_id)  # the ref is cut at 64 characters
        ]
        if len(rows) != 1:
            raise AssertionError(f"{ref!r} names {len(rows)} rows, expected exactly one")
        out[ref] = tuple(json.loads(rows[0])["ev_ids"])
    return out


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
    replaced_events: int  # RECORD_REPLACED only
    policy_replaced_events: int  # POLICY_RESULTS_REPLACED
    replaced_ev_ids: dict[str, tuple[str, ...]]  # replaced finding -> its evidence ids
    chain_break: int | None
    job: tuple[str, int]  # (status, attempt)
    narrations: frozenset[str]
    job_count: int  # rows in `jobs`: a recovery must not add one
    job_open: int  # jobs still RUNNING or QUEUED
    run_completed: int  # RUN_COMPLETED events
    table_counts: dict[str, int]  # row counts of the run's tables, compared with the clean run


def kill_at(
    tmp: Path, scenario: str, where: AgentName | str, *, nth: int = 1, bundle: bool = False
) -> Killed:
    """SIGKILL the first worker when `where` is asked for the `nth` time: an agent (through
    `registry.resolve`) or `"graph:<factory>"` (a factory the graph calls when a policy bundle is
    wired). `bundle=True` runs the worker with the real policy bundle, as the live worker does."""
    target = f"registry:{where.value}" if isinstance(where, AgentName) else where
    database = tmp / f"killed-{scenario}-{target.replace(':', '-')}-{nth}-{int(bundle)}.db"
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}
    child = subprocess.run(
        [sys.executable, "-c", CHILD, str(database), scenario, target, str(nth), str(int(bundle))],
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


def recover(database: Path, *, workers: int = 1, bundle: bool = False) -> None:
    """The sweeper requeues the stuck job an hour later; a second worker runs it."""
    clock = FakeClock(datetime(2026, 12, 2, 21, 0, 0, tzinfo=UTC))
    active = policy_wiring.load_active_bundle() if bundle else None
    conn = db.connect_and_migrate(str(database))
    try:
        sweeper.run_once(conn, clock, abandoned_after_s=60, max_attempts=5)
        for n in range(workers):
            worker.run_one_job(conn, clock, worker_id=f"worker-recovered-{n}", policy_bundle=active)
    finally:
        conn.close()


def clean_run(tmp: Path, scenario: str, *, bundle: bool = False) -> Path:
    database = tmp / f"clean-{scenario}-{int(bundle)}.db"
    active = policy_wiring.load_active_bundle() if bundle else None
    conn = db.connect_and_migrate(str(database))
    try:
        clock = FakeClock()
        case_id = seed_case_from_bundle(conn, clock, build(scenario))
        lifecycle.start_run(conn, clock, case_id, request_id="req-1")
        worker.run_one_job(conn, clock, worker_id="worker-clean", policy_bundle=active)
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
        for name, query in EXTRA_PAYLOADS.items():
            payloads[name] = sorted(json.dumps(list(r)) for r in conn.execute(query))
        actions = [r["action"] for r in conn.execute("SELECT action FROM audit_log ORDER BY seq")]
        replaced_ev_ids = _replaced_ev_ids(conn)
        job = conn.execute("SELECT status, attempt FROM jobs").fetchone()
        status = lifecycle.get_status(conn, case_id)
        assert status is not None
        return Snapshot(
            status=status.status,
            payloads=payloads,
            audit_actions=actions,
            replaced_events=actions.count("RECORD_REPLACED"),
            policy_replaced_events=actions.count(POLICY_REPLACED),
            replaced_ev_ids=replaced_ev_ids,
            chain_break=audit_chain.verify_chain(conn),
            job=(job["status"], job["attempt"]),
            narrations=frozenset(t.narration for t in reader.transactions()),
            job_count=conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0],
            job_open=conn.execute(
                "SELECT COUNT(*) FROM jobs WHERE status IN ('RUNNING', 'QUEUED')"
            ).fetchone()[0],
            run_completed=actions.count("RUN_COMPLETED"),
            table_counts={
                t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in COUNTED_TABLES
            },
        )
    finally:
        conn.close()


def writes(agent: AgentName) -> str:
    """Kill target: right after the nth `write_*` call of this agent has committed."""
    return f"write:{agent.value}"


def txn(agent: AgentName) -> str:
    """Kill target: inside the nth write transaction of this agent, before COMMIT."""
    return f"txn:{agent.value}"


GATE = "gate:job"  # the graph is done and the case is at the gate; the job is not yet SUCCEEDED


def count_calls(tmp: Path, scenario: str, where: AgentName | str, *, bundle: bool = False) -> int:
    """How many times a kill target is reached in an uninterrupted run (`nth=0` never kills)."""
    killed = kill_at(tmp, scenario, where, nth=0, bundle=bundle)
    assert killed.returncode == 0, killed.output[-2000:]
    return int(killed.output.rsplit("COUNT", 1)[1].split()[0])


def assert_recovers(
    after: Snapshot, expected: Snapshot, killed_output: str, *, policy_replay: bool = True
) -> None:
    """A1 to A6 of the design note (decision 70) plus the checks that the K1 to K10 review asked
    for: an explicit final status, one job and one RUN_COMPLETED, no job left open, the same row
    counts in every table of the run, no second run. `policy_replay=False` leaves out the
    POLICY_RESULTS_REPLACED count (hardening 43), for the kills after Policy has written."""
    assert after.payloads == expected.payloads, "A1: the stored payloads differ from the clean run"
    assert after.replaced_events == expected.replaced_events, "A2: RECORD_REPLACED differs"
    assert after.replaced_ev_ids == expected.replaced_ev_ids, "A2: a replaced record's ev_ids moved"
    if policy_replay:
        assert after.policy_replaced_events == expected.policy_replaced_events, "A2: policy"
    assert after.chain_break is None, "A3: the audit chain does not verify"
    assert expected.status is CaseStatus.AWAITING_APPROVAL, expected.status
    assert after.status is CaseStatus.AWAITING_APPROVAL, f"A4: {after.status}"
    assert after.job == ("SUCCEEDED", 2), f"A5: {after.job}"
    assert (after.job_count, after.job_open) == (1, 0), f"A5: {after.job_count}, {after.job_open}"
    assert after.run_completed == 1, f"A5: {after.run_completed} RUN_COMPLETED"
    assert after.table_counts == expected.table_counts, "A1: row counts differ"
    assert after.table_counts["runs"] == 1, "a recovery must not start a second run"
    assert not [n for n in expected.narrations if n and n in killed_output], "A6: document text"


def clean_plus_one_requeue(clean_actions: list[str], got: list[str]) -> bool:
    """True if `got` is the clean audit sequence with exactly one `JOB_REQUEUED` inserted."""
    return any(
        [*clean_actions[:k], "JOB_REQUEUED", *clean_actions[k:]] == got
        for k in range(len(clean_actions) + 1)
    )
