"""Probe the locked LangGraph API surface before designing experiments.

Read-only: prints versions, importable names and call signatures. Writes nothing to the repo.
Run: docker compose -f docker/docker-compose.yml run --rm dev python spikes/nikhil/langgraph/_probe.py
"""

from __future__ import annotations

import importlib.metadata as md
import inspect
import sqlite3
import sys


def show(label: str, value: object) -> None:
    print(f"{label:<34} {value}")


def main() -> int:
    show("python", sys.version.split()[0])
    show("sqlite3 (lib)", sqlite3.sqlite_version)

    for pkg in (
        "langgraph",
        "langgraph-checkpoint",
        "langgraph-checkpoint-sqlite",
        "aiosqlite",
        "pydantic",
    ):
        try:
            show(pkg, md.version(pkg))
        except md.PackageNotFoundError:
            show(pkg, "NOT INSTALLED")

    from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
    from langgraph.graph import END, START, StateGraph
    from langgraph.graph.state import CompiledStateGraph
    from langgraph.types import Command, interrupt

    show("START / END", f"{START!r} / {END!r}")
    show("interrupt signature", inspect.signature(interrupt))
    show("Command signature", inspect.signature(Command.__init__))
    show("AsyncSqliteSaver.from_conn_string", inspect.signature(AsyncSqliteSaver.from_conn_string))
    show("AsyncSqliteSaver.__init__", inspect.signature(AsyncSqliteSaver.__init__))

    ainvoke = inspect.signature(CompiledStateGraph.ainvoke)
    show("ainvoke params", list(ainvoke.parameters))
    show("ainvoke has durability", "durability" in ainvoke.parameters)
    astream = inspect.signature(CompiledStateGraph.astream)
    show("astream has durability", "durability" in astream.parameters)
    show("astream params", list(astream.parameters))
    show("aupdate_state", list(inspect.signature(CompiledStateGraph.aupdate_state).parameters))
    show("aget_state", list(inspect.signature(CompiledStateGraph.aget_state).parameters))
    show("add_node params", list(inspect.signature(StateGraph.add_node).parameters))
    show("compile params", list(inspect.signature(StateGraph.compile).parameters))

    from langgraph.types import RetryPolicy

    show("RetryPolicy params", list(inspect.signature(RetryPolicy.__init__).parameters))

    print("PROBE OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
