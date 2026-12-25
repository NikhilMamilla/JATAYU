"""W3-SW-02 chaos suite harness (design: docs/architecture/benchmarks/chaos_suite_design.md).

A worker process is SIGKILLed at a chosen point of the graph, from outside the code under test:
the child replaces `registry.resolve` with a wrapper that kills the process when a given agent
is asked for (the technique of `tests/orchestrator/test_kill9_recovery.py`). A sweeper then
requeues the job, a second worker runs it, and the result is compared with a clean, uninterrupted
run of the same case (assertions A1 to A6 of the design note, section 3).

Development seed 1 only. Never a hold-out seed."""

from __future__ import annotations

import contextlib
import io
import json
import logging
import os
import re
import signal
import sqlite3
import subprocess
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import structlog
from synthetic.generator.bundle import CaseBundle
from synthetic.renderers.bank_statement import inr
from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle

from saakshya.contracts.enums import AgentName, CaseStatus
from saakshya.contracts.ports import IngestionIssue, IngestionReport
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
import contextlib, os, signal, sqlite3, sys, threading
from datetime import datetime
from tests.chaos.harness import build, ingest_for
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle
from saakshya.contracts.enums import AgentName
from saakshya.orchestrator import graph, policy_wiring, registry, worker
from saakshya.store import agent_writer, db, jobs, lifecycle

database, scenario, target, kill_at, with_bundle = sys.argv[1:6]
kind, name = target.split(":")
asked = {"n": 0}

# A paused (SIGSTOP) process must not hold SQLite's write lock: another thread of this worker could be inside
# its write transaction when the signal lands, and the sweeper would then meet "database is locked". Every write
# transaction runs inside write_gate, and the signal is sent inside it too, so the process stops between writes.
write_gate = threading.RLock()
real_transaction = db.transaction


@contextlib.contextmanager
def gated_transaction(conn):
    with write_gate:
        with real_transaction(conn) as inner:
            yield inner


db.transaction = gated_transaction


def maybe_kill():
    asked["n"] += 1
    if asked["n"] == int(kill_at):
        with write_gate:
            # "stop" pauses the process (SIGSTOP); the test resumes it later (K14)
            os.kill(os.getpid(), signal.SIGSTOP if os.environ.get("CHAOS_ACTION") == "stop" else signal.SIGKILL)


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
elif kind in ("said", "saying"):
    # "said": die right after the message with this code is stored. "saying": die before its commit.
    real_write = agent_writer.StoreAgentWriter.write_message
    real_insert = agent_writer.messages.insert_message

    def write_message(self, message):
        real_write(self, message)
        if kind == "said" and message.code == name:
            maybe_kill()

    def insert_message(conn, case_id, run_no, message, *, at):
        done = real_insert(conn, case_id, run_no, message, at=at)
        if kind == "saying" and message.code == name:
            maybe_kill()
        return done

    agent_writer.StoreAgentWriter.write_message = write_message
    agent_writer.messages.insert_message = insert_message
elif kind == "gate":  # the graph reached the gate; die before the job is marked SUCCEEDED
    real_complete = jobs.complete

    def complete(conn, job_id, **kwargs):
        if kwargs.get("status") == "SUCCEEDED":
            maybe_kill()
        return real_complete(conn, job_id, **kwargs)

    jobs.complete = complete
elif kind == "lock":  # hold a real write lock from a second connection at the nth write
    target_agent = AgentName(name)
    held = []

    def lock_wrap(fn):
        def method(self, *args, **kwargs):
            if self._agent is target_agent:
                asked["n"] += 1
                if asked["n"] == int(kill_at):
                    other = sqlite3.connect(database, isolation_level=None)
                    other.execute("BEGIN IMMEDIATE")
                    held.append(other)
            try:
                return fn(self, *args, **kwargs)
            finally:  # the lock is held past the busy timeout of this one write, then released
                while held:
                    held.pop().close()

        return method

    for attr in dir(agent_writer.StoreAgentWriter):
        if attr.startswith("write_"):
            setattr(
                agent_writer.StoreAgentWriter,
                attr,
                lock_wrap(getattr(agent_writer.StoreAgentWriter, attr)),
            )
else:
    raise SystemExit("unknown kill kind " + kind)
