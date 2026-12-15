"""T-STR-01..: mapping a `Plan` (planner note, section 1) into a contract `LoanProposal`, and the
reason codes into `AgentOutput.missing` (D-ST-3). Expected values are written by hand."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

import pytest

from saakshya.agents.structuring.plan_mapping import proposal_from_plan, reasons_as_missing
from saakshya.agents.structuring.planner_port import Plan, PlanInputs, PlannedScenario
from saakshya.contracts.proposal import compute_proposal_hash
from saakshya.contracts.risk import RiskGrade

pytestmark = pytest.mark.unit

CASE = "CASE-AAA001"


def _inputs() -> PlanInputs:
    return PlanInputs(
        requested_amount_paise=200_000_000,
        requested_tenure_months=36,
        cfads_annual_paise=900_000_000,
        existing_debt_service_annual_paise=0,
        grade=RiskGrade.B,
        pricing_bps={"A": 1100, "B": 1300, "C": 1500, "D": 1800, "E": 2200},
        min_ticket_paise=10_000_000,
        rounding_unit_paise=1_000_000,
        max_scenarios=3,
        tenure_options_months=(12, 24, 36, 48, 60),
        policy_max_amount_paise=500_000_000,
        min_dscr=Decimal("1.25"),
    )


def _scn(label: str, amount: int, tenure: int, emi: int, binding: str) -> PlannedScenario:
    return PlannedScenario(label, amount, tenure, emi, 1300, binding)  # type: ignore[arg-type]


def _feasible() -> Plan:
    requested = _scn("REQUESTED", 200_000_000, 36, 6_700_000, "REQUESTED")
    recommended = _scn("RECOMMENDED", 200_000_000, 36, 6_700_000, "REQUESTED")
    conservative = _scn("CONSERVATIVE", 200_000_000, 48, 5_400_000, "REQUESTED")
    return Plan(chosen=recommended, scenarios=(requested, recommended, conservative), reasons=())


def test_t_str_01_a_chosen_plan_becomes_the_proposal_terms() -> None:
    p = proposal_from_plan(
        case_id=CASE, run_no=1, plan=_feasible(), inputs=_inputs(), sanctionable=False
    )
    assert (p.amount_paise, p.tenure_months, p.emi_paise, p.rate_bps) == (
        200_000_000,
        36,
        6_700_000,
        1300,
    )
    assert p.binding_constraint == "REQUESTED"
    assert p.risk_grade == RiskGrade.B
    assert p.rounding_unit_paise == 1_000_000
    assert p.proposal_hash == compute_proposal_hash(p)


def test_t_str_02_sanctionable_is_only_what_the_caller_passes() -> None:
    plan, inp = _feasible(), _inputs()
    assert not proposal_from_plan(
        case_id=CASE, run_no=1, plan=plan, inputs=inp, sanctionable=False
    ).sanctionable
    assert proposal_from_plan(
        case_id=CASE, run_no=1, plan=plan, inputs=inp, sanctionable=True
    ).sanctionable


def test_t_str_03_the_three_scenarios_keep_their_order_and_values() -> None:
    p = proposal_from_plan(
        case_id=CASE, run_no=1, plan=_feasible(), inputs=_inputs(), sanctionable=False
    )
    assert [s.label for s in p.scenarios] == ["REQUESTED", "RECOMMENDED", "CONSERVATIVE"]
    assert [(s.amount_paise, s.tenure_months, s.emi_paise) for s in p.scenarios] == [
        (200_000_000, 36, 6_700_000),
        (200_000_000, 36, 6_700_000),
        (200_000_000, 48, 5_400_000),
    ]


def _none_feasible(reasons: tuple[str, ...]) -> Plan:
    return Plan(
        chosen=None,
        scenarios=(_scn("REQUESTED", 200_000_000, 36, 0, "MIN_TICKET"),),
        reasons=reasons,
    )


def test_t_str_04_no_structure_is_none_feasible_with_zero_amount_and_emi() -> None:
    p = proposal_from_plan(
        case_id=CASE,
        run_no=1,
        plan=_none_feasible(("MIN_TICKET",)),
        inputs=_inputs(),
        sanctionable=True,  # a caller mistake must not make a no-structure proposal sanctionable
    )
    assert p.binding_constraint == "NONE_FEASIBLE"
    assert (p.amount_paise, p.emi_paise, p.sanctionable) == (0, 0, False)
    assert p.tenure_months == 36  # the requested tenure: the contract needs tenure_months >= 1
    assert [s.label for s in p.scenarios] == ["REQUESTED"]  # D-ST-5
    assert p.scenarios[0].binding_constraint == "MIN_TICKET"
    assert p.rate_bps == 1300  # the rate of the REQUESTED scenario when there is one


def test_t_str_05_no_structure_without_a_grade_carries_inconclusive_and_rate_zero() -> None:
    inp = replace(_inputs(), grade=None)
    plan = Plan(chosen=None, scenarios=(), reasons=("RISK_INCONCLUSIVE",))
    p = proposal_from_plan(case_id=CASE, run_no=1, plan=plan, inputs=inp, sanctionable=False)
    assert p.risk_grade == RiskGrade.INCONCLUSIVE
    assert (p.rate_bps, p.scenarios) == (0, ())


def test_t_str_06_reason_codes_become_missing_entries_in_order() -> None:
    assert reasons_as_missing(_none_feasible(("CAPACITY_NOT_POSITIVE", "MIN_TICKET"))) == (
        "CAPACITY_NOT_POSITIVE",
        "MIN_TICKET",
    )
    assert reasons_as_missing(_feasible()) == ()


def test_t_str_07_a_plan_with_a_choice_must_have_no_reasons() -> None:
    bad = Plan(chosen=_feasible().chosen, scenarios=_feasible().scenarios, reasons=("MIN_TICKET",))
    with pytest.raises(ValueError, match="reasons"):
        proposal_from_plan(case_id=CASE, run_no=1, plan=bad, inputs=_inputs(), sanctionable=False)


def test_t_str_08_no_structure_keeps_only_requested_even_if_the_plan_lists_more() -> None:
    plan = Plan(chosen=None, scenarios=_feasible().scenarios, reasons=("CAPACITY_NOT_POSITIVE",))
    p = proposal_from_plan(case_id=CASE, run_no=1, plan=plan, inputs=_inputs(), sanctionable=False)
    assert [s.label for s in p.scenarios] == ["REQUESTED"]
