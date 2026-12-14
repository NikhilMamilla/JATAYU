# Structuring planner: interface note for Sathwik

Owner: Nikhil. For: Sathwik (`agents/structuring/planner.py`). Due: Wed 16 Dec 2026, 10:00. Status: DRAFT, written Mon 14 Dec 2026 against `integration` d4c09ef.

> **SYNTHETIC.** Every policy number quoted here is an invented value from `config/policy/lending_policy_v1.yaml`, not any real lender's policy.

## 0. How to read this note

- **Rules** come only from `structuring_design.md` (called "the design" below, section numbers are its own) or from `HANDOVER_TO_NIKHIL.md` ("the handover"). Each rule is quoted. Where the design is silent I say so in section 9 and I do **not** supply a rule. Do not guess either: ask.
- **Contract and kernel facts** (types, validators, rounding of the formulas) are read from the code on d4c09ef and named with their file.
- **The function signature in section 1 is a proposal.** The design never says what the planner is, what it takes or what it returns. The split (planner computes, the agent reads the case and writes) is the one thing this note adds. It is needed to give you a signature at all, and the design's own sentence "EMI and capacity maths only through `FormulaPort`" is the reason the planner gets the port as a parameter. Everything inside the signature is traced to a design line.
- Out of scope here: the agent body (reading the case, writing the proposal, metric and finding), the LLM (the design gives it no numeric role, section 5) and the `ctx.policy` check of step 6.

## 1. Signature (proposal)

```python
# agents/structuring/planner.py
# Allowed imports (module header of agent.py): contracts, kernel, ports.

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from saakshya.contracts.ports import FormulaPort
from saakshya.contracts.proposal import BindingConstraint, ScenarioLabel
from saakshya.contracts.risk import RiskGrade

@dataclass(frozen=True, slots=True)
class PlanInputs:
    requested_amount_paise: int            # LoanApplication.requested_amount_paise
    requested_tenure_months: int           # LoanApplication.tenure_months
    cfads_annual_paise: int                # Cash-Flow metric CFADS_ANNUAL (signed)
    existing_debt_service_annual_paise: int  # Cash-Flow metric DEBT_SERVICE_ANNUAL (>= 0)
    grade: RiskGrade | None                # RiskAssessment.grade; None or INCONCLUSIVE = missing
    pricing_bps: Mapping[str, int]         # bundle.pricing: grade letter -> rate_bps
    min_ticket_paise: int                  # bundle.structuring.min_ticket_paise
    rounding_unit_paise: int               # bundle.structuring.rounding_unit_paise
    max_scenarios: int                     # bundle.structuring.max_scenarios
    tenure_options_months: tuple[int, ...] # bundle.structuring.tenure_options_months
    policy_max_amount_paise: int           # threshold of POL-AMT-001 (see 2.3 and 9.8)
    min_dscr: Decimal                      # threshold of POL-DSCR-001 (see 2.4)

@dataclass(frozen=True, slots=True)
class PlannedScenario:
    label: ScenarioLabel                   # "REQUESTED" | "RECOMMENDED" | "CONSERVATIVE"
    amount_paise: int
    tenure_months: int
    emi_paise: int
    rate_bps: int
    binding_constraint: BindingConstraint

@dataclass(frozen=True, slots=True)
class Plan:
    chosen: PlannedScenario | None         # the RECOMMENDED one; None = NONE_FEASIBLE
    scenarios: tuple[PlannedScenario, ...] # at most min(3, max_scenarios), see 9.9
    reason: str | None                     # set only when chosen is None, see 5 and 9.5

def plan(inputs: PlanInputs, formulas: FormulaPort) -> Plan: ...
```

Properties of the signature, each from the design:

- **Pure and deterministic.** It reads nothing from the store, the clock or `ctx`. Same inputs give the same `Plan` (design section 6: "same inputs give the same hash (idempotent re-run)"; section 7: "idempotent").
- **No money maths of its own.** Design section 2 header: "integer paise only; EMI and capacity maths only through `FormulaPort`". The planner may compare, take a minimum and round to the unit (those are not formula maths: see 4). Every EMI, capacity and principal comes from `formulas.calc`.
- **It builds no `LoanProposal`.** The agent does that with `contract_adapter.build_proposal` (handover section 1: "It does no arithmetic").
- **It never raises on a formula result.** A `FormulaResult` with `status="INCONCLUSIVE"` is data (see 9.6).

## 2. How each input is obtained (the agent's job)

