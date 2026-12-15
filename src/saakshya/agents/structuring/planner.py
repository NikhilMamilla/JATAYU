"""The Structuring planner: `plan(inputs, formulas) -> Plan`.

Owner: Sathwik (Week 3, Row 2). Allowed imports: contracts, standard library, this package
(`planner_port` holds the types; they are imported, never redefined).
Status: IMPLEMENTED. Spec: docs/architecture/structuring/planner_interface.md (authoritative),
sections 3 to 7 and decisions D-ST-1 to D-ST-5.

Pure and deterministic: it reads no store, clock or context. Every EMI, capacity and principal comes
from `formulas.calc`; the planner itself only compares, takes a minimum and rounds DOWN to the
rounding unit (note 4.2). A formula result that is INCONCLUSIVE (or malformed) is data: it gives no
structure with a reason code, never a guess (D-ST-3). It raises only on a `PlanInputs` that breaks
what the policy bundle validator and the application contract already guarantee.

Readings taken where the note leaves a point open (recorded in the pull request):

- Grade `INCONCLUSIVE`, like a missing grade, gives `RISK_INCONCLUSIVE` (note 9.10); so does a
  grade with no pricing entry (the bundle validator requires all five).
- A requested amount that is not a multiple of the unit still binds `REQUESTED` after the
  round-down (note 9.3, plain reading: the minimum is taken before rounding).
- Reasons: one code, the first failing step in design order (grade, capacity, tenures).
- REQUESTED: the requested amount and tenure evaluated exactly. Its EMI is 0 when there is no
  rate, the amount is 0, or the EMI formula is INCONCLUSIVE. It is feasible when it is within the
  policy cap, within the DSCR capacity at the requested tenure and at least the effective minimum
  amount; otherwise its binding is the first failing check in the tie order (POLICY_CAP,
  DSCR_CAPACITY, then MIN_TICKET). When no check fails but the capacity is unknown (no grade, or
  capacity INCONCLUSIVE), its binding is NONE_FEASIBLE.
- `max_scenarios` below 3 drops CONSERVATIVE only: P11 keeps REQUESTED and RECOMMENDED.
- CONSERVATIVE keeps RECOMMENDED's binding (D-ST-4 names none for it).
- Extension above the requested tenure (D-ST-1) offers the effective minimum amount: see
  `_extend_upward`. ASSUMPTION pending Nikhil's answer: the plain reading breaks P5.
"""

from __future__ import annotations

from collections.abc import Callable
from itertools import pairwise
from typing import Final

from pydantic import ValidationError

from saakshya.agents.structuring.planner_port import Plan, PlanInputs, PlannedScenario
from saakshya.contracts.formulas import (
    DscrEmiCapacityReq,
    EmiAmortReq,
    FormulaRequest,
    MaxPrincipalReq,
)
from saakshya.contracts.ports import FormulaPort
from saakshya.contracts.proposal import BindingConstraint, ScenarioLabel
from saakshya.contracts.risk import RiskGrade

RISK_INCONCLUSIVE: Final = "RISK_INCONCLUSIVE"
CAPACITY_INCONCLUSIVE: Final = "CAPACITY_INCONCLUSIVE"
CAPACITY_NOT_POSITIVE: Final = "CAPACITY_NOT_POSITIVE"
MIN_TICKET: Final = "MIN_TICKET"
FORMULA_INCONCLUSIVE: Final = "FORMULA_INCONCLUSIVE"
REASONS: Final = (
    RISK_INCONCLUSIVE,
    CAPACITY_INCONCLUSIVE,
    CAPACITY_NOT_POSITIVE,
    MIN_TICKET,
    FORMULA_INCONCLUSIVE,
)
"""The closed reason set of D-ST-3 (note section 5)."""


class _Inconclusive(Exception):
    """A formula answered INCONCLUSIVE, or with a malformed result: internal control flow only."""


def _paise(formulas: FormulaPort, build: Callable[[], FormulaRequest]) -> int:
    """One `calc` whose answer must be an integer number of paise. A request the contract refuses
    to build (an out-of-range input) is treated like an INCONCLUSIVE answer."""
    try:
        request = build()
    except ValidationError as error:
        raise _Inconclusive from error
    result = formulas.calc(request)
    if result.status != "OK" or result.unit != "PAISE" or result.value_text is None:
        raise _Inconclusive
    try:
        return int(result.value_text)
    except ValueError as error:
        raise _Inconclusive from error


