"""L11: is the put_writes -> put persistence order enforced under durability="sync"?

Issue #8039 claims: a completed task's pending writes (checkpointer.put_writes) and
the superseding checkpoint (checkpointer.put) are both submitted to the shared
background executor with no ordering edge, so a crash inside put() may find the
writes not yet durable. Consequence: resume re-executes the node (duplicate side
effect) instead of replaying its writes (exactly-once).

This is a DIFFERENT crash window from L4, which kills the process inside the node
before put_writes is even submitted. Here the node has finished; only the two saver
calls are in flight, so the two calls are the only thing measured.

The boundary is defined by the saver itself, not guessed from step numbers:

    "open write" = put_writes has been entered and has not yet returned (i.e. its
    transaction has not committed).

Two measurements:

  A. ORDERING PROBE (no crash). Record a timeline and report every put:enter that
     happened while a write was still open. Under an enforced order this count is
     zero in every mode, including the adversarial ones.

  B. CONSEQUENCE PROBE (crash exactly at that boundary, then resume in a fresh
     process). The saver SIGKILLs the process on the first put entered with an open
     write. A fresh process then resumes; the effect log shows whether the node ran
     once (its writes were durable -> replayed) or twice (not durable -> re-executed).

Modes force each interleaving on any host:
  natural       - no artificial delay, OS scheduling decides
  writes-delay  - make put win the race (the losing schedule for durability)
  put-delay     - make writes win the race

Run: docker compose -f docker/docker-compose.yml run --rm --no-deps dev \\
       python spikes/nikhil/langgraph/l11_persistence_order.py
"""

from __future__ import annotations

import asyncio
import inspect
import json
import os
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time

import aiosqlite
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import END, START, StateGraph

HERE = os.path.dirname(os.path.abspath(__file__))
STEPS = 3
TRIALS = 2
MODES = ("natural", "writes-delay", "put-delay")
DELAYS = {"natural": (0.0, 0.0), "writes-delay": (0.08, 0.0), "put-delay": (0.0, 0.08)}


# --------------------------------------------------------------------------- #
# Instrumented saver
# --------------------------------------------------------------------------- #
def log(path: str, event: str, **fields) -> None:
    rec = {"t": time.monotonic_ns(), "pid": os.getpid(), "event": event, **fields}
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")
        fh.flush()
        os.fsync(fh.fileno())


class ProbeSaver(AsyncSqliteSaver):
    """AsyncSqliteSaver that records the two calls that race in issue #8039."""

    def __init__(
        self,
        conn,
        timeline: str,
        *,
        writes_delay: float = 0.0,
        put_delay: float = 0.0,
        crash_on_open_write: bool = False,
    ) -> None:
        super().__init__(conn)
        self._timeline = timeline
        self._writes_delay = writes_delay
        self._put_delay = put_delay
        self._crash_on_open_write = crash_on_open_write
        self._open: set[str] = set()

    async def aput_writes(self, config, writes, task_id, task_path=""):
        channels = [c for c, _ in writes]
        self._open.add(task_id)
        log(self._timeline, "put_writes:enter", task_id=task_id, channels=channels)
        if self._writes_delay:
            await asyncio.sleep(self._writes_delay)
        r = await super().aput_writes(config, writes, task_id, task_path)
        self._open.discard(task_id)
        log(self._timeline, "put_writes:exit", task_id=task_id, channels=channels)
        return r

    async def aput(self, config, checkpoint, metadata, new_versions):
        open_now = sorted(self._open)
        log(self._timeline, "put:enter", step=(metadata or {}).get("step"), open_writes=open_now)
        if self._crash_on_open_write and open_now:
            log(self._timeline, "put:crash", open_writes=open_now)
            os.kill(os.getpid(), signal.SIGKILL)  # no commit, no cleanup
        if self._put_delay:
            await asyncio.sleep(self._put_delay)
        r = await super().aput(config, checkpoint, metadata, new_versions)
        log(self._timeline, "put:exit", step=(metadata or {}).get("step"))
        return r


# --------------------------------------------------------------------------- #
# Graph: ordinary channel writes only (NOT a DeltaChannel) - the #8039 case
# --------------------------------------------------------------------------- #
def effects_path(workdir: str) -> str:
    return os.path.join(workdir, "effects.jsonl")


