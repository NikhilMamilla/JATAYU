"""Scenario catalog: A_clean, B_circular (plus its single-account variant), C_hidden_instruction.
See synthetic/README.md for the full catalog and cut order.

Owner: Nikhil.
"""

from __future__ import annotations

from synthetic.scenarios.circular import build_scenario_b
from synthetic.scenarios.clean import build_scenario_a
from synthetic.scenarios.hidden_instruction import build_scenario_c

__all__ = ["build_scenario_a", "build_scenario_b", "build_scenario_c"]
