"""Documents are read side by side, and the answers stay the same."""

from __future__ import annotations

import threading
import time
from typing import Any

import pytest

from saakshya.ingestion.ahead import Ahead, workers
from saakshya.ingestion.child.parent import ChildOutcome
from saakshya.ingestion.child.results import ClassifyReport
from saakshya.ingestion.validate.limits import IngestLimits

pytestmark = pytest.mark.unit
LIMITS = IngestLimits()


def test_jobs_run_at_once_and_each_runs_only_once() -> None:
    seen: list[str] = []
    together = threading.Barrier(3, timeout=5)

    def runner(task: str, data: bytes, **options: Any) -> ChildOutcome[Any]:
        seen.append(task)
        together.wait()  # passes only when three run at the same time
        return ChildOutcome(None, "E-ING-003", data.decode())

    papers = [b"one", b"two", b"three"]
    ahead = Ahead(runner, [("read", p, ClassifyReport) for p in papers], LIMITS, 3)
    assert [
        ahead("read", p, limits=LIMITS, result_model=ClassifyReport).detail for p in papers
    ] == ["one", "two", "three"]
    ahead.close()
    assert len(seen) == 3


def test_a_job_that_was_not_started_runs_when_asked() -> None:
    ahead = Ahead(lambda task, data, **o: ChildOutcome(None, "E-ING-003", task), [], LIMITS, 2)
    assert ahead("late", b"x", limits=LIMITS, result_model=ClassifyReport).detail == "late"
    ahead.close()


def test_closing_does_not_start_what_nobody_needs() -> None:
    ran: list[bytes] = []

    def slow(task: str, data: bytes, **options: Any) -> ChildOutcome[Any]:
        ran.append(data)
        time.sleep(0.05)
        return ChildOutcome(None, "E-ING-003", "")

    ahead = Ahead(slow, [("read", bytes([i]), ClassifyReport) for i in range(50)], LIMITS, 2)
    ahead.close()
    assert len(ran) < 50


def test_never_more_than_six_children() -> None:
    assert 2 <= workers() <= 6