| Input | Source | Design or handover line | Note |
|---|---|---|---|
| `requested_amount_paise`, `requested_tenure_months` | `ctx.case.loan_applications()` (`LoanApplication.requested_amount_paise`, `.tenure_months`) | Design 1: "Inputs: `LoanApplication` (requested amount, tenure)" | Which application when there are several: not stated (9.12). |
| `cfads_annual_paise`, `existing_debt_service_annual_paise` | `ctx.case.metrics()`: codes `CFADS_ANNUAL` and `DEBT_SERVICE_ANNUAL`, period kind **FY**, exactly one each | Design 1: "Cash-Flow metrics"; design 2 step 2: `DscrEmiCapacityReq(cfads_annual, existing_debt_service_annual, min_dscr)`. Names and period kind: `docs/architecture/finance/R-SK-02_metric_handover.md` section 1, which answers handover open question 4. | Select "by code and period kind, never by code alone" (same file). `DEBT_SERVICE_ANNUAL` 0 is a true value (no debt), not missing. Both INCONCLUSIVE (`NO_FINANCIALS`) when there are no financial statements: then the agent has no inputs to give the planner (9.7). |
| `grade` | `ctx.case.get_risk_assessment(case_id, run_no)` | Design 1: "risk grade (A to E) for the rate"; section 8: "Risk grade from Rishith's `RiskAssessment`" | `RiskGrade.INCONCLUSIVE` "is not a grade" (`contracts/risk.py`). |
| `pricing_bps` | `bundle.pricing` | Design 1: "policy bundle (`structuring` params, `pricing`, PROPOSAL-stage rules)" | Keys are exactly A, B, C, D, E (`kernel/policy/validate.py::_validate_pricing`). Values 1100, 1300, 1500, 1800, 2200 in the shipped file. |
| `min_ticket_paise`, `rounding_unit_paise`, `max_scenarios`, `tenure_options_months` | `bundle.structuring` | same line | Shipped: 10,000,000; 1,000,000; 3; [12, 24, 36, 48, 60]. |
| `min_dscr` | threshold of rule `POL-DSCR-001` in `bundle.rules` | Design 2 step 2: "`min_dscr` read from the policy rule threshold, never hard-coded". Handover 2: "Read `min_dscr` for the capacity formula from the `POL-DSCR-001` threshold, never hard-code it." | Shipped threshold `"1.25"`. The formula accepts `0 < min_dscr <= 10` (`registry.py::_emi_capacity`). |
| `policy_max_amount_paise` | threshold of rule `POL-AMT-001` | Design 2 step 4: "policy max amount". Handover 2: "`POL-AMT-001` amount at most 500,000,000 paise ... Do not copy the limits into Structuring". | The bundle has no `max_amount` field; the only place the number lives is that rule. How to read it is not stated (9.8). |

The formula requests the planner builds, from the contract (`contracts/formulas.py`) and the handover's instruction "use the contract names" (handover 3):

- `DscrEmiCapacityReq(cfads_annual_paise=..., existing_debt_service_annual_paise=..., min_dscr=...)`
- `MaxPrincipalReq(emi_capacity_paise=..., rate_bps=..., tenure_months=...)`
- `EmiAmortReq(principal_paise=..., rate_bps=..., tenure_months=...)`

Request validators that bite: `EmiAmortReq.principal_paise` and `MaxPrincipalReq.emi_capacity_paise` are `gt=0`, so an amount of 0 or a capacity of 0 cannot be sent; check before calling. The kernel also answers INCONCLUSIVE `OUT_OF_RANGE` for a rate above 6000 bps or a tenure above 360, and `OVERFLOW` above `MAX_PAISE` (`kernel/finance/amortisation.py`).

## 3. The algorithm, with the design text for each rule

Design section 2, steps 1 to 7, quoted. The planner implements exactly these. The sub-points marked (unclear) are collected in section 9.

