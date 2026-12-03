"""T-ORC: `run_with_budget` (D9 condition 3) enforces a wall-clock bound on a plain callable and
leaves work unbounded when `max_wall_s` is 0."""

from __future__ import annotations

import time

import pytest

from saakshya.orchestrator.budget import AgentTimeoutError, run_with_budget

pytestmark = pytest.mark.unit


def test_run_with_budget_returns_result_within_budget() -> None:
    assert run_with_budget(lambda: 1 + 1, max_wall_s=5) == 2


def test_run_with_budget_raises_on_timeout() -> None:
    with pytest.raises(AgentTimeoutError):
        run_with_budget(lambda: time.sleep(2), max_wall_s=1)


def test_run_with_budget_zero_means_unbounded_and_runs_inline() -> None:
    assert run_with_budget(lambda: 1 + 1, max_wall_s=0) == 2