bundle = policy_wiring.load_active_bundle() if with_bundle == "1" else None
conn = db.connect_and_migrate(database)
now = os.environ.get("CHAOS_NOW")
clock = FakeClock(datetime.fromisoformat(now)) if now else FakeClock()
if os.environ.get("CHAOS_EXISTING") != "1":  # K15 runs the later attempts on the existing store
    case_id = seed_case_from_bundle(conn, clock, build(scenario))
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
heartbeat = database if os.environ.get("CHAOS_HEARTBEAT") else None
result = worker.run_one_job(
    conn,
    clock,
    worker_id=os.environ.get("CHAOS_WORKER", "worker-killed"),
    policy_bundle=bundle,
    ingest=ingest_for(scenario),
    heartbeat_database=heartbeat,
    heartbeat_interval_s=0.2,
)
print("RESULT", result)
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
# RECORD_REPLACED subject refs are "<table>:<id>"; for each table whose rows carry evidence ids:
# the id column and the payload field (a metric keeps them under `input_ev_ids`).
EV_ID_TABLES = {
    "findings": ("finding_id", "ev_ids"),
    "metrics": ("metric_id", "input_ev_ids"),
    "objections": ("objection_id", "ev_ids"),
}


def replaced_ev_ids(conn: sqlite3.Connection) -> dict[str, tuple[str, ...]]:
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
        id_column, ev_field = EV_ID_TABLES[table]
        rows = [
            r["payload_json"]
            for r in conn.execute(f"SELECT {id_column}, payload_json FROM {table}")
            if r[id_column].startswith(record_id)  # the ref is cut at 64 characters
        ]
        if len(rows) != 1:
            raise AssertionError(f"{ref!r} names {len(rows)} rows, expected exactly one")
        out[ref] = tuple(json.loads(rows[0])[ev_field])
    return out


class RowInDoubt:
    """An ingest port that read nothing new and reports that one bank row does not add up."""

    def __init__(self, ev_id: str) -> None:
        self.ev_id = ev_id

    def ingest_case(self, case_id: str, run_no: int) -> IngestionReport:
        params = {"break_kind": "ROW", "stated_paise": 5, "computed_paise": 4, "diff_paise": 1}
        issue = IngestionIssue(
            doc_id="DOC-X", code="BALANCE_BREAK", params=params, ev_ids=(self.ev_id,)
        )
        return IngestionReport(case_id=case_id, run_no=run_no, quality=(issue,))


def ingest_for(scenario: str) -> RowInDoubt | None:
    """`A_ROW` is scenario A whose first credit does not add up; every other scenario reads no file."""
    if scenario != "A_ROW":
        return None
    rows = build(scenario).bank_statements[0].transactions
    return RowInDoubt(next(t.ev_id for t in rows if t.direction == "CR"))


def build(scenario: str) -> CaseBundle:
    if scenario in ("A", "A_ROW"):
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
    amounts: frozenset[str]  # A6: every printable form of each document amount (6+ chars)
    job_count: int  # rows in `jobs`: a recovery must not add one
    job_open: int  # jobs still RUNNING or QUEUED
    run_completed: int  # RUN_COMPLETED events
    table_counts: dict[str, int]  # row counts of the run's tables, compared with the clean run


AMOUNT_MIN_CHARS = 6
"""A6: shorter amount forms ("50.00", "5000") are left out; they would match by chance."""
_NOT_BEFORE = r"(?<![0-9A-Za-z_.,\-])"
_NOT_AFTER = r"(?![0-9A-Za-z_]|[.,][0-9])"


def document_amounts(paise_values: Iterable[int]) -> frozenset[str]:
    """A6: every form in which a log line could print a document amount: Indian grouping as the
    statements print it (`1,23,456.78`), Western grouping, plain rupees and the raw paise."""
    forms: set[str] = set()
    for value in paise_values:
        paise = abs(value)
        rupees, rest = divmod(paise, 100)
        for form in (inr(paise), f"{rupees:,}.{rest:02d}", f"{rupees}.{rest:02d}", str(paise)):
            if len(form) >= AMOUNT_MIN_CHARS:
                forms.add(form)
    return frozenset(forms)


def document_text_in(text: str, narrations: frozenset[str], amounts: frozenset[str]) -> list[str]:
    """A6: the narrations and amounts that appear in `text`. An amount counts only as a whole
    token, not inside a longer number, a hash or an id."""
    found = [n for n in sorted(narrations) if n and n in text]
    found += [
        a for a in sorted(amounts) if re.search(_NOT_BEFORE + re.escape(a) + _NOT_AFTER, text)
    ]
    return found


@contextlib.contextmanager
def captured() -> Iterator[io.StringIO]:
    """A6, "any log": what the in-process recovery (sweeper and worker) logs or prints. structlog
    events are captured with their key-values; stdlib logging and plain prints go to the same
    buffer."""
    out = io.StringIO()
    handler = logging.StreamHandler(out)
    handler.setFormatter(logging.Formatter("%(name)s %(levelname)s %(message)s"))
    root = logging.getLogger()
    level = root.level
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    try:
        with (
            structlog.testing.capture_logs() as events,
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(out),
        ):
            try:
                yield out
            finally:
                for event in events:
                    out.write(json.dumps(event, default=str, sort_keys=True) + "\n")
    finally:
        root.removeHandler(handler)
        root.setLevel(level)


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


