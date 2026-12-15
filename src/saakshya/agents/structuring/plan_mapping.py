"""Map a planner `Plan` into a contract `LoanProposal`, and its reason codes into `missing`.

Owner: Nikhil (Week 3, Row 4, step 4). Allowed imports: contracts, standard library, this package.
Status: IMPLEMENTED. No arithmetic: every number comes from the `Plan` or the `PlanInputs`.
D-ST-3: a plan with no structure becomes a `NONE_FEASIBLE` proposal (amount 0, EMI 0, not
sanctionable, the requested tenure) holding only the REQUESTED scenario (D-ST-5); the reason codes
ride in `AgentOutput.missing` as information only.
"""

from __future__ import annotations

from saakshya.agents.structuring.contract_adapter import build_proposal
from saakshya.agents.structuring.planner_port import Plan, PlanInputs, PlannedScenario
from saakshya.contracts.ids import CaseId
from saakshya.contracts.proposal import LoanProposal, ProposalScenario
from saakshya.contracts.risk import RiskGrade


def reasons_as_missing(plan: Plan) -> tuple[str, ...]:
    """The planner's reason codes, in order, for `AgentOutput.missing` (D-ST-3)."""
    return plan.reasons


def _scenario(planned: PlannedScenario) -> ProposalScenario:
    return ProposalScenario(
        label=planned.label,
        amount_paise=planned.amount_paise,
        tenure_months=planned.tenure_months,
        emi_paise=planned.emi_paise,
        rate_bps=planned.rate_bps,
        binding_constraint=planned.binding_constraint,
    )


def proposal_from_plan(
    *,
    case_id: CaseId,
    run_no: int,
    plan: Plan,
    inputs: PlanInputs,
    sanctionable: bool,
) -> LoanProposal:
    """`sanctionable` is the caller's answer from the PROPOSAL-stage policy check (step 6); it is
    forced to False when there is no structure, whatever the caller passes."""
    scenarios = tuple(_scenario(s) for s in plan.scenarios)
    grade = inputs.grade if inputs.grade is not None else RiskGrade.INCONCLUSIVE
    chosen = plan.chosen
    if chosen is not None:
        if plan.reasons:
            raise ValueError("a plan with a chosen scenario must have no reasons")
        return build_proposal(
            case_id=case_id,
            run_no=run_no,
            amount_paise=chosen.amount_paise,
            tenure_months=chosen.tenure_months,
            emi_paise=chosen.emi_paise,
            rate_bps=chosen.rate_bps,
            binding_constraint=chosen.binding_constraint,
            risk_grade=grade,
            sanctionable=sanctionable,
            rounding_unit_paise=inputs.rounding_unit_paise,
            scenarios=scenarios,
        )
    requested = next((s for s in plan.scenarios if s.label == "REQUESTED"), None)
    return build_proposal(
        case_id=case_id,
        run_no=run_no,
        amount_paise=0,
        tenure_months=inputs.requested_tenure_months,
        emi_paise=0,
        rate_bps=requested.rate_bps if requested is not None else 0,
        binding_constraint="NONE_FEASIBLE",
        risk_grade=grade,
        sanctionable=False,
        rounding_unit_paise=inputs.rounding_unit_paise,
        scenarios=tuple(s for s in scenarios if s.label == "REQUESTED"),
    )