| Step | Design text (quoted) | Planner does |
|---|---|---|
| 1 | "Rate: `rate_bps = pricing[grade]`. Grade missing gives NO_FEASIBLE_STRUCTURE (reason RISK_INCONCLUSIVE)." | `rate_bps = pricing_bps[grade.value]`; `grade` None gives `Plan(chosen=None, reason="RISK_INCONCLUSIVE")`. (INCONCLUSIVE grade as "missing": 9.10.) |
| 2 | "EMI capacity from `DscrEmiCapacityReq(cfads_annual, existing_debt_service_annual, min_dscr)` (min_dscr read from the policy rule threshold, never hard-coded). INCONCLUSIVE or capacity <= 0 gives NO_FEASIBLE_STRUCTURE." | One `calc(DscrEmiCapacityReq)`. INCONCLUSIVE or value `<= 0` gives `chosen=None`. |
| 3 | "For each allowed tenure (shortest first, only those <= requested tenure if the request is in the allowed set; else the nearest allowed tenure at or below it): principal capacity = `MaxPrincipalReq(emi_capacity, rate_bps, tenure)`." | One `calc(MaxPrincipalReq)` per tenure in the candidate set. (Candidate set: 9.1, 9.2.) |
| 4 | "Candidate = min(requested, policy max amount, capacity principal). Binding constraint = whichever term equals the minimum; **ties broken in this order: POLICY_CAP, DSCR_CAPACITY, REQUESTED_AMOUNT**." | Section 4.1 below. |
| 5 | "Round DOWN to `rounding_unit_paise`. Below `min_ticket_paise` after rounding: try the next longer tenure; if none works, NO_FEASIBLE_STRUCTURE (binding MIN_TICKET)." | Section 4.2 below. (9.3, 9.4.) |
| 6 | "EMI = `EmiAmortReq(amount, rate_bps, tenure)`. Check proposal against PROPOSAL-stage policy rules via `ctx.policy`." | The planner computes the EMI (`calc(EmiAmortReq)`). The `ctx.policy` check is the agent's (the planner has no `ctx`). (9.11.) |
| 7 | "Choose the shortest tenure that gives the largest feasible amount no worse than the requested one." | Selects RECOMMENDED. (9.2.) |

## 4. Binding constraint and rounding

### 4.1 Binding constraint and the tie order

Design step 4, quoted above. The three terms and the contract value each one maps to:

| Term (design) | `LoanProposal.binding_constraint` | Source of the name |
|---|---|---|
| policy max amount | `POLICY_CAP` | the design's own tie list |
| capacity principal | `DSCR_CAPACITY` | the design's own tie list |
| requested | `REQUESTED` | the design writes `REQUESTED_AMOUNT`; the handover section 3 settles it: "The design text says `REQUESTED_AMOUNT`; the contract name `REQUESTED` wins." |

Tie order, first wins: **`POLICY_CAP`, then `DSCR_CAPACITY`, then `REQUESTED`.** So when two or three terms are equal to the minimum, the first one in that list is the binding constraint. The test of equality is on exact integer paise before rounding (the design takes the minimum at step 4 and rounds at step 5).

The other contract values, `MIN_TICKET`, `TENURE_LIMIT` and `NONE_FEASIBLE`, are named by the design only in the following places: `MIN_TICKET` at step 5 and in the failure table ("requested below min ticket"); `TENURE_LIMIT` in the failure table ("tenure not in allowed set: use nearest allowed at or below; record TENURE_LIMIT if that binds"). The design gives them no place in the tie order and does not define when `TENURE_LIMIT` "binds" (9.4).

### 4.2 Rounding, step by step

| Step | Direction | Where it is stated |
|---|---|---|
| EMI capacity (`DscrEmiCapacityReq`) | **down** (floor of the monthly figure, floored at 0) | The kernel: `registry.py::_emi_capacity`, `finance_design.md` 2.5: "one rounding DOWN". |
| Principal capacity (`MaxPrincipalReq`) | **down** to the paise | `amortisation.py`: "Maximum principal rounds DOWN to the paise: the offered amount never exceeds capacity." |
| Candidate amount to the rounding unit | **down** to `rounding_unit_paise` | Design step 5: "Round DOWN to `rounding_unit_paise`"; handover 3: "Rounding goes DOWN to `rounding_unit_paise`". |
| EMI of the final amount (`EmiAmortReq`) | **up** to the paise | `amortisation.py`: "EMI rounds UP to the paise: the modelled payment is never understated." |
| The minimum, the tie test and the comparison with `min_ticket_paise` | none (exact integers) | Design step 4 and 5. |

The kernel guarantees you can use (`amortisation.py`, tested in `tests/finance`): G1, `emi_amort(max_principal_for_emi(E)) <= E`; G2, it wastes at most one paise of capacity; G4, `emi_amort(P) * n >= P`. G1 is why a loan at the floor of the capacity principal always has an EMI within capacity, and rounding the amount further down cannot raise the EMI.

The planner does not round any other value. Everything the design rounds is in the table.

### 4.3 Worked example check

