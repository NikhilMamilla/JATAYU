"""L6 timeouts, L7 error handling and retry, L8 recursion limits.

Each sub-experiment prints a RESULT line with PASS/FAIL/NOT_TESTED and the observed
exception type. Nothing here is retried silently: the point is to record what the
pinned version actually does, not what the spec assumes.

Run: docker compose -f docker/docker-compose.yml run --rm --no-deps dev \
       python spikes/nikhil/langgraph/l6_l7_l8.py
"""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
import time
import uuid
from typing import Annotated, TypedDict

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import RetryPolicy

WORKDIR = os.environ.get("SPIKE_WORKDIR", tempfile.mkdtemp(prefix="spike-l678-"))


class S(TypedDict, total=False):
    n: int
    log: Annotated[list[str], lambda a, b: (a or []) + b]


class TransientError(Exception):
    """Project-shaped transient failure (the class we would put in TRANSIENT_ERRORS)."""


def exc_name(exc: BaseException | None) -> str | None:
    return type(exc).__name__ if exc is not None else None


# ---------------------------------------------------------------- L6
async def l6_timeouts() -> dict:
    out: dict = {}

    # (a) per-node timeout on an ASYNC node
    async def slow(state: S) -> dict:
        await asyncio.sleep(2.0)
        return {"log": ["slow-done"]}

    g = StateGraph(S)
    g.add_node("slow", slow, timeout=0.5)
    g.add_edge(START, "slow")
    g.add_edge("slow", END)
    db = f"{WORKDIR}/l6a.{uuid.uuid4().hex[:6]}.sqlite"
    async with AsyncSqliteSaver.from_conn_string(db) as saver:
        app = g.compile(checkpointer=saver)
        cfg = {"configurable": {"thread_id": "l6a"}}
        exc = None
        t0 = time.time()
        try:
            await app.ainvoke({"n": 0}, cfg)
        except BaseException as e:  # noqa: BLE001 - we are recording the type
            exc = e
        elapsed = round(time.time() - t0, 2)
        snap = await app.aget_state(cfg)
        out["a_node_timeout_async"] = {
            "exception": exc_name(exc),
            "message_head": (str(exc)[:160] if exc else None),
            "elapsed_s": elapsed,
            "state_still_readable": dict(snap.values or {}),
            "passed_by_design": exc is not None and elapsed < 2.0,
        }

    # (b) our own budget wrapper around an async callable
    async def slow_call() -> str:
        await asyncio.sleep(1.0)
        return "finished-late"

    t0 = time.time()
    wrapper_exc = None
    try:
        await asyncio.wait_for(slow_call(), timeout=0.3)
    except BaseException as e:  # noqa: BLE001
        wrapper_exc = e
    out["b_run_with_budget_async"] = {
        "exception": exc_name(wrapper_exc),
        "elapsed_s": round(time.time() - t0, 2),
        "passed_by_design": wrapper_exc is not None and round(time.time() - t0, 2) < 1.0,
    }

    # (c) sync callable pushed to a thread: the thread cannot be stopped
    ticks = {"n": 0}

    def blocking() -> str:
        for _ in range(30):
            ticks["n"] += 1
            time.sleep(0.1)
        return "blocking-finished"

    t0 = time.time()
    c_exc = None
    try:
        await asyncio.wait_for(asyncio.to_thread(blocking), timeout=0.3)
    except BaseException as e:  # noqa: BLE001
        c_exc = e
    ticks_at_timeout = ticks["n"]
    await asyncio.sleep(0.6)
    out["c_sync_thread_timeout"] = {
        "exception": exc_name(c_exc),
        "ticks_at_timeout": ticks_at_timeout,
        "ticks_after_wait_more": ticks["n"],
        "thread_kept_running": ticks["n"] > ticks_at_timeout,
        "note": "the coroutine is abandoned; the worker thread keeps executing to the end",
    }
    return out


