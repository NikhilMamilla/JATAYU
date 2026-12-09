"""The child runner is Linux and Docker only (it needs the `resource` module and `/proc`): its process
tests skip, with a reason, anywhere else. The tests that need no child process still run."""

from __future__ import annotations

import sys

import pytest

NEEDS_LINUX = {"test_runner.py", "test_worker_and_tasks.py", "test_parse_bank_task.py"}


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if sys.platform.startswith("linux"):
        return
    skip = pytest.mark.skip(
        reason="the child runner is Linux and Docker only (resource module, /proc)"
    )
    for item in items:
        if item.path.name in NEEDS_LINUX:
            item.add_marker(skip)
