"""L3: resume after a normal process exit, in a brand-new process.

Process A runs to the interrupt and exits. Process B (fresh interpreter, same SQLite
file, same thread id) resumes. PASS if B continues from human_review rather than
replaying intake/cash_flow/fraud.

Run: docker compose -f docker/docker-compose.yml run --rm --no-deps dev \
       python spikes/nikhil/langgraph/l3_restart.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))


def run_worker(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, os.path.join(HERE, "_worker.py"), *args],
        capture_output=True,
        text=True,
        timeout=120,
        cwd=HERE,
    )


def extract(proc: subprocess.CompletedProcess[str], prefix: str) -> dict | None:
    for line in proc.stdout.splitlines():
        if line.startswith(prefix):
            return json.loads(line[len(prefix) :].strip())
    return None


def main() -> int:
    workdir = os.environ.get("SPIKE_WORKDIR", tempfile.mkdtemp(prefix="spike-l3-"))
    thread = f"t-{uuid.uuid4().hex[:8]}"
    graph_db = f"{workdir}/l3.{thread}.graph.sqlite"
    effects_db = f"{workdir}/l3.{thread}.effects.sqlite"
    base = [
        "--db-graph",
        graph_db,
        "--db-effects",
        effects_db,
        "--thread",
        thread,
        "--durability",
        "sync",
    ]

    print(json.dumps({"experiment": "L3", "thread": thread, "workdir": workdir}))

    # ---------- process A: run to the interrupt, then exit ----------
    a = run_worker([*base, "--mode", "run"])
    a_state = extract(a, "WORKER_STATE")
    print(json.dumps({"process_A_rc": a.returncode, "state": a_state}))
    print("PROCESS_A_EXITED (interpreter is gone; checkpoints persist in SQLite)")

    # ---------- process B: fresh interpreter, resume ----------
    b = run_worker([*base, "--mode", "resume", "--value", "APPROVE"])
    b_state = extract(b, "WORKER_STATE")
    b_effects = extract(b, "WORKER_DONE")
    print(json.dumps({"process_B_rc": b.returncode, "state": b_state, "effects": b_effects}))

    attempts = (b_effects or {}).get("effects", {}).get("attempts", {})
    results = (b_effects or {}).get("effects", {}).get("results", {})
    integrity = (b_effects or {}).get("effects", {}).get("integrity")

    checks = {
        "A_stopped_at_human_review": (a_state or {}).get("next") == ["human_review"],
        "B_completed": (b_state or {}).get("next") == [],
        "B_final_steps_correct": (b_state or {}).get("steps")
        == ["intake", "cash_flow", "fraud", "human_review", "finalize"],
        "B_did_not_replay_earlier_nodes": all(
            attempts.get(n) == 1 for n in ("intake", "cash_flow", "fraud")
        ),
        "human_review_executed_twice_by_design": attempts.get("human_review") == 2,
        "single_result_row_per_node": sorted(results)
        == sorted(["intake", "cash_flow", "fraud", "human_review", "finalize"]),
        "finalize_attempts": attempts.get("finalize") == 1,
        "sqlite_integrity_ok": integrity == "ok",
    }
    verdict = all(checks.values())
    print("L3_CHECKS " + json.dumps(checks, default=str))
    print("L3_RESULT " + json.dumps({"attempts": attempts, "PASS": verdict}, default=str))
    return 0 if verdict else 1


if __name__ == "__main__":
    raise SystemExit(main())
