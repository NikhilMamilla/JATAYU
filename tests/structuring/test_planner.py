"""Structuring planner (Week 3 row 2): docs/architecture/structuring/planner_interface.md.

Every expected number is taken from the kernel through the real formula port
(`KernelFormulaPort`, the object the graph puts in `ctx.formulas`), never from the design's
approximate figures. All data is synthetic; the policy values are the shipped invented ones
(`config/policy/lending_policy_v1.yaml`).
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from saakshya.agents.structuring import planner
from saakshya.agents.structuring.plan_mapping import proposal_from_plan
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

pytestmark = pytest.mark.unit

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


def test_t_pln_07_d_st_1_below_the_smallest_allowed_tenure_uses_the_smallest() -> None:
    p = planner.plan(inputs(requested_tenure_months=6), PORT)
    assert p.chosen is not None and p.chosen.tenure_months == 12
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
    # ASSUMPTION pending Nikhil (P5 against D-ST-1): a tenure above the requested one offers
    # the effective minimum amount, not the full 24-month capacity amount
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


def test_t_pln_19c_inputs_the_bundle_validator_forbids_are_refused() -> None:
    with pytest.raises(ValueError, match="multiple"):
        planner.plan(inputs(min_ticket_paise=LAKH + 1), PORT)
    with pytest.raises(ValueError, match="increasing"):
        planner.plan(inputs(tenure_options_months=(24, 12)), PORT)


@pytest.mark.parametrize("formula_id", ["MAX_PRINCIPAL_FOR_EMI", "EMI_AMORT"])
def test_t_pln_20_a_formula_inconclusive_is_never_guessed(formula_id: str) -> None:
    p = planner.plan(inputs(), InconclusivePort(formula_id))
    assert p.chosen is None and "FORMULA_INCONCLUSIVE" in p.reasons
    assert labels(p) == ["REQUESTED"]


def test_t_pln_21_capacity_formula_inconclusive_is_capacity_inconclusive() -> None:
    p = planner.plan(inputs(), InconclusivePort("DSCR_EMI_CAPACITY"))
    assert (p.chosen, p.reasons) == (None, ("CAPACITY_INCONCLUSIVE",))


def test_t_pln_22_no_structure_maps_to_a_valid_none_feasible_proposal() -> None:
    x = inputs(requested_amount_paise=LAKH // 2)
    proposal = proposal_from_plan(
        case_id="CASE-PLN", run_no=1, plan=planner.plan(x, PORT), inputs=x, sanctionable=True
    )
    assert (proposal.amount_paise, proposal.emi_paise, proposal.sanctionable) == (0, 0, False)
    assert proposal.binding_constraint == "NONE_FEASIBLE"
    assert [s.label for s in proposal.scenarios] == ["REQUESTED"]


# ------------------------------------------------------------------- property tests P1-P13

GRADES = st.sampled_from([*map(RiskGrade, PRICING), RiskGrade.INCONCLUSIVE, None])


@st.composite
def plan_inputs(draw: st.DrawFn) -> PlanInputs:
    unit = draw(st.sampled_from([100_000, 1_000_000, 5_000_000]))
    tenures = tuple(sorted(draw(st.sets(st.integers(1, 360), min_size=1, max_size=6))))
    return PlanInputs(
        requested_amount_paise=draw(st.integers(0, 800_000_000)),
        requested_tenure_months=draw(st.integers(1, 400)),
        cfads_annual_paise=draw(st.one_of(st.none(), st.integers(-100_000_000, 2_000_000_000))),
        existing_debt_service_annual_paise=draw(st.one_of(st.none(), st.integers(0, 500_000_000))),
        grade=draw(GRADES),
        pricing_bps=PRICING,
        min_ticket_paise=unit * draw(st.integers(1, 20)),
        rounding_unit_paise=unit,
        max_scenarios=draw(st.integers(1, 3)),
        tenure_options_months=tenures,
        policy_max_amount_paise=draw(st.integers(0, 600_000_000)),
        min_dscr=draw(
            st.sampled_from([Decimal("1"), Decimal("1.25"), Decimal("1.5"), Decimal("2.5")])
        ),
    )


def amount(p: Plan) -> int:
    return p.chosen.amount_paise if p.chosen is not None else 0


@settings(max_examples=300, deadline=None)
@given(plan_inputs())
def test_p_pln_01_to_04_and_06_and_13_bounds_of_every_chosen_amount(x: PlanInputs) -> None:
    p = planner.plan(x, PORT)
    if p.chosen is None:
        return
    c, effective_minimum = p.chosen, max(x.min_ticket_paise, x.rounding_unit_paise)
    e = capacity(x)
    assert c.amount_paise <= x.requested_amount_paise  # P1
    assert c.amount_paise <= x.policy_max_amount_paise  # P2
    assert c.amount_paise <= principal(e, c.rate_bps, c.tenure_months)  # P3
    assert c.emi_paise <= e  # P4
    assert c.amount_paise % x.rounding_unit_paise == 0  # P6
    feasible = [c, *(s for s in p.scenarios if s.label == "CONSERVATIVE")]
    requested = by_label(p, "REQUESTED")
    if requested.binding_constraint == "REQUESTED":
        feasible.append(requested)
    assert all(s.amount_paise >= effective_minimum for s in feasible)  # P13


@settings(max_examples=300, deadline=None)
@given(plan_inputs(), st.integers(0, 500_000_000))
def test_p_pln_05_more_dscr_capacity_never_lowers_the_amount(x: PlanInputs, extra: int) -> None:
    if x.cfads_annual_paise is None:
        return
    more = replace(x, cfads_annual_paise=x.cfads_annual_paise + extra)
    assert amount(planner.plan(x, PORT)) <= amount(planner.plan(more, PORT))


@settings(max_examples=200, deadline=None)
@given(plan_inputs())
def test_p_pln_07_idempotent_with_the_same_proposal_hash(x: PlanInputs) -> None:
    first, second = planner.plan(x, PORT), planner.plan(x, PORT)
    assert first == second
    hashes = {
        proposal_from_plan(
            case_id="CASE-P7", run_no=1, plan=p, inputs=x, sanctionable=False
        ).proposal_hash
        for p in (first, second)
    }
    assert len(hashes) == 1


@settings(max_examples=300, deadline=None)
@given(plan_inputs())
def test_p_pln_08_09_10_11_12_shape_of_every_plan(x: PlanInputs) -> None:
    p = planner.plan(x, PORT)
    names = labels(p)
    # P11: order, no repeat, REQUESTED first, RECOMMENDED iff chosen, CONSERVATIVE only with it
    assert names[0] == "REQUESTED" and len(names) == len(set(names)) <= 3
    assert names == [n for n in ("REQUESTED", "RECOMMENDED", "CONSERVATIVE") if n in names]
    assert ("RECOMMENDED" in names) == (p.chosen is not None)
    assert "CONSERVATIVE" not in names or "RECOMMENDED" in names
    # P8, P10: no structure is a valid NONE_FEASIBLE proposal holding only REQUESTED
    proposal = proposal_from_plan(case_id="CASE-P10", run_no=1, plan=p, inputs=x, sanctionable=True)
    if p.chosen is None:
        assert p.reasons and set(p.reasons) <= set(planner.REASONS)
        assert names == ["REQUESTED"]
        assert (proposal.amount_paise, proposal.emi_paise, proposal.sanctionable) == (0, 0, False)
        assert proposal.binding_constraint == "NONE_FEASIBLE"
    else:
        assert p.reasons == ()
        assert by_label(p, "RECOMMENDED") == p.chosen
    # P9: the CONSERVATIVE EMI is at most the RECOMMENDED EMI
    if "CONSERVATIVE" in names and p.chosen is not None:
        assert by_label(p, "CONSERVATIVE").emi_paise <= p.chosen.emi_paise
    # P12: binding values per scenario
    requested = by_label(p, "REQUESTED")
    assert requested.binding_constraint in {
        "REQUESTED",
        "MIN_TICKET",
        "DSCR_CAPACITY",
        "POLICY_CAP",
        "TENURE_LIMIT",
        "NONE_FEASIBLE",
    }
    for s in p.scenarios:
        if s.binding_constraint == "TENURE_LIMIT":
            assert x.requested_tenure_months > max(x.tenure_options_months)


@settings(max_examples=500, deadline=None)
@given(
    st.sampled_from([*map(RiskGrade, PRICING)]),
    st.sampled_from(TENURES[:-1]),
    st.integers(1, 20_000_000),
    st.integers(0, 10_000_000),
)
def test_p_pln_05b_monotone_where_the_tenure_extension_applies(
    grade: RiskGrade, requested_tenure: int, cfads: int, extra: int
) -> None:
    # P5 with the shipped bundle, a large request and capacities around the point where the
    # shortest tenures reach the 1 lakh minimum: the region where D-ST-1 extends upward (at
    # 1500 bps the 12-month minimum is reached near CFADS 13.5 million). Checked to fail under
    # the plain reading of D-ST-1 (full capacity amount at the extended tenure).
    x = inputs(
        grade=grade,
        requested_amount_paise=400_000_000,
        requested_tenure_months=requested_tenure,
        cfads_annual_paise=cfads,
    )
    more = replace(x, cfads_annual_paise=cfads + extra)
    assert amount(planner.plan(x, PORT)) <= amount(planner.plan(more, PORT))
