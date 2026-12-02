"""T-STUB-01: the four agent packages carry an honest stub marker until the real agents land."""

from __future__ import annotations

import importlib

import pytest

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("name", ["policy", "structuring", "challenger", "cam_writer"])
def test_t_stub_01_agent_stub_is_marked_and_has_no_run(name: str) -> None:
    module = importlib.import_module(f"saakshya.agents.{name}.agent")
    assert module.IS_STUB is True
    assert not hasattr(module, "run")  # no fake behaviour before contracts v1.0
