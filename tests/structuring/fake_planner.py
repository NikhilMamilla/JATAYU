"""A hand-made planner for the agent tests. It lives in tests/ only and does no money maths: it
returns the `Plan` a test hands it, so the agent can be exercised before the real planner exists.
It returns exactly the `Plan` types of docs/architecture/structuring/planner_interface.md."""

from __future__ import annotations

from dataclasses import dataclass, field

from saakshya.agents.structuring.planner_port import Plan, PlanInputs
from saakshya.contracts.ports import FormulaPort


@dataclass
class FakePlanner:
    plan_to_return: Plan
    seen: list[PlanInputs] = field(default_factory=list)

    def __call__(self, inputs: PlanInputs, formulas: FormulaPort) -> Plan:
        self.seen.append(inputs)
        return self.plan_to_return