The design's worked example (section 2) was recomputed Mon 14 Dec 2026 with exact `Fraction` maths, as the kernel does it: `MAX_PRINCIPAL_FOR_EMI(12,000,000; 1500 bps; 36)` gives **346,167,208** (design: "about 346,167,208", matches); rounded down to the unit, 346,000,000; `EMI_AMORT(346,000,000; 1500; 36)` gives **11,994,204** (design: "about 11,994,204", matches); `EMI_AMORT(400,000,000; 1500; 36)` gives **13,866,132** (design: "about 13,866,131", one paise higher, because the kernel rounds EMI up). Use the three exact figures as a golden test; the design itself says "Sathwik's formula owns the exact rounding".

## 5. What `NONE_FEASIBLE` carries, and who writes it

The contract (`contracts/proposal.py`) fixes the shape. A proposal with `binding_constraint == "NONE_FEASIBLE"` must have `amount_paise == 0`, `emi_paise == 0` and `sanctionable == False`; and `sanctionable == True` requires `binding_constraint != "NONE_FEASIBLE"` and `amount_paise > 0`. The handover adds (section 3): "`NONE_FEASIBLE` requires amount 0, EMI 0, `sanctionable=False` (contract validator)." and, in open question 3, that Structuring still emits `tenure_months` of the requested tenure because the contract needs `tenure_months >= 1` ("I assumed yes", not confirmed).

What the planner returns: `Plan(chosen=None, scenarios=..., reason=<code>)`. `reason` is one of the design's own words: `RISK_INCONCLUSIVE` (step 1), or a short code for each failure-table row (design section 3: "DSCR/capacity INCONCLUSIVE", "capacity zero or negative", "requested below min ticket", "EMI overflow/formula port INCONCLUSIVE", "rounding down to zero"). The design lists the rows but names only `RISK_INCONCLUSIVE` as a code (9.5).

What the **agent** does with it (the planner writes none of this):

- Builds the `LoanProposal` with `amount_paise=0`, `emi_paise=0`, `sanctionable=False`, `binding_constraint="NONE_FEASIBLE"`, `tenure_months` = the requested tenure, `rate_bps` = the rate if there was one, `risk_grade`, `rounding_unit_paise`.
- Writes the proposal through `ctx.out.write_proposal` (design section 6 for the hash; the handover section 4: one proposal per `(case_id, run_no)`).
- The finding `NO_FEASIBLE_STRUCTURE`: design section 3 says "no structure; finding NO_FEASIBLE_STRUCTURE with reason; Challenger objection", without naming the writer. **The code on d4c09ef already writes it from the Policy agent**: `agents/policy/agent.py::_write_findings`, when the run has exactly one proposal and it is `NONE_FEASIBLE` (severity HIGH, basis MISSING, params `no_txn_reason`), and the handover open question 3 says the same ("Policy pass 2 will write the finding `NO_FEASIBLE_STRUCTURE`"). So the instruction in this task, that the Structuring agent writes it, differs from the code. This is a decision for me, not for the planner, and it does not change the planner (9.5). Until I decide, the planner returns the `reason` and nothing else.

## 6. Scenarios

Design section 4, quoted: "REQUESTED (as asked, shown even if infeasible, flagged), RECOMMENDED (the algorithm's result), CONSERVATIVE (next longer tenure or one rounding step lower amount for extra DSCR margin). Three give the officer a clear range without choice overload; also the contract caps at 3." And design section 1: "up to 3 scenarios (REQUESTED, RECOMMENDED, CONSERVATIVE)".

- RECOMMENDED is `Plan.chosen`.
- The contract type per scenario is `ProposalScenario(label, amount_paise, tenure_months, emi_paise, rate_bps, binding_constraint)` and `LoanProposal.scenarios` has `max_length=3`.
- The handover calls the CONSERVATIVE rule "mine and has no test yet" (open question 6). I give no further rule for it, for REQUESTED's "flagged", or for what the REQUESTED scenario's EMI and binding constraint are when the request is infeasible (9.9).

## 7. Property tests the planner must pass

Design section 7, quoted: "Amount never exceeds requested, policy cap, or capacity principal; EMI <= capacity; monotonic: more DSCR capacity never lowers the amount; amount is a multiple of the rounding unit; idempotent; NO_FEASIBLE has no amount."