def record_effect(workdir: str, name: str) -> None:
    with open(effects_path(workdir), "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"effect": name}) + "\n")
        fh.flush()
        os.fsync(fh.fileno())


def build(workdir: str, saver):
    def make(name: str):
        def _node(state: dict) -> dict:
            record_effect(workdir, name)  # the side effect that must not duplicate
            return {"sent": state["sent"] + 1, "log": [name]}

        return _node

    def cont(state: dict) -> str:
        return "again" if state["sent"] < STEPS else "done"

    g = StateGraph(dict)
    for i in range(1, STEPS + 1):
        g.add_node(f"step{i}", make(f"step{i}"))
    g.add_edge(START, "step1")
    for i in range(1, STEPS):
        g.add_edge(f"step{i}", f"step{i + 1}")
    g.add_conditional_edges(f"step{STEPS}", cont, {"again": f"step{STEPS}", "done": END})
    return g.compile(checkpointer=saver)


async def drive(
    workdir: str,
    *,
    timeline: str,
    writes_delay: float = 0.0,
    put_delay: float = 0.0,
    crash_on_open_write: bool = False,
    resume: bool = False,
) -> int:
    conn = await aiosqlite.connect(os.path.join(workdir, "state.db"))
    try:
        saver = ProbeSaver(
            conn,
            timeline,
            writes_delay=writes_delay,
            put_delay=put_delay,
            crash_on_open_write=crash_on_open_write,
        )
        # 3.1.3 exposes only the sync setup(); it talks to aiosqlite's own thread,
        # so it must not be invoked on the event-loop thread.
        if inspect.iscoroutinefunction(saver.setup):
            await saver.setup()
        else:
            await asyncio.get_running_loop().run_in_executor(None, saver.setup)
        graph = build(workdir, saver)
        cfg = {"configurable": {"thread_id": "t1"}}
        await graph.ainvoke(None if resume else {"sent": 0, "log": []}, cfg, durability="sync")
    finally:
        await conn.close()
    return 0


# --------------------------------------------------------------------------- #
# Measurements
# --------------------------------------------------------------------------- #
def read_timeline(path: str) -> list[dict]:
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def ordering(events: list[dict]) -> dict:
    """Walk the timeline: every put entered while a write was still open violates order."""
    open_writes: set[str] = set()
    violations = []
    for e in events:
        if e["event"] == "put_writes:enter":
            open_writes.add(e["task_id"])
        elif e["event"] == "put_writes:exit":
            open_writes.discard(e["task_id"])
        elif e["event"] == "put:enter" and open_writes:
            violations.append({"step": e.get("step"), "open_writes": sorted(open_writes)})
    return {
        "put_entered_with_open_write": len(violations),
        "violations": violations[:5],
        "order_enforced": not violations,
    }


def count_effects(workdir: str) -> dict:
    p = effects_path(workdir)
    counts: dict[str, int] = {}
    if os.path.exists(p):
        with open(p, encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    name = json.loads(line)["effect"]
                    counts[name] = counts.get(name, 0) + 1
    return counts


def db_snapshot(workdir: str) -> dict:
    db = os.path.join(workdir, "state.db")
    if not os.path.exists(db):
        return {"exists": False}
    con = sqlite3.connect(db)
    try:
        tables = {
            r[0]
            for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        out: dict = {"exists": True, "tables": sorted(tables)}
        if "checkpoints" in tables:
            out["checkpoints"] = con.execute("SELECT count(*) FROM checkpoints").fetchone()[0]
        if "checkpoint_writes" in tables:
            out["write_rows"] = con.execute("SELECT count(*) FROM checkpoint_writes").fetchone()[0]
        out["integrity"] = con.execute("PRAGMA integrity_check").fetchone()[0]
        return out
    finally:
        con.close()


def run_child(workdir: str, **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, os.path.abspath(__file__), "--child", workdir, json.dumps(kwargs)],
        capture_output=True,
        text=True,
        timeout=300,
        cwd=HERE,
    )


def probe_ordering(workdir: str, mode: str) -> dict:
    d = os.path.join(workdir, f"order-{mode}")
    os.makedirs(d, exist_ok=True)
    tl = os.path.join(d, "timeline.jsonl")
    wd, pd = DELAYS[mode]
    p = run_child(d, timeline=tl, writes_delay=wd, put_delay=pd)
    events = read_timeline(tl)
    o = ordering(events)
    return {
        "mode": mode,
        "rc": p.returncode,
        "stderr": p.stderr[-300:] if p.returncode != 0 else "",
        **o,
        "effects": count_effects(d),
        "timeline": " -> ".join(
            f"{e['event']}({e.get('step')}{'|open' if e.get('open_writes') else ''})"
            for e in events
        )[:600],
    }


def probe_crash(workdir: str, mode: str, trial: int) -> dict:
    d = os.path.join(workdir, f"crash-{mode}-{trial}")
    os.makedirs(d, exist_ok=True)
    tl = os.path.join(d, "timeline.jsonl")
    wd, pd = DELAYS[mode]

    start = run_child(d, timeline=tl, writes_delay=wd, put_delay=pd, crash_on_open_write=True)
    at_crash = db_snapshot(d)
    effects_crash = count_effects(d)
    o = ordering(read_timeline(tl))

    resume_tl = os.path.join(d, "timeline-resume.jsonl")
    rec = run_child(d, timeline=resume_tl, resume=True)
    effects_resume = count_effects(d)

    duplicated = {k: v for k, v in effects_resume.items() if v > 1}
    return {
        "mode": mode,
        "trial": trial,
        "crashed_at_boundary": start.returncode == -signal.SIGKILL,
        "start_rc": start.returncode,
        "start_stderr": start.stderr[-300:] if start.returncode not in (0, -signal.SIGKILL) else "",
        "put_entered_with_open_write": o["put_entered_with_open_write"],
        "db_at_crash": at_crash,
        "effects_at_crash": effects_crash,
        "resume_rc": rec.returncode,
        "effects_after_resume": effects_resume,
        "re_executed": duplicated,
        "exactly_once": len(effects_resume) == STEPS and not duplicated,
    }


def main() -> int:
    if len(sys.argv) >= 4 and sys.argv[1] == "--child":
        asyncio.run(drive(sys.argv[2], **json.loads(sys.argv[3])))
        return 0

    workdir = os.environ.get("SPIKE_WORKDIR", tempfile.mkdtemp(prefix="spike-l11-"))
    print(
        json.dumps(
            {
                "experiment": "L11",
                "steps": STEPS,
                "durability": "sync",
                "channels": "ordinary (not DeltaChannel)",
                "workdir": workdir,
            }
        ),
        flush=True,
    )

    print("\n--- A. ordering probe: does put ever begin while a write is open? ---")
    order_results = {}
    for mode in MODES:
        r = probe_ordering(workdir, mode)
        order_results[mode] = r
        print(
            "L11_ORDER "
            + json.dumps(
                {
                    k: r[k]
                    for k in (
                        "mode",
                        "rc",
                        "order_enforced",
                        "put_entered_with_open_write",
                        "effects",
                    )
                }
            ),
            flush=True,
        )
        if r["rc"] != 0:
            print("   STDERR " + r["stderr"], flush=True)
        print("   " + r["timeline"], flush=True)

    print("\n--- B. consequence probe: SIGKILL at that boundary, then resume ---")
    crash_results = []
    for mode in MODES:
        for trial in range(1, TRIALS + 1):
            r = probe_crash(workdir, mode, trial)
            crash_results.append(r)
            print(
                "L11_CRASH "
                + json.dumps(
                    {
                        k: r[k]
                        for k in (
                            "mode",
                            "trial",
                            "crashed_at_boundary",
                            "put_entered_with_open_write",
                            "db_at_crash",
                            "effects_at_crash",
                            "effects_after_resume",
                            "re_executed",
                            "exactly_once",
                        )
                    }
                ),
                flush=True,
            )

    by_mode = {
        m: {
            "runs": TRIALS,
            "crashed": [
                r["trial"] for r in crash_results if r["mode"] == m and r["crashed_at_boundary"]
            ],
            "duplicate_effect": [
                r["trial"] for r in crash_results if r["mode"] == m and r["re_executed"]
            ],
            "exactly_once": [
                r["trial"] for r in crash_results if r["mode"] == m and r["exactly_once"]
            ],
        }
        for m in MODES
    }
    summary = {
        "order_enforced_all_modes": all(r["order_enforced"] for r in order_results.values()),
        "put_with_open_write_by_mode": {
            m: r["put_entered_with_open_write"] for m, r in order_results.items()
        },
        "by_mode": by_mode,
        "any_duplicate_effect": any(r["re_executed"] for r in crash_results),
    }
    print("\nL11_SUMMARY " + json.dumps(summary), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
