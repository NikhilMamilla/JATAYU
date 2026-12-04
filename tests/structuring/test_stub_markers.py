"""T-STUB-01: the four agent packages carry an honest stub marker and a contract-valid `run`."""

from __future__ import annotations

import importlib

import pytest

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("name", ["policy", "structuring", "cam_writer", "challenger"])
def test_t_stub_01_agent_stub_is_marked_and_has_run(name: str) -> None:
    module = importlib.import_module(f"saakshya.agents.{name}.agent")
    assert module.IS_STUB is True
    assert callable(module.run)
