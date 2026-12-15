"""Structuring planner properties P1 to P14 (docs/architecture/structuring/planner_interface.md,
section 7, and Nikhil's ruling of 15 Dec on D-ST-1 against P5), with hypothesis and the real formula
port. All data is synthetic."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from tests.structuring.planner_support import (
    PORT,
    PRICING,
    TENURES,
    amount,
    by_label,
    capacity,
    inputs,
    labels,
    principal,
)

from saakshya.agents.structuring import planner
from saakshya.agents.structuring.plan_mapping import proposal_from_plan
from saakshya.agents.structuring.planner_port import PlanInputs
from saakshya.contracts.risk import RiskGrade

pytestmark = pytest.mark.unit

# ------------------------------------------------------------------- property tests P1-P14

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
        max_scenarios=draw(st.integers(2, 3)),
        tenure_options_months=tenures,
        policy_max_amount_paise=draw(st.integers(0, 600_000_000)),
        min_dscr=draw(
            st.sampled_from([Decimal("1"), Decimal("1.25"), Decimal("1.5"), Decimal("2.5")])
        ),
    )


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
    # P14: a RECOMMENDED tenure above the requested one offers the effective minimum amount
    # (reading: "above" starts above the smallest allowed tenure too, D-ST-1)
    if p.chosen is not None and p.chosen.tenure_months > max(
        x.requested_tenure_months, x.tenure_options_months[0]
    ):
        assert p.chosen.amount_paise == max(x.min_ticket_paise, x.rounding_unit_paise)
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


@settings(max_examples=500, deadline=None)
@given(
    st.sampled_from([*map(RiskGrade, PRICING)]),
    st.sampled_from(TENURES[:-1]),
    st.integers(1, 20_000_000),
)
def test_p_pln_14_an_extended_tenure_offers_the_effective_minimum(
    grade: RiskGrade, requested_tenure: int, cfads: int
) -> None:
    # P14 (ruling of 15 Dec) where the extension applies: capacities around the point where the
    # tenures at or below the requested one reach the 1 lakh minimum
    x = inputs(
        grade=grade,
        requested_amount_paise=400_000_000,
        requested_tenure_months=requested_tenure,
        cfads_annual_paise=cfads,
    )
    p = planner.plan(x, PORT)
    if p.chosen is None or p.chosen.tenure_months <= requested_tenure:
        return
    effective_minimum = max(x.min_ticket_paise, x.rounding_unit_paise)
    assert p.chosen.amount_paise == effective_minimum
    assert p.chosen.binding_constraint == "DSCR_CAPACITY"
    # it is the FIRST longer tenure where the minimum is feasible
    longer = [t for t in TENURES if requested_tenure < t < p.chosen.tenure_months]
    e = capacity(x)
    assert all(principal(e, PRICING[grade.value], t) < effective_minimum for t in longer)
    assert principal(e, PRICING[grade.value], p.chosen.tenure_months) >= effective_minimum


@settings(max_examples=300, deadline=None)
@given(
    st.builds(
        PlanInputs,
        requested_amount_paise=st.integers(-(10**9), 10**16),
        requested_tenure_months=st.integers(-5, 500),
        cfads_annual_paise=st.one_of(st.none(), st.integers(-(10**16), 10**16)),
        existing_debt_service_annual_paise=st.one_of(st.none(), st.integers(-(10**9), 10**16)),
        grade=GRADES,
        pricing_bps=st.dictionaries(st.sampled_from(list(PRICING)), st.integers(-100, 9000)),
        min_ticket_paise=st.integers(-(10**7), 10**9),
        rounding_unit_paise=st.integers(-(10**6), 10**8),
        max_scenarios=st.integers(-1, 5),
        tenure_options_months=st.lists(st.integers(-5, 500), max_size=6).map(tuple),
        policy_max_amount_paise=st.integers(-(10**9), 10**16),
        min_dscr=st.decimals(min_value=-5, max_value=20, allow_nan=False, places=2),
    )
)
def test_p_pln_15_never_raises_and_every_reason_is_in_the_closed_set(x: PlanInputs) -> None:
    # ruling item 4: input checks live inside plan(); a data problem is no structure with a reason
    # from the closed set, never an exception and never a guess
    p = planner.plan(x, PORT)
    assert set(p.reasons) <= set(planner.REASONS) and len(p.reasons) <= 1
    assert (p.chosen is None) == bool(p.reasons)
    assert len(p.scenarios) <= 3


@settings(max_examples=500, deadline=None)
@given(
    st.sampled_from([*map(RiskGrade, PRICING)]),
    st.integers(1, 11),
    st.integers(1, 20_000_000),
    st.integers(0, 10_000_000),
)
def test_p_pln_05c_monotone_with_a_requested_tenure_below_the_smallest_allowed_one(
    grade: RiskGrade, requested_tenure: int, cfads: int, extra: int
) -> None:
    # P5 under D-ST-7: requested tenure 1 to 11 months, options from 12 (the base candidate)
    x = inputs(
        grade=grade,
        requested_amount_paise=400_000_000,
        requested_tenure_months=requested_tenure,
        cfads_annual_paise=cfads,
    )
    more = replace(x, cfads_annual_paise=cfads + extra)
    assert amount(planner.plan(x, PORT)) <= amount(planner.plan(more, PORT))
