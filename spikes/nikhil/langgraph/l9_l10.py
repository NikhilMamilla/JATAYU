"""L9 state serialisation round-trip, L10 concurrent resume of one thread.

L9 asks: does a Pydantic-model state (Decimal ratios, StrEnum, nested models, date)
survive the checkpointer unchanged, or does it degrade to primitives? This decides
whether graph state carries objects or only ids.

L10 asks: what does the engine itself do if two workers resume the same thread at once?
Our design prevents this at the job-table level; this records the engine's behaviour.

Run: docker compose -f docker/docker-compose.yml run --rm --no-deps dev \
       python spikes/nikhil/langgraph/l9_l10.py
"""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import os
import tempfile
import uuid
from decimal import Decimal
from enum import StrEnum
from typing import Any, TypedDict

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pydantic import BaseModel, ConfigDict

WORKDIR = os.environ.get("SPIKE_WORKDIR", tempfile.mkdtemp(prefix="spike-l910-"))


class Unit(StrEnum):
    PAISE = "PAISE"
    RATIO = "RATIO"


class MetricModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    schema_version: str = "0.1.0"
    metric_id: str
    value: Decimal
    unit: Unit
    period: dt.date


class Inner(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    m: MetricModel


class L9State(TypedDict, total=False):
    metric: Any
    snapshot: Any
    gate: Any


def describe(value: Any) -> dict:
    return {
        "python_type": type(value).__name__,
        "repr": repr(value)[:160],
        "is_pydantic": isinstance(value, BaseModel),
        "value_type_inside": (
            type(getattr(value, "value", None)).__name__ if isinstance(value, BaseModel) else None
        ),
    }


async def l9() -> dict:
    async def stage(state: L9State) -> dict:
        return {"snapshot": state.get("metric"), "gate": interrupt("pause-for-serialisation-check")}

    g = StateGraph(L9State)
    g.add_node("stage", stage)
    g.add_edge(START, "stage")
    g.add_edge("stage", END)

    db = f"{WORKDIR}/l9.{uuid.uuid4().hex[:6]}.sqlite"
    cfg = {"configurable": {"thread_id": "l9"}}
    model = Inner(
        m=MetricModel(
            metric_id="DSCR", value=Decimal("1.41"), unit=Unit.RATIO, period=dt.date(2026, 11, 30)
        )
    )

    async with AsyncSqliteSaver.from_conn_string(db) as saver:
        app = g.compile(checkpointer=saver)
        await app.ainvoke({"metric": model}, cfg)
        snap = await app.aget_state(cfg)
        restored_metric = snap.values.get("metric")
        restored_snapshot = snap.values.get("snapshot")

        exact_roundtrip = restored_metric == model
        return {
            "injected": describe(model),
            "after_reload_metric": describe(restored_metric),
            "after_reload_snapshot": describe(restored_snapshot),
            "exact_equality_after_reload": exact_roundtrip,
            "decimal_preserved": isinstance(getattr(restored_metric, "m", None), MetricModel),
            "model_dump_json_after_reload": (
                restored_metric.model_dump_json()
                if isinstance(restored_metric, BaseModel)
                else None
            ),
            "next": list(snap.next or ()),
        }


async def l10() -> dict:
    async def step(state: dict) -> dict:
        return {"n": state.get("n", 0) + 1}

    async def gate(state: dict) -> dict:
        interrupt("await-officer")
        return {"done": True}

    g = StateGraph(dict)
    g.add_node("step", step)
    g.add_node("gate", gate)
    g.add_edge(START, "step")
    g.add_edge("step", "gate")
    g.add_edge("gate", END)

    db = f"{WORKDIR}/l10.{uuid.uuid4().hex[:6]}.sqlite"
    cfg = {"configurable": {"thread_id": "l10"}}
    out: dict = {}
    async with AsyncSqliteSaver.from_conn_string(db) as saver:
        app = g.compile(checkpointer=saver)
        await app.ainvoke({"n": 0}, cfg)

        async def resume(tag: str) -> dict:
            try:
                await app.ainvoke(Command(resume=tag), cfg)
                return {"who": tag, "outcome": "completed"}
            except BaseException as e:  # noqa: BLE001
                return {
                    "who": tag,
                    "outcome": "exception",
                    "type": type(e).__name__,
                    "msg": str(e)[:160],
                }

        out["concurrent_resume_same_process"] = await asyncio.gather(
            resume("A"), resume("B"), return_exceptions=False
        )
        snap = await app.aget_state(cfg)
        out["state_after"] = {"next": list(snap.next or ()), "values": dict(snap.values or {})}
    return out


async def main() -> int:
    r9 = await l9()
    r10 = await l10()
    print("L9 " + json.dumps(r9, indent=2, default=str))
    print("L10 " + json.dumps(r10, indent=2, default=str))
    print(
        "SUMMARY "
        + json.dumps(
            {
                "L9_exact_roundtrip": r9["exact_equality_after_reload"],
                "L9_decimal_and_model_preserved": r9["decimal_preserved"],
                "L10_outcomes": [o["outcome"] for o in r10["concurrent_resume_same_process"]],
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
