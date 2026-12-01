"""Shared harness for the W1-03 LangGraph recovery spike.

Not production code. Lives in spikes/ by design (NIKHIL_ROLE approved path).

Two SQLite files per experiment:
  * <db>.graph.sqlite   - LangGraph AsyncSqliteSaver checkpoints
  * <db>.effects.sqlite - simulated application writes (what a node would persist)

They are separate on purpose: the checkpointer holds a write transaction while
serialising, and the node again writes through its own connection. Production will
use one database with WAL; that interaction is called out as a limitation to be
validated in W1-09, not assumed here.
"""

from __future__ import annotations

import operator
import sqlite3
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any, TypedDict

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

NODES = ("intake", "cash_flow", "fraud", "human_review", "finalize")


class SpikeState(TypedDict, total=False):
    case_id: str
    run_no: int
    status: str
    current_node: str
    steps: Annotated[list[str], operator.add]
    resume_seen: str


# --------------------------------------------------------------------------- #
# Simulated application side effects
# --------------------------------------------------------------------------- #
def init_effects(db: str) -> None:
    con = sqlite3.connect(db)
    con.executescript(
        """
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS node_attempts(
            node TEXT PRIMARY KEY, attempts INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS node_results(
            node TEXT PRIMARY KEY, value TEXT NOT NULL, at TEXT NOT NULL);
        """
    )
    con.commit()
    con.close()


def _utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def record_attempt(db: str, node: str) -> None:
    """Non-idempotent on purpose: counts how many times a node actually executed."""
    con = sqlite3.connect(db, timeout=30)
    con.execute(
        "INSERT INTO node_attempts(node, attempts) VALUES(?, 1) "
        "ON CONFLICT(node) DO UPDATE SET attempts = attempts + 1",
        (node,),
    )
    con.commit()
    con.close()


def record_result(db: str, node: str, value: str) -> None:
    """Idempotent: the production requirement is that replays must not duplicate writes."""
    con = sqlite3.connect(db, timeout=30)
    con.execute(
        "INSERT INTO node_results(node, value, at) VALUES(?, ?, ?) "
        "ON CONFLICT(node) DO UPDATE SET value = excluded.value, at = excluded.at",
        (node, value, _utc()),
    )
    con.commit()
    con.close()


def effects_summary(db: str) -> dict[str, Any]:
    con = sqlite3.connect(db, timeout=30)
    attempts = dict(con.execute("SELECT node, attempts FROM node_attempts").fetchall())
    results = dict(con.execute("SELECT node, value FROM node_results").fetchall())
    integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
    con.close()
    return {"attempts": attempts, "results": results, "integrity": integrity}


# --------------------------------------------------------------------------- #
# Graph
# --------------------------------------------------------------------------- #
def build_graph(
    effects_db: str,
    checkpointer: Any,
    *,
    fraud_sleep_s: float = 0.0,
    marker: bool = False,
) -> Any:
    def simple(name: str, sleep_s: float = 0.0):
        def _fn(state: SpikeState) -> dict[str, Any]:
            record_attempt(effects_db, name)
            if marker:
                print(f"ENTER:{name}", flush=True)
            if sleep_s:
                time.sleep(sleep_s)
            record_result(effects_db, name, f"{name}-ok")
            return {"current_node": name, "steps": [name]}

        return _fn

    def human_review(state: SpikeState) -> dict[str, Any]:
        record_attempt(effects_db, "human_review")
        if marker:
            print("ENTER:human_review", flush=True)
        payload = interrupt({"question": "Approve this case?", "case_id": state.get("case_id")})
        record_result(effects_db, "human_review", f"decision={payload}")
        return {
            "current_node": "human_review",
            "steps": ["human_review"],
            "resume_seen": str(payload),
            "status": "DECIDED",
        }

    b = StateGraph(SpikeState)
    b.add_node("intake", simple("intake"))
    b.add_node("cash_flow", simple("cash_flow"))
    b.add_node("fraud", simple("fraud", fraud_sleep_s))
    b.add_node("human_review", human_review)
    b.add_node("finalize", simple("finalize"))

    b.add_edge(START, "intake")
    b.add_edge("intake", "cash_flow")
    b.add_edge("cash_flow", "fraud")
    b.add_edge("fraud", "human_review")
    b.add_edge("human_review", "finalize")
    b.add_edge("finalize", END)
    return b.compile(checkpointer=checkpointer)


def initial_state(case_id: str = "SYN-CASE-0001") -> dict[str, Any]:
    return {
        "case_id": case_id,
        "run_no": 1,
        "status": "RUNNING",
        "current_node": "",
        "steps": [],
    }


def thread_config(thread_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": thread_id}}


@asynccontextmanager
async def open_graph(
    graph_db: str,
    effects_db: str,
    **kwargs: Any,
) -> AsyncIterator[tuple[Any, AsyncSqliteSaver]]:
    async with AsyncSqliteSaver.from_conn_string(graph_db) as saver:
        yield build_graph(effects_db, saver, **kwargs), saver
