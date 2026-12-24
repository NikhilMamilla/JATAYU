"""Read the documents of a case side by side instead of one after the other.

Each document needs up to three child processes: classify, scan, and the parser of its type. They don't depend on each
other, so they can all start at once. The service still walks the documents in id order and decides in that order: this
module only has the answers ready sooner. Every child keeps its own time and memory limit, and a parser that was started
on the officer's word for the type is used only if the classifier agrees; otherwise its answer is dropped unread.

Owner: Hansika. Layer: L2 (ingestion).
"""

from __future__ import annotations

import os
from collections.abc import Iterable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any

from pydantic import BaseModel

from saakshya.ingestion.child.parent import ChildOutcome
from saakshya.ingestion.validate.limits import IngestLimits

type Job = tuple[str, bytes, type[BaseModel]]


def workers() -> int:
    """One child for each processor but one, at least two and never more than six: every child may use its full memory limit."""
    return max(2, min(6, (os.cpu_count() or 2) - 1))


class Ahead:
    """A `Runner` that hands out answers started in advance. A job nobody asked for in advance runs as usual."""

    def __init__(self, runner: Any, jobs: Iterable[Job], limits: IngestLimits, count: int) -> None:
        self._runner = runner
        self._pool = ThreadPoolExecutor(max_workers=count, thread_name_prefix="read")
        self._ready: dict[tuple[str, int], Future[ChildOutcome[Any]]] = {}
        for task, data, model in jobs:
            self._ready.setdefault(
                (task, id(data)),
                self._pool.submit(runner, task, data, limits=limits, result_model=model),
            )

    def __call__(self, task: str, data: bytes, **options: Any) -> ChildOutcome[Any]:
        started = self._ready.get((task, id(data)))
        if started is not None:
            return started.result()
        outcome: ChildOutcome[Any] = self._runner(task, data, **options)
        return outcome

    def close(self) -> None:
        self._pool.shutdown(wait=True, cancel_futures=True)