| # | Design property | As a test of `plan` | Needs from me |
|---|---|---|---|
| P1 | "Amount never exceeds requested" | `chosen.amount_paise <= requested_amount_paise` | none |
| P2 | "... policy cap" | `chosen.amount_paise <= policy_max_amount_paise` | none |
| P3 | "... capacity principal" | `chosen.amount_paise <= calc(MaxPrincipalReq(capacity, rate, chosen.tenure)).value` | none |
| P4 | "EMI <= capacity" | `chosen.emi_paise <= emi_capacity` for RECOMMENDED | The design does not say whether this also holds for the REQUESTED scenario, which is "shown even if infeasible"; test it for `chosen` only (9.9). |
| P5 | "monotonic: more DSCR capacity never lowers the amount" | for `cfads_a <= cfads_b`, all else equal: `amount(plan_a) <= amount(plan_b)` (a NONE_FEASIBLE plan counts as amount 0) | Vary `cfads_annual_paise`; capacity is monotone in it (`registry.py`). |
| P6 | "amount is a multiple of the rounding unit" | `chosen.amount_paise % rounding_unit_paise == 0` | none |
| P7 | "idempotent" | `plan(x, f) == plan(x, f)` and, through `build_proposal`, the same `proposal_hash` | none |
| P8 | "NO_FEASIBLE has no amount" | `chosen is None` implies no scenario has a feasible `RECOMMENDED`; the agent-level test is: amount 0, EMI 0, `sanctionable False`, and `LoanProposal` validates | none |

Tests the design does not list but that follow from its own rules, so I am asking for them only as direct translations (no new rule):

- **Tie order.** Inputs where policy cap, capacity principal and requested are equal: binding is `POLICY_CAP`; where only the last two are equal: `DSCR_CAPACITY`. (Design step 4.)
- **Rounding direction.** The three golden figures of 4.3.
- **Pricing.** Each grade A to E maps to its `pricing` value; a missing grade gives `RISK_INCONCLUSIVE`.
- **Failure-table rows.** One test per row of design section 3 for the rows the planner can see (capacity INCONCLUSIVE, capacity 0 or negative, requested below min ticket, rounding down to zero, formula INCONCLUSIVE). A formula-port stub that returns INCONCLUSIVE is the way to test the last.
- **Planner purity.** No access to the store: the test builds `PlanInputs` by hand.

