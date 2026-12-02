"""L5: compare durability="sync" | "async" | "exit" under the same kill -9 protocol.

Reuses the L4 driver unchanged; only the durability keyword differs. The expectation to
confirm or refute is that `sync` is safest (a checkpoint is durable before the node returns).

Run: docker compose -f docker/docker-compose.yml run --rm --no-deps dev \
       python spikes/nikhil/langgraph/l5_durability.py --runs 10 --modes sync
"""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor
from functools import partial

from l4_kill9 import run_once


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=10)
    ap.add_argument("--seed", type=int, default=20261201)
    ap.add_argument("--parallel", type=int, default=6)
    ap.add_argument("--modes", default="sync,async,exit")
    args = ap.parse_args()

    workdir = os.environ.get("SPIKE_WORKDIR", tempfile.mkdtemp(prefix="spike-l5-"))
    print(
        json.dumps({"experiment": "L5", "runs_per_durability": args.runs, "workdir": workdir}),
        flush=True,
    )

    summary: dict[str, dict] = {}
    for durability in [m.strip() for m in args.modes.split(",") if m.strip()]:
        with ThreadPoolExecutor(max_workers=args.parallel) as pool:
            results = list(
                pool.map(
                    partial(run_once, durability=durability, workdir=workdir, seed=args.seed),
                    range(1, args.runs + 1),
                )
            )
        passed = sum(1 for r in results if r["PASS"])
        summary[durability] = {
            "passed": passed,
            "failed": args.runs - passed,
            "reexecuted": sum(1 for r in results if r["re_executed"]),
            "integrity_failures": [
                r["run"] for r in results if "sqlite_integrity_ok" in r["failed_checks"]
            ],
            "lost_state": [r["run"] for r in results if "recovered_to_gate" in r["failed_checks"]],
        }
        print("L5_MODE " + json.dumps({durability: summary[durability]}), flush=True)

    print("L5_SUMMARY " + json.dumps(summary), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
