"""Structuring planner rules (Week 3 row 2): examples for docs/architecture/structuring/planner_interface.md,
sections 3 to 6 and D-ST-1 to D-ST-5. Every expected number comes from the kernel through the real
formula port (`KernelFormulaPort`). All data is synthetic."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

import pytest
from tests.structuring.planner_support import (
    LAKH,
    PORT,
    PRICING,
    InconclusivePort,
    amount,
    by_label,
    cfads_for_capacity,
    emi,
    inputs,
    labels,
    largest_capacity_below,
    principal,
)

from saakshya.agents.structuring import planner
from saakshya.agents.structuring.plan_mapping import proposal_from_plan
from saakshya.contracts.risk import RiskGrade

pytestmark = pytest.mark.unit


# ----------------------------------------------------------------- golden figures (note 4.3)


def test_t_pln_01_golden_figures_of_the_worked_example_come_from_the_kernel() -> None:
    # note 4.3: exact Fraction maths; the EMI rounds UP, so 13,866,132 and not "about 13,866,131"
    assert principal(12_000_000, 1500, 36) == 346_167_208
    assert emi(346_000_000, 1500, 36) == 11_994_204
    assert emi(400_000_000, 1500, 36) == 13_866_132


def test_t_pln_02_the_worked_example_through_the_planner() -> None:
    # design section 2: capacity 12,000,000 a month, grade C (1500 bps), 36 months, Rs 40 crore
    # (400,000,000 paise) requested under the 500,000,000 cap: the capacity principal
    # 346,167,208 is the minimum (DSCR_CAPACITY), rounded down to the 1,000,000 unit: 346,000,000
    x = inputs(
        requested_amount_paise=400_000_000,
        cfads_annual_paise=cfads_for_capacity(12_000_000),
        rounding_unit_paise=1_000_000,
        min_ticket_paise=10_000_000,
    )
    p = planner.plan(x, PORT)
    assert p.chosen is not None and p.reasons == ()
    assert (p.chosen.amount_paise, p.chosen.tenure_months) == (346_000_000, 36)
    assert (p.chosen.emi_paise, p.chosen.rate_bps) == (11_994_204, 1500)
    assert p.chosen.binding_constraint == "DSCR_CAPACITY"
    # REQUESTED is shown as asked: 400,000,000 over 36 months is above the capacity principal
    requested = by_label(p, "REQUESTED")
    assert (requested.amount_paise, requested.tenure_months) == (400_000_000, 36)
    assert (requested.emi_paise, requested.binding_constraint) == (13_866_132, "DSCR_CAPACITY")


# ------------------------------------------------------------------ binding and tie order


def test_t_pln_03_tie_order_policy_cap_then_dscr_capacity_then_requested() -> None:
    e = 12_000_000
    p36 = principal(e, 1500, 36)  # 346,167,208, not a multiple of the unit: ties are on exact paise
    x = inputs(cfads_annual_paise=cfads_for_capacity(e), rounding_unit_paise=1_000_000)
    all_equal = planner.plan(
        replace(x, requested_amount_paise=p36, policy_max_amount_paise=p36), PORT
    )
    assert all_equal.chosen is not None
    assert all_equal.chosen.binding_constraint == "POLICY_CAP"
    capacity_and_requested = planner.plan(
        replace(x, requested_amount_paise=p36, policy_max_amount_paise=p36 + 1), PORT
    )
    assert capacity_and_requested.chosen is not None
    assert capacity_and_requested.chosen.binding_constraint == "DSCR_CAPACITY"
    requested_only = planner.plan(replace(x, requested_amount_paise=p36 - 1), PORT)
    assert requested_only.chosen is not None
    assert requested_only.chosen.binding_constraint == "REQUESTED"
    # rounding goes DOWN to the unit after the minimum is taken
    assert all_equal.chosen.amount_paise == 346_000_000


def test_t_pln_04_policy_cap_binds_below_requested_and_capacity() -> None:
    p = planner.plan(
        inputs(requested_amount_paise=60 * LAKH, policy_max_amount_paise=45 * LAKH), PORT
    )
    assert p.chosen is not None
    assert (p.chosen.amount_paise, p.chosen.binding_constraint) == (45 * LAKH, "POLICY_CAP")
    assert by_label(p, "REQUESTED").binding_constraint == "POLICY_CAP"  # the request breaks the cap


def test_t_pln_05_each_grade_uses_its_pricing_rate() -> None:
    for grade, rate in PRICING.items():
        p = planner.plan(inputs(grade=RiskGrade(grade)), PORT)
        assert p.chosen is not None and p.chosen.rate_bps == rate
        assert all(s.rate_bps == rate for s in p.scenarios)


# ------------------------------------------------------------- D-ST-1 tenures and extension


def test_t_pln_06_d_st_1_only_tenures_at_or_below_the_requested_one_when_one_reaches_the_minimum() -> (
    None
):
    # Rs 40 lakh over 36 months fits easily: candidates 12, 24, 36 all give 40 lakh (REQUESTED
    # binds); D-ST-2 takes the largest amount and, on the tie, the shortest tenure: 12 months
    p = planner.plan(inputs(), PORT)
    assert p.chosen is not None
    assert (p.chosen.amount_paise, p.chosen.tenure_months) == (40 * LAKH, 12)
    assert p.chosen.binding_constraint == "REQUESTED"


def test_t_pln_06b_d_st_2_a_longer_tenure_with_a_strictly_larger_amount_wins() -> None:
    # capacity binds at every candidate: 12 and 24 months give strictly less than 36, so D-ST-2
    # (largest amount, ties to the shortest) takes 36; a planner that always took the shortest
    # tenure would answer 12 months and fail here
    x = inputs(
        requested_amount_paise=400_000_000,
        cfads_annual_paise=cfads_for_capacity(12_000_000),
    )
    unit = x.rounding_unit_paise
    by_tenure = {t: principal(12_000_000, 1500, t) // unit * unit for t in (12, 24, 36)}
    assert by_tenure[12] < by_tenure[24] < by_tenure[36] == 346_000_000
    p = planner.plan(x, PORT)
    assert p.chosen is not None
    assert (p.chosen.tenure_months, p.chosen.amount_paise) == (36, by_tenure[36])
    assert p.chosen.amount_paise > by_tenure[12]


def test_t_pln_06c_p5_with_a_requested_tenure_below_the_smallest_allowed_one() -> None:
    # D-ST-7: requested 6 months, options from 12: 12 is the base candidate with the full amount.
    # More CFADS never lowers the amount, across the point where 12 months reaches the minimum
    e = largest_capacity_below(LAKH, 1500, 12)
    amounts = [
        amount(
            planner.plan(
                inputs(requested_tenure_months=6, cfads_annual_paise=cfads_for_capacity(c)), PORT
            )
        )
        for c in (e - 1000, e, e + 1, e + 1000, 2 * e, 10 * e)
    ]
    assert amounts == sorted(amounts)
    assert amounts[1] == LAKH  # just below: the extension to 24 offers only the minimum (D-ST-6)
    assert amounts[2] == LAKH and amounts[-1] > LAKH  # 12 months now feasible, full amount above


def test_t_pln_07_d_st_1_below_the_smallest_allowed_tenure_uses_the_smallest() -> None:
    # D-ST-7 (Nikhil, 15 Dec): the smallest allowed tenure is the base candidate and offers the
    # full feasible amount; the extension rule (minimum amount only, P14) starts above it
    p = planner.plan(inputs(requested_tenure_months=6), PORT)
    assert p.chosen is not None and p.chosen.tenure_months == 12
    assert p.chosen.amount_paise == 40 * LAKH
    # the tenure difference is visible in the scenario, not as a binding (D-ST-1, D-ST-4)
    assert p.chosen.binding_constraint == "REQUESTED"
    assert by_label(p, "REQUESTED").tenure_months == 6


def test_t_pln_08_d_st_1_extends_upward_only_when_no_candidate_reaches_the_minimum() -> None:
    # a capacity whose 12-month principal is just below the 1 lakh effective minimum: the
    # 24-month principal clears it (about 1.9 lakh)
    e = largest_capacity_below(LAKH, 1500, 12)
    assert principal(e, 1500, 24) >= LAKH
    p = planner.plan(
        inputs(requested_tenure_months=12, cfads_annual_paise=cfads_for_capacity(e)), PORT
    )
    assert p.chosen is not None and p.chosen.tenure_months == 24
    # option C (Nikhil, 15 Dec; P14): a tenure above the requested one offers the effective
    # minimum amount, not the full 24-month capacity amount
    assert (p.chosen.amount_paise, p.chosen.binding_constraint) == (LAKH, "DSCR_CAPACITY")
    assert p.chosen.emi_paise == emi(LAKH, 1500, 24)
    assert by_label(p, "REQUESTED").binding_constraint == "DSCR_CAPACITY"


def test_t_pln_08b_the_extension_never_lowers_the_amount_as_capacity_grows() -> None:
    # the P5 case found with the real kernel: just below and just above the capacity at which
    # 12 months reaches the minimum, the amount must not fall
    e = largest_capacity_below(LAKH, 1500, 12)
    below = planner.plan(
        inputs(requested_tenure_months=12, cfads_annual_paise=cfads_for_capacity(e)), PORT
    )
    above = planner.plan(
        inputs(requested_tenure_months=12, cfads_annual_paise=cfads_for_capacity(e + 1)), PORT
    )
    assert below.chosen is not None and above.chosen is not None
    assert (above.chosen.amount_paise, above.chosen.tenure_months) == (LAKH, 12)
    assert below.chosen.amount_paise <= above.chosen.amount_paise


def test_t_pln_08c_the_note_example_for_p5_with_p14() -> None:
    # planner note section 7 (PR #205): rate 1500 bp, tenures 12 to 60, requested 12 months,
    # minimum 10,000,000, request and cap 500,000,000
    x = inputs(requested_tenure_months=12, requested_amount_paise=500_000_000)
    below = planner.plan(replace(x, cfads_annual_paise=13_400_000), PORT).chosen
    above = planner.plan(replace(x, cfads_annual_paise=13_600_000), PORT).chosen
    assert below is not None and above is not None
    assert (below.amount_paise, below.tenure_months) == (10_000_000, 24)
    assert (above.amount_paise, above.tenure_months) == (10_000_000, 12)


def test_t_pln_09_d_st_4_tenure_limit_only_above_the_longest_allowed_tenure() -> None:
    e = 1_000_000  # a capacity that binds at every allowed tenure for a Rs 4 crore request
    x = inputs(
        requested_amount_paise=400_000_000,
        cfads_annual_paise=cfads_for_capacity(e),
        requested_tenure_months=84,
    )
    p = planner.plan(x, PORT)
    assert p.chosen is not None and p.chosen.tenure_months == 60
    assert p.chosen.binding_constraint == "TENURE_LIMIT"
    within = planner.plan(replace(x, requested_tenure_months=60), PORT)
    assert within.chosen is not None
    assert within.chosen.binding_constraint == "DSCR_CAPACITY"
    # the cap binding is never replaced by TENURE_LIMIT
    capped = planner.plan(
        replace(x, cfads_annual_paise=600 * LAKH, policy_max_amount_paise=30 * LAKH), PORT
    )
    assert capped.chosen is not None and capped.chosen.binding_constraint == "POLICY_CAP"


# --------------------------------------------------------------------- D-ST-5 scenarios


def test_t_pln_10_d_st_5_conservative_is_the_same_amount_at_the_next_longer_tenure() -> None:
    p = planner.plan(inputs(), PORT)
    assert labels(p) == ["REQUESTED", "RECOMMENDED", "CONSERVATIVE"]
    chosen, conservative = by_label(p, "RECOMMENDED"), by_label(p, "CONSERVATIVE")
    assert chosen == p.chosen
    assert (conservative.amount_paise, conservative.tenure_months) == (chosen.amount_paise, 24)
    assert conservative.emi_paise == emi(chosen.amount_paise, 1500, 24)
    assert conservative.emi_paise <= chosen.emi_paise


def test_t_pln_11_d_st_5_conservative_one_unit_lower_at_the_longest_tenure() -> None:
    e = 1_000_000
    x = inputs(requested_amount_paise=400_000_000, cfads_annual_paise=cfads_for_capacity(e))
    p = planner.plan(replace(x, requested_tenure_months=60), PORT)
    assert p.chosen is not None and p.chosen.tenure_months == 60
    conservative = by_label(p, "CONSERVATIVE")
    unit = x.rounding_unit_paise
    assert (conservative.amount_paise, conservative.tenure_months) == (
        p.chosen.amount_paise - unit,
        60,
    )
    assert conservative.emi_paise == emi(p.chosen.amount_paise - unit, 1500, 60)


def test_t_pln_12_d_st_5_conservative_omitted_below_the_effective_minimum() -> None:
    # one tenure only, chosen amount exactly the minimum: neither variant exists
    p = planner.plan(inputs(requested_amount_paise=LAKH, tenure_options_months=(36,)), PORT)
    assert p.chosen is not None and p.chosen.amount_paise == LAKH
    assert labels(p) == ["REQUESTED", "RECOMMENDED"]


def test_t_pln_13_max_scenarios_below_three_drops_only_conservative() -> None:
    p = planner.plan(inputs(max_scenarios=2), PORT)
    assert labels(p) == ["REQUESTED", "RECOMMENDED"]


def test_t_pln_13b_max_scenarios_below_2_is_a_bundle_fault_and_gives_no_structure() -> None:
    # note (PR #205): "a value below 2 is a policy-bundle fault". The bundle validator still
    # accepts 1 (it refuses only < 1), so the planner checks it itself: a data problem gives no
    # structure with a reason from the closed set (ruling item 4), here FORMULA_INCONCLUSIVE
    p = planner.plan(inputs(max_scenarios=1), PORT)
    assert (p.chosen, p.reasons, labels(p)) == (None, ("FORMULA_INCONCLUSIVE",), ["REQUESTED"])


def test_t_pln_14_feasible_requested_binds_requested() -> None:
    p = planner.plan(inputs(), PORT)
    requested = by_label(p, "REQUESTED")
    assert (requested.amount_paise, requested.tenure_months) == (40 * LAKH, 36)
    assert requested.binding_constraint == "REQUESTED"
    assert requested.emi_paise == emi(40 * LAKH, 1500, 36)


# ---------------------------------------------------------- D-ST-3 no structure and reasons


@pytest.mark.parametrize("grade", [None, RiskGrade.INCONCLUSIVE])
def test_t_pln_15_missing_grade_gives_risk_inconclusive(grade: RiskGrade | None) -> None:
    p = planner.plan(inputs(grade=grade), PORT)
    assert (p.chosen, p.reasons, labels(p)) == (None, ("RISK_INCONCLUSIVE",), ["REQUESTED"])


@pytest.mark.parametrize(
    "changes",
    [
        {"cfads_annual_paise": None},
        {"existing_debt_service_annual_paise": None},
        {"min_dscr": Decimal("11")},
    ],
)
def test_t_pln_16_capacity_inconclusive(changes: dict[str, object]) -> None:
    p = planner.plan(inputs(**changes), PORT)
    assert (p.chosen, p.reasons, labels(p)) == (None, ("CAPACITY_INCONCLUSIVE",), ["REQUESTED"])


@pytest.mark.parametrize("cfads", [0, -5 * LAKH, 10 * LAKH])
def test_t_pln_17_capacity_zero_or_negative(cfads: int) -> None:
    # 10 lakh of CFADS against 20 lakh of existing debt service: the kernel answers 0
    p = planner.plan(
        inputs(cfads_annual_paise=cfads, existing_debt_service_annual_paise=20 * LAKH), PORT
    )
    assert (p.chosen, p.reasons) == (None, ("CAPACITY_NOT_POSITIVE",))
    assert by_label(p, "REQUESTED").binding_constraint == "DSCR_CAPACITY"


@pytest.mark.parametrize("requested", [0, LAKH - 1, LAKH // 2])
def test_t_pln_18_requested_below_the_minimum_ticket(requested: int) -> None:
    p = planner.plan(inputs(requested_amount_paise=requested), PORT)
    assert (p.chosen, p.reasons, labels(p)) == (None, ("MIN_TICKET",), ["REQUESTED"])
    assert by_label(p, "REQUESTED").binding_constraint == "MIN_TICKET"


def test_t_pln_19_an_amount_that_rounds_down_to_zero_is_below_the_minimum() -> None:
    # a policy cap one paise under the unit: the minimum rounds down to 0, never a 0 structure
    unit = LAKH // 10
    p = planner.plan(inputs(policy_max_amount_paise=unit - 1), PORT)
    assert (p.chosen, p.reasons) == (None, ("MIN_TICKET",))
    assert by_label(p, "REQUESTED").binding_constraint == "POLICY_CAP"


def test_t_pln_19b_effective_minimum_is_the_larger_of_ticket_and_unit() -> None:
    # the bundle makes the ticket a multiple of the unit, so the effective minimum is the ticket;
    # one unit under it is below the minimum, the ticket itself is feasible
    unit = LAKH // 10
    assert planner.plan(inputs(requested_amount_paise=LAKH - unit), PORT).reasons == ("MIN_TICKET",)
    at_ticket = planner.plan(inputs(requested_amount_paise=LAKH), PORT)
    assert at_ticket.chosen is not None and at_ticket.chosen.amount_paise == LAKH


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        # the amount rules cannot be applied: no amount can be shown to reach the minimum
        ({"min_ticket_paise": LAKH + 1}, "MIN_TICKET"),  # not a multiple of the unit
        ({"min_ticket_paise": 0}, "MIN_TICKET"),
        ({"rounding_unit_paise": 0}, "MIN_TICKET"),
        ({"rounding_unit_paise": -LAKH}, "MIN_TICKET"),
        # the tenure or scenario settings are out of the formulas' range
        ({"tenure_options_months": (24, 12)}, "FORMULA_INCONCLUSIVE"),
        ({"tenure_options_months": (12, 12)}, "FORMULA_INCONCLUSIVE"),
        ({"tenure_options_months": ()}, "FORMULA_INCONCLUSIVE"),
        ({"tenure_options_months": (0, 12)}, "FORMULA_INCONCLUSIVE"),
        ({"tenure_options_months": (12, 361)}, "FORMULA_INCONCLUSIVE"),
        ({"max_scenarios": 0}, "FORMULA_INCONCLUSIVE"),
        ({"max_scenarios": 1}, "FORMULA_INCONCLUSIVE"),
        ({"max_scenarios": 4}, "FORMULA_INCONCLUSIVE"),
        # no usable rate for the grade
        ({"pricing_bps": {"A": 1100}}, "RISK_INCONCLUSIVE"),
        ({"pricing_bps": {**PRICING, "C": -1}}, "RISK_INCONCLUSIVE"),
    ],
)
def test_t_pln_19c_a_data_problem_gives_no_structure_with_a_closed_set_reason(
    changes: dict[str, object], reason: str
) -> None:
    # item 4 of the 15 Dec ruling: input checks live inside plan(), never an exception, never a
    # guess. The bundle validator already refuses every one of these values
    p = planner.plan(inputs(**changes), PORT)
    assert (p.chosen, p.reasons, labels(p)) == (None, (reason,), ["REQUESTED"])
    assert reason in planner.REASONS


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"requested_amount_paise": -1}, "MIN_TICKET"),
        ({"requested_tenure_months": 0}, "FORMULA_INCONCLUSIVE"),
    ],
)
def test_t_pln_19d_a_request_no_scenario_can_hold_gives_an_empty_list(
    changes: dict[str, object], reason: str
) -> None:
    # LoanApplication forbids these; a REQUESTED scenario with them would break ProposalScenario,
    # so the list is empty (plan_mapping handles a missing REQUESTED scenario)
    p = planner.plan(inputs(**changes), PORT)
    assert (p.chosen, p.scenarios, p.reasons) == (None, (), (reason,))


@pytest.mark.parametrize("formula_id", ["MAX_PRINCIPAL_FOR_EMI", "EMI_AMORT"])
def test_t_pln_20_a_formula_inconclusive_is_never_guessed(formula_id: str) -> None:
    p = planner.plan(inputs(), InconclusivePort(formula_id))
    assert p.chosen is None and "FORMULA_INCONCLUSIVE" in p.reasons
    assert labels(p) == ["REQUESTED"]


def test_t_pln_21_capacity_formula_inconclusive_is_capacity_inconclusive() -> None:
    p = planner.plan(inputs(), InconclusivePort("DSCR_EMI_CAPACITY"))
    assert (p.chosen, p.reasons) == (None, ("CAPACITY_INCONCLUSIVE",))


def test_t_pln_21b_reading_1_requested_binds_none_feasible_when_nothing_else_fails() -> None:
    # ruling item 2: grade or capacity INCONCLUSIVE and no other failure: REQUESTED binds
    # NONE_FEASIBLE and the reason is in `reasons`; no EMI is invented (no rate: EMI 0, rate 0)
    no_grade = planner.plan(inputs(grade=None), PORT)
    requested = by_label(no_grade, "REQUESTED")
    assert (requested.emi_paise, requested.rate_bps) == (0, 0)
    assert (requested.binding_constraint, no_grade.reasons) == (
        "NONE_FEASIBLE",
        ("RISK_INCONCLUSIVE",),
    )
    # with a grade the rate is known, so the EMI of the request is the formula's, not a guess
    no_capacity = planner.plan(inputs(cfads_annual_paise=None), PORT)
    requested = by_label(no_capacity, "REQUESTED")
    assert (requested.emi_paise, requested.rate_bps) == (emi(40 * LAKH, 1500, 36), 1500)
    assert (requested.binding_constraint, no_capacity.reasons) == (
        "NONE_FEASIBLE",
        ("CAPACITY_INCONCLUSIVE",),
    )
    # another failure that is known still names itself
    over_cap = planner.plan(inputs(grade=None, requested_amount_paise=600_000_000), PORT)
    assert by_label(over_cap, "REQUESTED").binding_constraint == "POLICY_CAP"
    under_ticket = planner.plan(inputs(grade=None, requested_amount_paise=LAKH - 1), PORT)
    assert by_label(under_ticket, "REQUESTED").binding_constraint == "MIN_TICKET"


@pytest.mark.parametrize("changes", [{"grade": None}, {"cfads_annual_paise": None}])
def test_t_pln_21c_contract_accepts_emi_0_and_rate_0_in_the_requested_scenario(
    changes: dict[str, object],
) -> None:
    # ProposalScenario has emi_paise >= 0 and rate_bps >= 0, so the REQUESTED scenario stays
    x = inputs(**changes)
    proposal = proposal_from_plan(
        case_id="CASE-PLN", run_no=1, plan=planner.plan(x, PORT), inputs=x, sanctionable=False
    )
    assert proposal.binding_constraint == "NONE_FEASIBLE"
    assert [(s.label, s.binding_constraint) for s in proposal.scenarios] == [
        ("REQUESTED", "NONE_FEASIBLE")
    ]


def test_t_pln_21d_capacity_inconclusive_proposal_has_no_amount_even_with_a_real_requested_emi() -> (
    None
):
    # grade known (C, 1500 bp), capacity INCONCLUSIVE: the REQUESTED scenario carries the real
    # EMI of the request with binding NONE_FEASIBLE (accepted), but the proposal itself is the
    # no-structure shape: amount 0, EMI 0, not sanctionable, even when the caller passes True
    x = inputs(cfads_annual_paise=None)
    proposal = proposal_from_plan(
        case_id="CASE-PLN", run_no=1, plan=planner.plan(x, PORT), inputs=x, sanctionable=True
    )
    assert (proposal.amount_paise, proposal.emi_paise, proposal.sanctionable) == (0, 0, False)
    assert proposal.binding_constraint == "NONE_FEASIBLE"
    assert (proposal.tenure_months, proposal.rate_bps) == (36, 1500)
    (requested,) = proposal.scenarios
    assert (requested.label, requested.binding_constraint) == ("REQUESTED", "NONE_FEASIBLE")
    assert requested.emi_paise == emi(40 * LAKH, 1500, 36) > 0


def test_t_pln_22_no_structure_maps_to_a_valid_none_feasible_proposal() -> None:
    x = inputs(requested_amount_paise=LAKH // 2)
    proposal = proposal_from_plan(
        case_id="CASE-PLN", run_no=1, plan=planner.plan(x, PORT), inputs=x, sanctionable=True
    )
    assert (proposal.amount_paise, proposal.emi_paise, proposal.sanctionable) == (0, 0, False)
    assert proposal.binding_constraint == "NONE_FEASIBLE"
    assert [s.label for s in proposal.scenarios] == ["REQUESTED"]