def _check_inputs(x: PlanInputs) -> None:
    """What the bundle validator (`kernel/policy/validate.py`) and `LoanApplication` guarantee."""
    if x.rounding_unit_paise <= 0 or x.min_ticket_paise <= 0 or x.max_scenarios <= 0:
        raise ValueError("min ticket, rounding unit and max_scenarios must be positive")
    if x.max_scenarios > 3:
        raise ValueError("max_scenarios must be <= 3")
    if x.min_ticket_paise % x.rounding_unit_paise != 0:
        raise ValueError("min ticket must be a multiple of the rounding unit")
    tenures = x.tenure_options_months
    if not tenures or tenures[0] < 1 or any(a >= b for a, b in pairwise(tenures)):
        raise ValueError("tenure options must be non-empty and strictly increasing from 1")
    if x.requested_amount_paise < 0 or x.requested_tenure_months < 1:
        raise ValueError("requested amount must be >= 0 and requested tenure >= 1")


class _Planner:
    """One planning run: the inputs, the port and the values computed once."""

    def __init__(self, x: PlanInputs, formulas: FormulaPort) -> None:
        self.x = x
        self.formulas = formulas
        self.minimum = max(x.min_ticket_paise, x.rounding_unit_paise)  # effective minimum (4.2)
        self.above_longest = x.requested_tenure_months > x.tenure_options_months[-1]
        self.rate: int | None = None
        self.capacity: int | None = None

    # ------------------------------------------------------------------- formula calls

    def emi(self, amount: int, tenure: int) -> int:
        rate = self.rate
        assert rate is not None
        return _paise(
            self.formulas,
            lambda: EmiAmortReq(principal_paise=amount, rate_bps=rate, tenure_months=tenure),
        )

    def principal(self, tenure: int) -> int:
        rate, capacity = self.rate, self.capacity
        assert rate is not None and capacity is not None and capacity > 0
        return _paise(
            self.formulas,
            lambda: MaxPrincipalReq(
                emi_capacity_paise=capacity, rate_bps=rate, tenure_months=tenure
            ),
        )

    # ----------------------------------------------------------------------- the steps

    def run(self) -> Plan:
        x = self.x
        # step 1: rate from the grade
        if (
            x.grade is None
            or x.grade == RiskGrade.INCONCLUSIVE
            or x.grade.value not in x.pricing_bps
        ):
            return self.no_structure(RISK_INCONCLUSIVE)
        self.rate = x.pricing_bps[x.grade.value]
        # step 2: EMI capacity
        cfads, debt = x.cfads_annual_paise, x.existing_debt_service_annual_paise
        if cfads is None or debt is None:
            return self.no_structure(CAPACITY_INCONCLUSIVE)
        try:
            self.capacity = _paise(
                self.formulas,
                lambda: DscrEmiCapacityReq(
                    cfads_annual_paise=cfads,
                    existing_debt_service_annual_paise=debt,
                    min_dscr=x.min_dscr,
                ),
            )
        except _Inconclusive:
            return self.no_structure(CAPACITY_INCONCLUSIVE)
        if self.capacity <= 0:
            return self.no_structure(CAPACITY_NOT_POSITIVE)
        # steps 3 to 7
        try:
            return self.structure()
        except _Inconclusive:
            return self.no_structure(FORMULA_INCONCLUSIVE)

    def structure(self) -> Plan:
        tenures = self.x.tenure_options_months
        candidates = [t for t in tenures if t <= self.x.requested_tenure_months] or [tenures[0]]
        top: tuple[int, int, BindingConstraint] | None = None  # amount, tenure, binding
        for tenure in candidates:  # ascending, so a strict ">" keeps the shortest on a tie (D-ST-2)
            amount, binding = self.candidate(tenure)
            if amount >= self.minimum and (top is None or amount > top[0]):
                top = (amount, tenure, binding)
        best = self.scenario("RECOMMENDED", *top) if top is not None else None
        if best is None:
            best = self._extend_upward(tenures[tenures.index(candidates[-1]) + 1 :])
        if best is None:
            return self.no_structure(MIN_TICKET)
        scenarios = [self.requested(), best]
        conservative = self.conservative(best)
        if conservative is not None and self.x.max_scenarios >= 3:
            scenarios.append(conservative)
        return Plan(chosen=best, scenarios=tuple(scenarios), reasons=())

    def candidate(self, tenure: int) -> tuple[int, BindingConstraint]:
        """Steps 3 to 5 at one tenure: the minimum of the three terms with its tie-order binding
        (note 4.1, exact paise), then rounded DOWN to the unit."""
        x = self.x
        terms: tuple[tuple[int, BindingConstraint], ...] = (
            (x.policy_max_amount_paise, "POLICY_CAP"),
            (self.principal(tenure), "DSCR_CAPACITY"),
            (x.requested_amount_paise, "REQUESTED"),
        )
        least = min(value for value, _ in terms)
        binding = next(name for value, name in terms if value == least)  # first in the tie order
        return least // x.rounding_unit_paise * x.rounding_unit_paise, self.tenure_limit(binding)

    def _extend_upward(self, longer: tuple[int, ...]) -> PlannedScenario | None:
        """D-ST-1: no candidate reaches the effective minimum, so try each longer allowed tenure
        in turn. ASSUMPTION (asked of Nikhil): a tenure above the requested one offers only the
        effective minimum amount. Offering the full capacity amount there, the plain reading,
        breaks P5: a little more CFADS can make a short tenure feasible at a smaller amount than
        the long tenure gave. Change only this function if the answer differs.

        The candidates failed while the request and the cap reach the minimum only because of
        the DSCR capacity, so the binding is DSCR_CAPACITY (never TENURE_LIMIT: the extension
        happens only below the longest allowed tenure)."""
        x = self.x
        if min(x.requested_amount_paise, x.policy_max_amount_paise) < self.minimum:
            return None  # the request or the cap fails the minimum at every tenure
        for tenure in longer:
            if self.principal(tenure) >= self.minimum:
                return self.scenario("RECOMMENDED", self.minimum, tenure, "DSCR_CAPACITY")
        return None

    def requested(self) -> PlannedScenario:
        """D-ST-4: REQUESTED, the requested amount and tenure evaluated exactly."""
        x = self.x
        amount, tenure = x.requested_amount_paise, x.requested_tenure_months
        rate = self.rate if self.rate is not None else 0
        emi = 0
        if self.rate is not None and amount > 0:
            try:
                emi = self.emi(amount, tenure)
            except _Inconclusive:
                emi = 0
        within_capacity: bool | None = None  # None: unknown (no rate or no capacity)
        if self.rate is not None and self.capacity is not None:
            if self.capacity <= 0:
                within_capacity = amount <= 0
            else:
                try:
                    within_capacity = amount <= self.principal(tenure)
                except _Inconclusive:
                    within_capacity = None
        binding: BindingConstraint
        if amount > x.policy_max_amount_paise:
            binding = "POLICY_CAP"
        elif within_capacity is False:
            binding = self.tenure_limit("DSCR_CAPACITY")
        elif amount < self.minimum:
            binding = "MIN_TICKET"
        elif within_capacity is None:
            binding = "NONE_FEASIBLE"
        else:
            binding = "REQUESTED"
        return PlannedScenario("REQUESTED", amount, tenure, emi, rate, binding)

    def conservative(self, chosen: PlannedScenario) -> PlannedScenario | None:
        """D-ST-5: the same amount at the next longer allowed tenure, else one rounding unit lower
        at the same tenure, else omitted (and omitted below the effective minimum amount)."""
        tenures = self.x.tenure_options_months
        longer = [t for t in tenures if t > chosen.tenure_months]
        if longer:
            amount, tenure = chosen.amount_paise, longer[0]
        else:
            amount, tenure = chosen.amount_paise - self.x.rounding_unit_paise, chosen.tenure_months
        if amount < self.minimum:
            return None
        return self.scenario("CONSERVATIVE", amount, tenure, chosen.binding_constraint)

    # ------------------------------------------------------------------------ helpers

    def tenure_limit(self, binding: BindingConstraint) -> BindingConstraint:
        """D-ST-4: TENURE_LIMIT replaces DSCR_CAPACITY only when the requested tenure is above
        the longest allowed one."""
        return "TENURE_LIMIT" if binding == "DSCR_CAPACITY" and self.above_longest else binding

    def scenario(
        self, label: ScenarioLabel, amount: int, tenure: int, binding: BindingConstraint
    ) -> PlannedScenario:
        assert self.rate is not None
        return PlannedScenario(label, amount, tenure, self.emi(amount, tenure), self.rate, binding)

    def no_structure(self, reason: str) -> Plan:
        """D-ST-3 and D-ST-5: no structure holds only the REQUESTED scenario and one reason."""
        return Plan(chosen=None, scenarios=(self.requested(),), reasons=(reason,))


def plan(inputs: PlanInputs, formulas: FormulaPort) -> Plan:
    """The planner (note section 1). Conforms to `planner_port.Planner`."""
    _check_inputs(inputs)
    return _Planner(inputs, formulas).run()
