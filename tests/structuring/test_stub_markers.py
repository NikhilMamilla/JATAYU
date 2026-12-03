"""T-STUB-01: the four agent packages carry an honest stub marker. The Challenger has no `run`
yet (see its module docstring); the other three have a contract-valid one."""

from __future__ import annotations

import importlib

import pytest

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("name", ["policy", "structuring", "cam_writer"])
def test_t_stub_01_agent_stub_is_marked_and_has_run(name: str) -> None:
    module = importlib.import_module(f"saakshya.agents.{name}.agent")
    assert module.IS_STUB is True
    assert callable(module.run)


def test_t_stub_02_challenger_is_marked_and_has_no_run_until_nikhil_changes_his_test() -> None:
    module = importlib.import_module("saakshya.agents.challenger.agent")
    assert module.IS_STUB is True
    assert not hasattr(module, "run")
