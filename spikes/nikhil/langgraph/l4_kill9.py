"""L4: kill -9 a worker mid-node, restart, recover, then complete. N randomised runs.

The fraud node records a non-idempotent attempt, prints ENTER:fraud, then sleeps. The
parent SIGKILLs the process during that sleep, so the node's side effect is written but
its checkpoint is not. Correct recovery therefore means:

  1. the graph resumes from the last good checkpoint (intake, cash_flow not replayed);
  2. fraud is re-executed - acceptable ONLY because its write is idempotent;
  3. automation continues to the human_review gate and stops there;
  4. a later officer resume completes the run, with exactly one result row per node;
  5. no database corruption at any point.

Kill criterion (master prompt): 20/20 recover without lost state and without a corrupted
database, for durability="sync".

Iterations are independent (own thread id, own DB pair) and run in a small thread pool,
because importing the checkpointer costs ~17 s per process on this host.

Run: docker compose -f docker/docker-compose.yml run --rm --no-deps dev \
       python spikes/nikhil/langgraph/l4_kill9.py --runs 20 --durability sync --parallel 4
"""

from __future__ import annotations

import argparse
import json
import os
import random
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
FRAUD_SLEEP = 1.5
PRINT_LOCK = threading.Lock()


def read_until(proc: subprocess.Popen[str], token: str, timeout: float = 60.0) -> list[str]:
    seen: list[str] = []
    deadline = time.time() + timeout
    while time.time() < deadline:
        line = proc.stdout.readline() if proc.stdout else ""
        if not line:  # EOF: the child died before reaching the token
            return seen
        seen.append(line.rstrip())
        if token in line:
            return seen
    return seen


def emit(label: str, payload: dict) -> None:
    with PRINT_LOCK:
        print(label + " " + json.dumps(payload), flush=True)


def run_once(index: int, durability: str, workdir: str, seed: int) -> dict:
    rng = random.Random(seed + index)
    thread = f"l4-{index}-{uuid.uuid4().hex[:6]}"
    graph_db = f"{workdir}/l4.{thread}.graph.sqlite"
    effects_db = f"{workdir}/l4.{thread}.effects.sqlite"
    base = [
        "--db-graph",
        graph_db,
        "--db-effects",
        effects_db,
        "--thread",
        thread,
        "--durability",
        durability,
    ]
    t0 = time.time()

    # ---------- run and SIGKILL mid-node ----------
    proc = subprocess.Popen(
        [
            sys.executable,
            os.path.join(HERE, "_worker.py"),
            *base,
            "--mode",
            "run",
            "--fraud-sleep",
            str(FRAUD_SLEEP),
            "--marker",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=HERE,
    )
    seen = read_until(proc, "ENTER:fraud")
    entered = any("ENTER:fraud" in s for s in seen)
    delay = rng.uniform(0.05, FRAUD_SLEEP - 0.15)
    time.sleep(delay)
    proc.kill()  # SIGKILL == kill -9
    rc = proc.wait(timeout=60)
    t_kill = round(time.time() - t0, 2)

    # ---------- one recovery process: resume to the gate, then complete ----------
    t1 = time.time()
    rec = subprocess.run(
        [
            sys.executable,
            os.path.join(HERE, "_worker.py"),
            *base,
            "--mode",
            "recover",
            "--value",
            "APPROVE",
        ],
        capture_output=True,
        text=True,
        timeout=300,
        cwd=HERE,
    )
    t_recover = round(time.time() - t1, 2)

    gate = final = effects = None
    for line in rec.stdout.splitlines():
        if line.startswith("WORKER_RECOVER "):
            gate = json.loads(line[len("WORKER_RECOVER ") :])
        elif line.startswith("WORKER_STATE "):
            final = json.loads(line[len("WORKER_STATE ") :])
        elif line.startswith("WORKER_DONE "):
            effects = json.loads(line[len("WORKER_DONE ") :])["effects"]

    effects = effects or {}
    attempts = effects.get("attempts", {})
    results = effects.get("results", {})

    checks = {
        "entered_fraud_before_kill": entered,
        "kill_was_sigkill": rc == -9,
        "recovered_to_gate": (gate or {}).get("next") == ["human_review"],
        "earlier_nodes_not_replayed": attempts.get("intake") == 1
        and attempts.get("cash_flow") == 1,
        "fraud_re_executed_and_wrote_once": (attempts.get("fraud") or 0) >= 1
        and results.get("fraud") == "fraud-ok",
        "completed_after_officer_resume": (final or {}).get("next") == []
        and (final or {}).get("status") == "DECIDED",
        "final_steps_complete": (final or {}).get("steps")
        == ["intake", "cash_flow", "fraud", "human_review", "finalize"],
        "exactly_five_result_rows": len(results) == 5,
        "sqlite_integrity_ok": effects.get("integrity") == "ok",
    }

    r = {
        "run": index,
        "PASS": all(checks.values()),
        "kill_delay_s": round(delay, 3),
        "fraud_attempts": attempts.get("fraud"),
        "re_executed": (attempts.get("fraud") or 0) > 1,
        "attempts": attempts,
        "timing_s": {"to_kill": t_kill, "recover": t_recover},
        "failed_checks": [k for k, v in checks.items() if not v],
        "stderr": (rec.stderr[-300:] if rec.returncode != 0 else ""),
    }
    emit(
        "L4_RUN",
        {
            k: r[k]
            for k in (
                "run",
                "PASS",
                "kill_delay_s",
                "fraud_attempts",
                "re_executed",
                "timing_s",
                "failed_checks",
            )
        },
    )
    return r


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=20)
    ap.add_argument("--durability", default="sync")
    ap.add_argument("--seed", type=int, default=20261201)
    ap.add_argument("--parallel", type=int, default=4)
    args = ap.parse_args()

    workdir = os.environ.get("SPIKE_WORKDIR", tempfile.mkdtemp(prefix="spike-l4-"))
    print(
        json.dumps(
            {
                "experiment": "L4",
                "runs": args.runs,
                "durability": args.durability,
                "fraud_sleep_s": FRAUD_SLEEP,
                "parallel": args.parallel,
                "workdir": workdir,
            }
        ),
        flush=True,
    )

    t0 = time.time()
    with ThreadPoolExecutor(max_workers=args.parallel) as pool:
        results = list(
            pool.map(
                lambda i: run_once(i, args.durability, workdir, args.seed), range(1, args.runs + 1)
            )
        )

    passed = sum(1 for r in results if r["PASS"])
    summary = {
        "durability": args.durability,
        "runs": args.runs,
        "passed": passed,
        "failed": args.runs - passed,
        "re_executed_node_count": sum(1 for r in results if r["re_executed"]),
        "integrity_failures": [
            r["run"] for r in results if "sqlite_integrity_ok" in r["failed_checks"]
        ],
        "gate_failures": [r["run"] for r in results if "recovered_to_gate" in r["failed_checks"]],
        "wall_s": round(time.time() - t0, 1),
        "PASS": passed == args.runs,
    }
    print("L4_SUMMARY " + json.dumps(summary), flush=True)
    return 0 if summary["PASS"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