# ---------------------------------------------------------------- L7
async def l7_errors() -> dict:
    out: dict = {}

    # (a) RetryPolicy on our own transient error
    counters = {"attempts": 0}

    async def counted(state: S) -> dict:
        counters["attempts"] += 1
        raise TransientError("upstream 503")

    g = StateGraph(S)
    g.add_node(
        "counted",
        counted,
        retry_policy=RetryPolicy(retry_on=TransientError, max_attempts=3, initial_interval=0.01),
    )
    g.add_edge(START, "counted")
    g.add_edge("counted", END)
    db = f"{WORKDIR}/l7a.{uuid.uuid4().hex[:6]}.sqlite"
    async with AsyncSqliteSaver.from_conn_string(db) as saver:
        app = g.compile(checkpointer=saver)
        exc = None
        try:
            await app.ainvoke({"n": 0}, {"configurable": {"thread_id": "l7a"}})
        except BaseException as e:  # noqa: BLE001
            exc = e
        out["a_retry_on_transient"] = {
            "attempts": counters["attempts"],
            "exception": exc_name(exc),
            "retried": counters["attempts"] > 1,
            "passed_by_design": counters["attempts"] == 3,
        }

    # (b) ValueError with the same policy: expected NOT retried (default policy skips it)
    vcount = {"attempts": 0}

    async def value_fail(state: S) -> dict:
        vcount["attempts"] += 1
        raise ValueError("bad input")

    g2 = StateGraph(S)
    g2.add_node(
        "v",
        value_fail,
        retry_policy=RetryPolicy(retry_on=TransientError, max_attempts=3, initial_interval=0.01),
    )
    g2.add_edge(START, "v")
    g2.add_edge("v", END)
    db2 = f"{WORKDIR}/l7b.{uuid.uuid4().hex[:6]}.sqlite"
    async with AsyncSqliteSaver.from_conn_string(db2) as saver:
        app2 = g2.compile(checkpointer=saver)
        exc2 = None
        try:
            await app2.ainvoke({"n": 0}, {"configurable": {"thread_id": "l7b"}})
        except BaseException as e:  # noqa: BLE001
            exc2 = e
        snap2 = await app2.aget_state({"configurable": {"thread_id": "l7b"}})
        out["b_valueerror_not_retried"] = {
            "attempts": vcount["attempts"],
            "exception": exc_name(exc2),
            "not_retried": vcount["attempts"] == 1,
            "state_readable_after_failure": dict(snap2.values or {}),
        }

    # (c) default policy (no retry_policy) on a transient error
    dcount = {"attempts": 0}

    async def dflt(state: S) -> dict:
        dcount["attempts"] += 1
        raise TransientError("boom")

    g3 = StateGraph(S)
    g3.add_node("d", dflt)
    g3.add_edge(START, "d")
    g3.add_edge("d", END)
    db3 = f"{WORKDIR}/l7c.{uuid.uuid4().hex[:6]}.sqlite"
    async with AsyncSqliteSaver.from_conn_string(db3) as saver:
        app3 = g3.compile(checkpointer=saver)
        try:
            await app3.ainvoke({"n": 0}, {"configurable": {"thread_id": "l7c"}})
        except BaseException as e:  # noqa: BLE001
            out["c_no_policy"] = {"exception": exc_name(e), "attempts": dcount["attempts"]}
    return out


# ---------------------------------------------------------------- L8
async def l8_recursion() -> dict:
    async def loop(state: S) -> dict:
        return {"n": state.get("n", 0) + 1, "log": [f"loop-{state.get('n', 0)}"]}

    def again(state: S) -> str:
        return "loop"

    g = StateGraph(S)
    g.add_node("loop", loop)
    g.add_edge(START, "loop")
    g.add_conditional_edges("loop", again, {"loop": "loop"})
    db = f"{WORKDIR}/l8.{uuid.uuid4().hex[:6]}.sqlite"
    async with AsyncSqliteSaver.from_conn_string(db) as saver:
        app = g.compile(checkpointer=saver)
        cfg = {"configurable": {"thread_id": "l8"}, "recursion_limit": 6}
        exc = None
        try:
            await app.ainvoke({"n": 0, "log": []}, cfg)
        except BaseException as e:  # noqa: BLE001
            exc = e
        snap = await app.aget_state(cfg)
        return {
            "exception": exc_name(exc),
            "message_head": (str(exc)[:120] if exc else None),
            "iterations_recorded": snap.values.get("n"),
            "state_still_readable": bool(snap.values),
            "passed_by_design": exc_name(exc) == "GraphRecursionError" and bool(snap.values),
        }


async def main() -> int:
    results = {}
    results["L6"] = await l6_timeouts()
    results["L7"] = await l7_errors()
    results["L8"] = await l8_recursion()
    print("RESULTS " + json.dumps(results, indent=2, default=str))
    print(
        "SUMMARY "
        + json.dumps(
            {
                "L6a_timeout_works": results["L6"]["a_node_timeout_async"]["passed_by_design"],
                "L6b_our_wrapper_works": results["L6"]["b_run_with_budget_async"][
                    "passed_by_design"
                ],
                "L6c_sync_thread_keeps_running": results["L6"]["c_sync_thread_timeout"][
                    "thread_kept_running"
                ],
                "L7a_transient_retried": results["L7"]["a_retry_on_transient"]["passed_by_design"],
                "L7b_valueerror_not_retried": results["L7"]["b_valueerror_not_retried"][
                    "not_retried"
                ],
                "L8_recursion_bounded": results["L8"]["passed_by_design"],
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