def recover(
    database: Path, *, workers: int = 1, bundle: bool = False, ingest: RowInDoubt | None = None
) -> str:
    """The sweeper requeues the stuck job an hour later; a second worker runs it. Returns what the
    sweeper and the worker logged or printed (A6)."""
    clock = FakeClock(datetime(2026, 12, 2, 21, 0, 0, tzinfo=UTC))
    active = policy_wiring.load_active_bundle() if bundle else None
    conn = db.connect_and_migrate(str(database))
    try:
        with captured() as out:
            sweeper.run_once(conn, clock, abandoned_after_s=60, max_attempts=5)
            for n in range(workers):
                worker.run_one_job(
                    conn,
                    clock,
                    worker_id=f"worker-recovered-{n}",
                    policy_bundle=active,
                    ingest=ingest,
                )
    finally:
        conn.close()
    return out.getvalue()


def clean_run(tmp: Path, scenario: str, *, bundle: bool = False) -> Path:
    database = tmp / f"clean-{scenario}-{int(bundle)}.db"
    active = policy_wiring.load_active_bundle() if bundle else None
    conn = db.connect_and_migrate(str(database))
    try:
        clock = FakeClock()
        case_id = seed_case_from_bundle(conn, clock, build(scenario))
        lifecycle.start_run(conn, clock, case_id, request_id="req-1")
        worker.run_one_job(
            conn,
            clock,
            worker_id="worker-clean",
            policy_bundle=active,
            ingest=ingest_for(scenario),
        )
    finally:
        conn.close()
    return database


def snapshot(database: Path) -> Snapshot:
    conn = db.connect_and_migrate(str(database))
    try:
        case_id = conn.execute("SELECT case_id FROM jobs").fetchone()["case_id"]
        reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
        txns = reader.transactions()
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
        replaced = replaced_ev_ids(conn)
        job = conn.execute("SELECT status, attempt FROM jobs").fetchone()
        status = lifecycle.get_status(conn, case_id)
        assert status is not None
        return Snapshot(
            status=status.status,
            payloads=payloads,
            audit_actions=actions,
            replaced_events=actions.count("RECORD_REPLACED"),
            policy_replaced_events=actions.count(POLICY_REPLACED),
            replaced_ev_ids=replaced,
            chain_break=audit_chain.verify_chain(conn),
            job=(job["status"], job["attempt"]),
            narrations=frozenset(t.narration for t in txns),
            amounts=document_amounts(
                [t.amount_paise for t in txns]
                + [t.balance_after_paise for t in txns if t.balance_after_paise is not None]
            ),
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
    after: Snapshot,
    expected: Snapshot,
    killed_output: str,
    *,
    policy_replay: bool = True,
    recovery_output: str = "",
) -> None:
    """A1 to A6 of the design note (decision 70) plus the checks that the K1 to K10 review asked
    for: an explicit final status, one job and one RUN_COMPLETED, no job left open, the same row
    counts in every table of the run, no second run. `policy_replay=False` leaves out the
    POLICY_RESULTS_REPLACED count (hardening 43), for the kills after Policy has written. A6 searches
    the killed process's output and `recovery_output` (what `recover` returns) for every narration
    and every document amount; the message names only how many were found, never the text."""
    assert after.payloads == expected.payloads, "A1: the stored payloads differ from the clean run"
    assert after.replaced_events == expected.replaced_events, "A2: RECORD_REPLACED differs"
    assert after.replaced_ev_ids == expected.replaced_ev_ids, "A2: a replaced record's ev_ids moved"
    if policy_replay:
        assert after.policy_replaced_events == expected.policy_replaced_events, "A2: policy"
    assert after.chain_break is None, "A3: the audit chain does not verify"
    assert "RUN_FAILED" not in after.audit_actions, "a recovery must not fail the run"
    assert expected.status is CaseStatus.AWAITING_APPROVAL, expected.status
    assert after.status is CaseStatus.AWAITING_APPROVAL, f"A4: {after.status}"
    assert after.job == ("SUCCEEDED", 2), f"A5: {after.job}"
    assert (after.job_count, after.job_open) == (1, 0), f"A5: {after.job_count}, {after.job_open}"
    assert after.run_completed == 1, f"A5: {after.run_completed} RUN_COMPLETED"
    assert after.table_counts == expected.table_counts, "A1: row counts differ"
    assert after.table_counts["runs"] == 1, "a recovery must not start a second run"
    leaked = document_text_in(
        killed_output + recovery_output,
        expected.narrations | after.narrations,
        expected.amounts | after.amounts,
    )
    assert not leaked, f"A6: document text in the output or the logs: {len(leaked)} item(s)"


