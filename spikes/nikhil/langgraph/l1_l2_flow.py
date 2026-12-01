"""L1 + L2 in one process: run to the interrupt, then resume from it.

L1 Basic graph: 5 typed nodes, AsyncSqliteSaver on a file DB. PASS if the graph stops
at human_review and the interrupt payload is retrievable.
L2 Resume in the same process: Command(resume=...). PASS if completion happens and the
resume value arrives intact.

Run: docker compose -f docker/docker-compose.yml run --rm --no-deps dev \
       python spikes/nikhil/langgraph/l1_l2_flow.py
"""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
import uuid

from langgraph.types import Command

from common import (
    effects_summary,
    init_effects,
    initial_state,
    open_graph,
    thread_config,
)

WORKDIR = os.environ.get("SPIKE_WORKDIR", tempfile.mkdtemp(prefix="spike-l1l2-"))


async def main() -> int:
    thread = f"t-{uuid.uuid4().hex[:8]}"
    graph_db = f"{WORKDIR}/l1l2.{thread}.graph.sqlite"
    effects_db = f"{WORKDIR}/l1l2.{thread}.effects.sqlite"
    init_effects(effects_db)

    print(json.dumps({"experiment": "L1", "thread": thread, "workdir": WORKDIR}))

    async with open_graph(graph_db, effects_db) as (graph, _saver):
        # ---------- L1: run to the interrupt ----------
        res1 = await graph.ainvoke(initial_state(), thread_config(thread), durability="sync")
        has_interrupt = "__interrupt__" in res1
        payload = res1.get("__interrupt__")
        payload_value = payload[0].value if payload else None
        persisted = await graph.aget_state(thread_config(thread))

        l1 = {
            "stopped_at": list(persisted.next or ()),
            "interrupt_returned": has_interrupt,
            "interrupt_payload": payload_value,
            "state_after_interrupt": dict(persisted.values or {}),
            "checkpoint_id_present": bool(
                (persisted.config.get("configurable") or {}).get("checkpoint_id")
            ),
        }
        l1["PASS"] = (
            l1["stopped_at"] == ["human_review"]
            and l1["interrupt_returned"] is True
            and isinstance(payload_value, dict)
            and payload_value.get("question") == "Approve this case?"
            and l1["checkpoint_id_present"]
        )
        print("L1_RESULT " + json.dumps(l1, default=str))

        # ---------- L2: resume in the same process ----------
        res2 = await graph.ainvoke(
            Command(resume="APPROVE"), thread_config(thread), durability="sync"
        )
        done = await graph.aget_state(thread_config(thread))

        l2 = {
            "final_next": list(done.next or ()),
            "steps": (done.values or {}).get("steps"),
            "resume_value_seen": (done.values or {}).get("resume_seen"),
            "status": (done.values or {}).get("status"),
            "interrupt_cleared": "__interrupt__" not in res2,
        }
        l2["PASS"] = (
            l2["final_next"] == []
            and l2["steps"] == ["intake", "cash_flow", "fraud", "human_review", "finalize"]
            and l2["resume_value_seen"] == "APPROVE"
            and l2["status"] == "DECIDED"
        )
        print("L2_RESULT " + json.dumps(l2, default=str))

    summary = effects_summary(effects_db)
    print("EFFECTS " + json.dumps(summary, default=str))
    print(
        "L1L2_VERDICT "
        + json.dumps({"L1": l1["PASS"], "L2": l2["PASS"], "side_effect_rows": summary["results"]})
    )
    return 0 if (l1["PASS"] and l2["PASS"]) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
