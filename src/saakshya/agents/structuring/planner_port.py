"""The planner port: the types and the call shape of docs/architecture/structuring/planner_interface.md,
section 1, and nothing else.

Owner: Nikhil (Week 3, Row 4, step 4). Allowed imports: contracts, standard library.
Status: IMPLEMENTED (types and port only). There is no planner here: the real one is
`agents/structuring/planner.py` (Sathwik, Week 3 Row 2) and plugs in through `Planner` without any
change to the agent. Until it lands, the tests use a hand-made planner from `tests/structuring/`.

The three dataclasses are written exactly as in the note so that the real planner can import them
instead of redefining them (one definition, no drift).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from saakshya.contracts.ports import FormulaPort
from saakshya.contracts.proposal import BindingConstraint, ScenarioLabel
from saakshya.contracts.risk import RiskGrade


@dataclass(frozen=True, slots=True)
class PlanInputs:
    requested_amount_paise: int  # LoanApplication.requested_amount_paise
    requested_tenure_months: int  # LoanApplication.tenure_months
    cfads_annual_paise: int | None  # Cash-Flow metric CFADS_ANNUAL (signed); None = INCONCLUSIVE
    existing_debt_service_annual_paise: (
        int | None
    )  # DEBT_SERVICE_ANNUAL (>= 0); None = INCONCLUSIVE
    grade: RiskGrade | None  # RiskAssessment.grade; None or INCONCLUSIVE = missing
    pricing_bps: Mapping[str, int]  # bundle.pricing: grade letter -> rate_bps
    min_ticket_paise: int  # bundle.structuring.min_ticket_paise
    rounding_unit_paise: int  # bundle.structuring.rounding_unit_paise
    max_scenarios: int  # bundle.structuring.max_scenarios
    tenure_options_months: tuple[int, ...]  # bundle.structuring.tenure_options_months
    policy_max_amount_paise: int  # threshold of POL-AMT-001
    min_dscr: Decimal  # threshold of POL-DSCR-001


@dataclass(frozen=True, slots=True)
class PlannedScenario:
    label: ScenarioLabel  # "REQUESTED" | "RECOMMENDED" | "CONSERVATIVE"
    amount_paise: int
    tenure_months: int
    emi_paise: int
    rate_bps: int
    binding_constraint: BindingConstraint


@dataclass(frozen=True, slots=True)
class Plan:
    chosen: PlannedScenario | None  # the RECOMMENDED one; None = no structure
    scenarios: tuple[PlannedScenario, ...]  # REQUESTED, RECOMMENDED, CONSERVATIVE, in that order
    reasons: tuple[str, ...]  # reason codes (note section 5); empty if chosen is set


class Planner(Protocol):
    """`plan(inputs, formulas) -> Plan`: pure and deterministic; money only through `formulas`."""

    def __call__(self, inputs: PlanInputs, formulas: FormulaPort) -> Plan: ...