def clean_plus_one_requeue(clean_actions: list[str], got: list[str]) -> bool:
    """True if `got` is the clean audit sequence with exactly one `JOB_REQUEUED` inserted."""
    return any(
        [*clean_actions[:k], "JOB_REQUEUED", *clean_actions[k:]] == got
        for k in range(len(clean_actions) + 1)
    )


T0 = datetime(2026, 12, 2, 21, 0, 0, tzinfo=UTC)  # where `recover` puts the sweeper's clock


def _child_env(**extra: str) -> dict[str, str]:
    return {**os.environ, "PYTHONPATH": os.pathsep.join(p for p in sys.path if p), **extra}


def _child_args(database: Path, scenario: str, target: str, nth: int, bundle: bool) -> list[str]:
    return [
        sys.executable,
        "-c",
        CHILD,
        str(database),
        scenario,
        target,
        str(nth),
        str(int(bundle)),
    ]


def sweep_at(database: Path, now: datetime, *, max_attempts: int = 5) -> str:
    """One sweep at `now`. Returns what the sweeper logged or printed (A6)."""
    conn = db.connect_and_migrate(str(database))
    try:
        with captured() as out:
            sweeper.run_once(conn, FakeClock(now), abandoned_after_s=60, max_attempts=max_attempts)
    finally:
        conn.close()
    return out.getvalue()


def job_status(database: Path) -> str:
    conn = db.connect_and_migrate(str(database))
    try:
        return str(conn.execute("SELECT status FROM jobs").fetchone()["status"])
    finally:
        conn.close()


def kill_every_attempt(
    tmp: Path, scenario: str, where: AgentName, *, max_attempts: int = 3
) -> tuple[Path, int]:
    """K15: the same SIGKILL on every attempt until the sweeper gives up. Returns the store and
    the number of kills. A6 holds over every killed attempt's output and every sweep's logs."""
    killed = kill_at(tmp, scenario, where)
    assert killed.returncode == -9, killed.output[-2000:]
    now, kills, outputs = T0, 1, [killed.output]
    for _ in range(max_attempts + 1):
        outputs.append(sweep_at(killed.database, now, max_attempts=max_attempts))
        if job_status(killed.database) == "ABANDONED":
            snap = snapshot(killed.database)
            leaked = document_text_in("\n".join(outputs), snap.narrations, snap.amounts)
            assert not leaked, f"A6: document text in the output or the logs: {len(leaked)} item(s)"
            return killed.database, kills
        again = subprocess.run(
            _child_args(killed.database, scenario, f"registry:{where.value}", 1, False),
            cwd=REPO,
            env=_child_env(CHAOS_EXISTING="1", CHAOS_NOW=(now + timedelta(seconds=5)).isoformat()),
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
        assert again.returncode == -9, (again.stdout + again.stderr)[-2000:]
        outputs.append(again.stdout + again.stderr)
        kills += 1
        now += timedelta(hours=1)
    raise AssertionError("the job was not abandoned")


def pause_and_resume(
    tmp: Path, scenario: str, where: AgentName, *, bundle: bool = False
) -> tuple[Path, str]:
    """K14: the first worker is paused (SIGSTOP) when `where` is asked for; the sweeper requeues
    the job and a second worker finishes it; then the first worker is resumed (SIGCONT) and runs
    to its end. Returns the store and what the resumed process printed, followed by what the
    in-process recovery logged (A6 searches both)."""
    database = tmp / f"paused-{scenario}-{where.value}.db"
    child = subprocess.Popen(
        _child_args(database, scenario, f"registry:{where.value}", 1, bundle),
        cwd=REPO,
        env=_child_env(CHAOS_ACTION="stop", CHAOS_HEARTBEAT="1"),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    _, status = os.waitpid(child.pid, os.WUNTRACED)
    assert os.WIFSTOPPED(status), "the first worker did not stop where it was asked to"
    recovery = recover(database, bundle=bundle)
    os.kill(child.pid, signal.SIGCONT)
    output, _ = child.communicate(timeout=180)
    return database, output + recovery


def start_new_run(database: Path) -> CaseStatus:
    """A new run on a case that ended AGENT_FAILED or INTERRUPTED. Returns the case status right
    after it starts. It does not run a worker: a seeded case has no documents for the new run (a
    real one re-ingests its uploads), so a worker would only stop at NEEDS_DOCS."""
    conn = db.connect_and_migrate(str(database))
    try:
        case_id = conn.execute("SELECT case_id FROM jobs").fetchone()["case_id"]
        lifecycle.start_run(conn, FakeClock(T0 + timedelta(hours=2)), case_id, request_id="req-2")
        status = lifecycle.get_status(conn, case_id)
        assert status is not None
        return status.status
    finally:
        conn.close()