Use `KernelFormulaPort` (`kernel/finance/registry.py`) as the real port in the property tests; it is the same object the graph now puts in `ctx.formulas` (PR #185).

## 8. What is out of the planner (agent side, for later)

For completeness, so nothing is assumed to be in the planner: reading the case; building the `PolicyBundle` inputs; calling `ctx.policy` (step 6); writing the proposal, the `DSCR_PROFORMA` metric (handover open question 1: where it lives is not settled), the finding and any claim ids; and the status and `missing` list. `DSCR_PROFORMA` needs `proforma_dscr_request` or `dscr_proforma` from the kernel (`registry.py`), which are formulas, not planner logic.

## 9. What is unclear in the design

Listed, not decided. Where a plain reading exists I give it, marked as a reading. Each point should be answered by me (or Saket, who wrote the design, W3-SK-03) before the planner code depends on it.

1. **Candidate tenures, step 3.** "only those <= requested tenure if the request is in the allowed set; else the nearest allowed tenure at or below it". It does not say what happens when the requested tenure is below the smallest allowed one (for example 6 months with options starting at 12), nor above the largest (the failure table gives "nearest allowed at or below", which would be 60).
2. **Step 3 against step 5 and step 7.** Step 3 limits the tenures to those at or below the requested one. Step 5 then says "try the next longer tenure", which can exceed the requested tenure. Step 7 says "Choose the shortest tenure that gives the largest feasible amount no worse than the requested one". It is not clear whether a tenure longer than requested is allowed, or whether "no worse than the requested one" means amount (at most the requested?), tenure or EMI. Also unclear is how steps 5 and 7 combine: step 5 stops at the first tenure that clears the min ticket, step 7 looks across tenures for the largest amount.
3. **Rounding and the binding constraint.** The minimum (step 4) is taken before the round-down (step 5). A requested amount that is not a multiple of the unit becomes smaller after rounding while the binding constraint stays `REQUESTED`. The design does not say whether that is intended, or whether a rounded-down amount should be reported as `REQUESTED`.
4. **`MIN_TICKET` and `TENURE_LIMIT` as binding values.** Step 5 says "NO_FEASIBLE_STRUCTURE (binding MIN_TICKET)" and the failure table says the same for "requested below min ticket". The contract allows `MIN_TICKET` as a value, but the contract validator and `Policy`'s `_write_findings` treat only `NONE_FEASIBLE` as "no structure" (amount 0, EMI 0, `sanctionable=False`). A proposal with amount 0 and binding `MIN_TICKET` is not checked by that contract validator, and Policy would not write the finding for it. (Since #186 the decision gate still refuses APPROVE on it, because the gate tests `sanctionable` and the amount, not the binding constraint.) This note uses `NONE_FEASIBLE` for every no-structure result and keeps the cause in `reason`. The design needs to say that. `TENURE_LIMIT`: "record TENURE_LIMIT if that binds" has no definition of "binds", and no place in the tie order.
5. **Codes for the failure rows.** The design names `RISK_INCONCLUSIVE` as a reason and the failure table says "with reason" without listing the other codes. Where the reason travels is not stated: `FindingCodeMeta` for `NO_FEASIBLE_STRUCTURE` has no fields (`contracts/findings.py`), and the Policy agent passes `params={"no_txn_reason": "NO_FEASIBLE_STRUCTURE"}`, which does not carry the cause. Who writes the finding is covered in section 5 (design silent, handover and code say Policy, this task says the agent).
6. **Formula INCONCLUSIVE after step 2.** The failure table says "EMI overflow/formula port INCONCLUSIVE: no structure; error, never a guess". "No structure" and "error" are two different outcomes (NONE_FEASIBLE with a reason, or a failed agent status). The row "formula port raises: agent status failed" is separate. The planner here returns `chosen=None` with a reason for INCONCLUSIVE and lets exceptions escape. That is a reading.
7. **No financial statements.** `CFADS_ANNUAL` and `DEBT_SERVICE_ANNUAL` are INCONCLUSIVE (`NO_FINANCIALS`) on scenario B, and other cases may lack them. The design says "DSCR/capacity INCONCLUSIVE: no structure", but the planner needs numbers to run `DscrEmiCapacityReq`. Whether the agent calls the planner at all, or builds the NONE_FEASIBLE result itself, is not said.
8. **Policy max amount and max tenure.** The design says "policy max amount" and "PROPOSAL-stage rules" but the bundle has no such field; the number is the threshold of `POL-AMT-001`. How to find it (by rule id, by `fact_code == "PROPOSED_AMOUNT"` with operator `LTE`) and what to do if a bundle has none of it, is not stated. `POL-TEN-001` (max tenure 60) is also not in the algorithm: the design does not say whether the tenure candidate set must be capped by it as well as by `tenure_options_months`.
9. **Scenarios.** "REQUESTED (as asked, shown even if infeasible, flagged)": no field in `ProposalScenario` carries a flag; its EMI and binding constraint when infeasible are not defined (the request may break the policy cap, or the EMI may exceed capacity). CONSERVATIVE: "next longer tenure or one rounding step lower amount" does not say which of the two, or in what order, or what happens when neither gives a feasible amount. Counts: the design says "up to 3 scenarios" and the `LoanProposal` docstring says "plus up to 2 alternative scenarios", while the field has `max_length=3`; whether RECOMMENDED is itself one of the three is unclear. `max_scenarios` (3 in the bundle) is not mentioned in the algorithm.
10. **Grade `INCONCLUSIVE`.** Step 1 says "Grade missing". The contract has a grade value `INCONCLUSIVE` ("not a grade") and the scorecard writes it when too much weight is missing. This note treats both as missing and uses `RISK_INCONCLUSIVE`, which is a reading.
11. **Step 6.** "Check proposal against PROPOSAL-stage policy rules via `ctx.policy`" gives no action for a failure beyond the failure-table row "HARD policy fail upstream: proposal still produced for the officer, `sanctionable=False`" (which says "upstream"). Whether a failed check at step 6 changes the chosen scenario, or only `sanctionable`, is not stated.
12. **Which application and which FY.** More than one `LoanApplication` in a case, or more than one FY of financial statements, is not addressed. The Cash-Flow handover says there is exactly one FY metric per run.
13. **Overflow, rate and tenure limits.** The kernel answers `OUT_OF_RANGE` above 6000 bps or 360 months and `OVERFLOW` above `MAX_PAISE`. The shipped values are far inside these, so only the failure-table row covers it.

Questions 1, 2, 4 and 9 change the shape of the result, so they should be answered before code starts; 3, 5 to 8 and 10 to 13 can be settled while the planner is written, as long as the answer is recorded here.
