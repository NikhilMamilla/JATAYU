"""Shared helpers for the planner tests (`test_planner_*.py`): the shipped bundle's structuring values,
the real formula port and kernel look-ups. Expected numbers come from the kernel, never typed in.
All data is synthetic; the policy values are the shipped invented ones."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

from saakshya.agents.structuring.planner_port import Plan, PlanInputs, PlannedScenario
from saakshya.contracts.formulas import (
    DscrEmiCapacityReq,
    EmiAmortReq,
    FormulaRequest,
    FormulaResult,
    MaxPrincipalReq,
)
from saakshya.contracts.risk import RiskGrade
from saakshya.kernel.finance.registry import KernelFormulaPort

PORT = KernelFormulaPort()
LAKH = 100_000 * 100  # Rs 1 lakh in paise: the shipped min ticket, 10,000,000
PRICING = {"A": 1100, "B": 1300, "C": 1500, "D": 1800, "E": 2200}
TENURES = (12, 24, 36, 48, 60)


def inputs(**changes: object) -> PlanInputs:
    """The shipped bundle's structuring values; a grade C (1500 bps) applicant asking for
    Rs 40 lakh over 36 months, with a large capacity unless a test says otherwise."""
    base = PlanInputs(
        requested_amount_paise=40 * LAKH,
        requested_tenure_months=36,
        cfads_annual_paise=600 * LAKH,
        existing_debt_service_annual_paise=0,
        grade=RiskGrade.C,
        pricing_bps=PRICING,
        min_ticket_paise=LAKH,
        rounding_unit_paise=LAKH // 10,
        max_scenarios=3,
        tenure_options_months=TENURES,
        policy_max_amount_paise=500_000_000,
        min_dscr=Decimal("1.25"),
    )
    return replace(base, **changes)  # type: ignore[arg-type]


def paise(request: FormulaRequest) -> int:
    result = PORT.calc(request)
    assert result.status == "OK" and result.value_text is not None
    return int(result.value_text)


def capacity(x: PlanInputs) -> int:
    assert x.cfads_annual_paise is not None and x.existing_debt_service_annual_paise is not None
    return paise(
        DscrEmiCapacityReq(
            cfads_annual_paise=x.cfads_annual_paise,
            existing_debt_service_annual_paise=x.existing_debt_service_annual_paise,
            min_dscr=x.min_dscr,
        )
    )


def principal(emi_capacity: int, rate: int, tenure: int) -> int:
    return paise(
        MaxPrincipalReq(emi_capacity_paise=emi_capacity, rate_bps=rate, tenure_months=tenure)
    )


def emi(amount: int, rate: int, tenure: int) -> int:
    return paise(EmiAmortReq(principal_paise=amount, rate_bps=rate, tenure_months=tenure))


def cfads_for_capacity(emi_capacity: int, min_dscr: Decimal = Decimal("1.25")) -> int:
    """A CFADS whose EMI capacity is exactly ``emi_capacity`` (no existing debt): the kernel floors
    ``cfads / min_dscr / 12``, so ``ceil(emi_capacity * 12 * min_dscr)`` lands on it."""
    needed = Decimal(emi_capacity * 12) * min_dscr
    value = int(needed.to_integral_value(rounding="ROUND_CEILING"))
    probe = inputs(cfads_annual_paise=value, min_dscr=min_dscr)
    assert capacity(probe) == emi_capacity
    return value


def largest_capacity_below(minimum: int, rate: int, tenure: int) -> int:
    """The largest EMI capacity whose capacity principal at ``tenure`` is below ``minimum``."""
    low, high = 1, minimum  # principal(minimum) >= minimum for any tenure >= 1
    assert principal(low, rate, tenure) < minimum
    while high - low > 1:
        middle = (low + high) // 2
        low, high = (middle, high) if principal(middle, rate, tenure) < minimum else (low, middle)
    return low


def labels(p: Plan) -> list[str]:
    return [s.label for s in p.scenarios]


def by_label(p: Plan, label: str) -> PlannedScenario:
    return next(s for s in p.scenarios if s.label == label)


class InconclusivePort:
    """A formula port that answers INCONCLUSIVE for one formula id, the real kernel otherwise."""

    def __init__(self, formula_id: str) -> None:
        self.formula_id = formula_id

    def calc(self, request: FormulaRequest) -> FormulaResult:
        result = PORT.calc(request)
        if request.formula_id != self.formula_id:
            return result
        return FormulaResult(
            formula_id=result.formula_id,
            formula_version=result.formula_version,
            status="INCONCLUSIVE",
            value_text=None,
            unit=result.unit,
            reason="OVERFLOW",
        )


def amount(p: Plan) -> int:
    """The chosen amount; a plan with no structure counts as 0 (P5)."""
    return p.chosen.amount_paise if p.chosen is not None else 0
