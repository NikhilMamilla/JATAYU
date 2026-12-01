"""Child process for L3/L4/L5. Runs or resumes one thread against a SQLite checkpoint DB.

Exists so that "process termination" is a real, separate OS process that can be SIGKILLed.
Run directly only for debugging; L3/L4/L5 drive it via subprocess.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os

from langgraph.types import Command

from common import effects_summary, init_effects, initial_state, open_graph, thread_config


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--db-graph", required=True)
    p.add_argument("--db-effects", required=True)
    p.add_argument("--thread", required=True)
    p.add_argument("--mode", choices=("run", "resume", "recover"), required=True)
    p.add_argument("--fraud-sleep", type=float, default=0.0)
    p.add_argument("--value", default="APPROVE")
    p.add_argument("--durability", default="sync")
    p.add_argument("--marker", action="store_true")
    return p.parse_args()


async def main() -> int:
    a = parse_args()
    init_effects(a.db_effects)
    cfg = thread_config(a.thread)

    async with open_graph(
        a.db_graph,
        a.db_effects,
        fraud_sleep_s=a.fraud_sleep,
        marker=a.marker,
    ) as (graph, _saver):
        payload = initial_state() if a.mode == "run" else Command(resume=a.value)
        print(f"WORKER_START mode={a.mode} pid={os.getpid()}", flush=True)

        if a.mode == "recover":
            # recovery #1: automation continues to the approval gate
            await graph.ainvoke(payload, cfg, durability=a.durability)
            gate = await graph.aget_state(cfg)
            print(
                "WORKER_RECOVER "
                + json.dumps(
                    {
                        "stage": "after_first_resume",
                        "next": list(gate.next or ()),
                        "steps": (gate.values or {}).get("steps"),
                    },
                    default=str,
                ),
                flush=True,
            )
            # recovery #2: the officer decides
            await graph.ainvoke(Command(resume=a.value), cfg, durability=a.durability)

        else:
            await graph.ainvoke(payload, cfg, durability=a.durability)

        snap = await graph.aget_state(cfg)
        out = {
            "mode": a.mode,
            "next": list(snap.next or ()),
            "steps": (snap.values or {}).get("steps"),
            "status": (snap.values or {}).get("status"),
        }
        print("WORKER_STATE " + json.dumps(out, default=str), flush=True)

    print("WORKER_DONE " + json.dumps({"effects": effects_summary(a.db_effects)}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
