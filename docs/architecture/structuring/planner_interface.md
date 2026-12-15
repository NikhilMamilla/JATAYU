# Structuring planner: interface note for Sathwik

Owner: Nikhil. Reader: the author of `agents/structuring/planner.py`. Status: decisions D-ST-1 to D-ST-7 are final (Tue 15 Dec 2026). The code facts in sections 2 and 11 were read on `integration` d4c09ef on Mon 14 Dec 2026 and not re-read since. Points still open are marked [Open] in section 9; section 12 has none.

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
    policy_max_amount_paise: int  # threshold of POL-AMT-001 (see 2.3 and 9.8)
    min_dscr: Decimal  # threshold of POL-DSCR-001 (see 2.4)


@dataclass(frozen=True, slots=True)
class PlannedScenario:
    label: ScenarioLabel  # "REQUESTED" | "RECOMMENDED" | "CONSERVATIVE"
    amount_paise: int
    tenure_months: int
    emi_paise: int
    rate_bps: int
    binding_constraint: BindingConstraint  # D-ST-4 and D-ST-5 say which value, per label


@dataclass(frozen=True, slots=True)
class Plan:
    chosen: PlannedScenario | None  # the RECOMMENDED one; None = no structure
    scenarios: tuple[
        PlannedScenario, ...
    ]  # D-ST-5: REQUESTED, RECOMMENDED, CONSERVATIVE, in that order
    reasons: tuple[str, ...]  # reason codes (section 5); empty if chosen is set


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
| 1 | "Rate: `rate_bps = pricing[grade]`. Grade missing gives NO_FEASIBLE_STRUCTURE (reason RISK_INCONCLUSIVE)." | `rate_bps = pricing_bps[grade.value]`; `grade` None gives `Plan(chosen=None, reasons=("RISK_INCONCLUSIVE",), ...)`. (INCONCLUSIVE grade as "missing": 9.10.) |
| 2 | "EMI capacity from `DscrEmiCapacityReq(cfads_annual, existing_debt_service_annual, min_dscr)` (min_dscr read from the policy rule threshold, never hard-coded). INCONCLUSIVE or capacity <= 0 gives NO_FEASIBLE_STRUCTURE." | One `calc(DscrEmiCapacityReq)`. INCONCLUSIVE gives `chosen=None` with reason `CAPACITY_INCONCLUSIVE`; a value `<= 0` gives `chosen=None` with reason `CAPACITY_NOT_POSITIVE`. |
| 3 | "For each allowed tenure (shortest first, only those <= requested tenure if the request is in the allowed set; else the nearest allowed tenure at or below it): principal capacity = `MaxPrincipalReq(emi_capacity, rate_bps, tenure)`." | One `calc(MaxPrincipalReq)` per tenure in the candidate set. Candidate set: D-ST-1 (section 10). |
| 4 | "Candidate = min(requested, policy max amount, capacity principal). Binding constraint = whichever term equals the minimum; **ties broken in this order: POLICY_CAP, DSCR_CAPACITY, REQUESTED**" [the design's longer spelling of the last term is replaced here by the contract name].  | Section 4.1 below. |
| 5 | "Round DOWN to `rounding_unit_paise`. Below `min_ticket_paise` after rounding: try the next longer tenure; if none works, NO_FEASIBLE_STRUCTURE (binding MIN_TICKET)." | Section 4.2 below. The extension upward: D-ST-1 (an extended tenure offers only the effective minimum amount, D-ST-1). When no tenure reaches the minimum ticket the result is no structure with reason `MIN_TICKET`, and the proposal's binding is `NONE_FEASIBLE` (D-ST-3 replaces the design's "binding MIN_TICKET"). A candidate whose rounded amount is below the effective minimum amount (4.2) is handled as below the minimum ticket. Rounding and the binding constraint: 9.3 (open). |
| 6 | "EMI = `EmiAmortReq(amount, rate_bps, tenure)`. Check proposal against PROPOSAL-stage policy rules via `ctx.policy`." | The planner computes the EMI (`calc(EmiAmortReq)`). The `ctx.policy` check is the agent's (the planner has no `ctx` and does not read `ctx.policy`); the agent sets `sanctionable` after that check (section 10). |
| 7 | "Choose the shortest tenure that gives the largest feasible amount no worse than the requested one." | Selects RECOMMENDED: the largest feasible amount among the candidates, ties to the shortest tenure (D-ST-2). |

## 4. Binding constraint and rounding

### 4.1 Binding constraint and the tie order

Design step 4, quoted above. The three terms and the contract value each one maps to:

| Term (design) | `LoanProposal.binding_constraint` | Source of the name |
|---|---|---|
| policy max amount | `POLICY_CAP` | the design's own tie list |
| capacity principal | `DSCR_CAPACITY` | the design's own tie list |
| requested | `REQUESTED` | the design's tie list uses a longer spelling; the handover section 3 settles it: the contract name `REQUESTED` wins. |

Tie order, first wins: **`POLICY_CAP`, then `DSCR_CAPACITY`, then `REQUESTED`.** So when two or three terms are equal to the minimum, the first one in that list is the binding constraint. The test of equality is on exact integer paise before rounding (the design takes the minimum at step 4 and rounds at step 5).

The other contract values, `MIN_TICKET`, `TENURE_LIMIT` and `NONE_FEASIBLE`, are named by the design only in the following places: `MIN_TICKET` at step 5 and in the failure table ("requested below min ticket"); `TENURE_LIMIT` in the failure table ("tenure not in allowed set: use nearest allowed at or below; record TENURE_LIMIT if that binds"). The design gives them no place in the tie order. The decisions place them (9.4):

- `NONE_FEASIBLE` is the proposal's binding when there is no structure (D-ST-3).
- `MIN_TICKET` is a reason code and, in the REQUESTED scenario, the binding when the request fails the minimum ticket (D-ST-3).
- `TENURE_LIMIT` is a scenario's binding only when the requested tenure was above the longest allowed one and `DSCR_CAPACITY` would otherwise bind. Otherwise the tie-order value stays (D-ST-4).

### 4.2 Rounding, step by step

| Step | Direction | Where it is stated |
|---|---|---|
| EMI capacity (`DscrEmiCapacityReq`) | **down** (floor of the monthly figure, floored at 0) | The kernel: `registry.py::_emi_capacity`, `finance_design.md` 2.5: "one rounding DOWN". |
| Principal capacity (`MaxPrincipalReq`) | **down** to the paise | `amortisation.py`: "Maximum principal rounds DOWN to the paise: the offered amount never exceeds capacity." |
| Candidate amount to the rounding unit | **down** to `rounding_unit_paise` | Design step 5: "Round DOWN to `rounding_unit_paise`"; handover 3: "Rounding goes DOWN to `rounding_unit_paise`". |
| EMI of the final amount (`EmiAmortReq`) | **up** to the paise | `amortisation.py`: "EMI rounds UP to the paise: the modelled payment is never understated." |
| The minimum, the tie test and the comparison with the effective minimum amount | none (exact integers) | Design step 4 and 5; the effective minimum amount is below. |

The kernel guarantees you can use (`amortisation.py`, tested in `tests/finance`): G1, `emi_amort(max_principal_for_emi(E)) <= E`; G2, it wastes at most one paise of capacity; G4, `emi_amort(P) * n >= P`. G1 is why a loan at the floor of the capacity principal always has an EMI within capacity, and rounding the amount further down cannot raise the EMI.

The planner does not round any other value. Everything the design rounds is in the table.

**Effective minimum amount.** It is `max(min_ticket_paise, rounding_unit_paise)`. A candidate whose rounded amount is below it is handled as below the minimum ticket: try the next longer allowed tenure (an extended tenure offers only the effective minimum amount, D-ST-1), else no structure (`NONE_FEASIBLE`, reason `MIN_TICKET`). This covers a candidate that rounds down to zero. Property test P13 (section 7) states it.

### 4.3 Worked example check

The design's worked example (section 2) was recomputed Mon 14 Dec 2026 with exact `Fraction` maths, as the kernel does it: `MAX_PRINCIPAL_FOR_EMI(12,000,000; 1500 bps; 36)` gives **346,167,208** (design: "about 346,167,208", matches); rounded down to the unit, 346,000,000; `EMI_AMORT(346,000,000; 1500; 36)` gives **11,994,204** (design: "about 11,994,204", matches); `EMI_AMORT(400,000,000; 1500; 36)` gives **13,866,132** (design: "about 13,866,131"; the exact figure is 13,866,132 because the kernel rounds EMI up, as decided in section 10). Use the three exact figures as a golden test; the design itself says "Sathwik's formula owns the exact rounding".

## 5. What `NONE_FEASIBLE` carries, and who writes it

The contract (`contracts/proposal.py`) fixes the shape. A proposal with `binding_constraint == "NONE_FEASIBLE"` must have `amount_paise == 0`, `emi_paise == 0` and `sanctionable == False`; and `sanctionable == True` requires `binding_constraint != "NONE_FEASIBLE"` and `amount_paise > 0`. The handover adds (section 3): "`NONE_FEASIBLE` requires amount 0, EMI 0, `sanctionable=False` (contract validator)." and, in open question 3, that Structuring still emits `tenure_months` of the requested tenure because the contract needs `tenure_months >= 1` ("I assumed yes", not confirmed).

What the planner returns: `Plan(chosen=None, scenarios=(REQUESTED only), reasons=(<code>, ...))`. Per D-ST-3 the reason codes ride in `AgentOutput.missing` as information only: nothing reads them and the store keeps none (known limit; see 11.2 and section 12). The reason set is closed:

| Reason code | When |
|---|---|
| `RISK_INCONCLUSIVE` | the grade is missing (design step 1) |
| `CAPACITY_INCONCLUSIVE` | the EMI capacity formula is INCONCLUSIVE (design section 3: "DSCR/capacity INCONCLUSIVE") |
| `CAPACITY_NOT_POSITIVE` | the EMI capacity is zero or negative (design section 3: "capacity zero or negative") |
| `MIN_TICKET` | no tenure gives a rounded amount at or above the effective minimum amount (4.2; design step 5; design section 3: "requested below min ticket", "rounding down to zero") |
| `FORMULA_INCONCLUSIVE` | a formula returns INCONCLUSIVE (design section 3: "EMI overflow/formula port INCONCLUSIVE"); never a guess |

Exception (section 12): when the grade or the capacity is inconclusive and no other failure reason applies, the REQUESTED scenario's binding is `NONE_FEASIBLE`, not `MIN_TICKET`, `DSCR_CAPACITY` or `POLICY_CAP`. Amount and tenure are the requested ones. When only the capacity is inconclusive it carries the grade's rate and `EMI_AMORT` of the requested amount and tenure (0 if that formula is INCONCLUSIVE); when the grade is missing, rate 0 and EMI 0.

The REQUESTED scenario's `binding_constraint` shows why the request failed: `MIN_TICKET`, `DSCR_CAPACITY` or `POLICY_CAP`.

What the **agent** does with it (the planner writes none of this):

- Builds the `LoanProposal` with `amount_paise=0`, `emi_paise=0`, `sanctionable=False`, `binding_constraint="NONE_FEASIBLE"` (D-ST-3), `tenure_months` = the requested tenure, `rate_bps` = the rate if there was one, `risk_grade`, `rounding_unit_paise`, and `scenarios` holding only REQUESTED (D-ST-5).
- Returns an `AgentOutput` with status INCONCLUSIVE and the planner's reason codes in `missing` (D-ST-3; information only, nothing reads them).
- Writes the proposal through `ctx.out.write_proposal` (design section 6 for the hash; the handover section 4: one proposal per `(case_id, run_no)`).
- The finding `NO_FEASIBLE_STRUCTURE`: design section 3 says "no structure; finding NO_FEASIBLE_STRUCTURE with reason; Challenger objection", without naming the writer. **The code on d4c09ef already writes it from the Policy agent**: `agents/policy/agent.py::_write_findings`, when the run has exactly one proposal and it is `NONE_FEASIBLE` (severity HIGH, basis MISSING, params `no_txn_reason`), and the handover open question 3 says the same ("Policy pass 2 will write the finding `NO_FEASIBLE_STRUCTURE`"). **Decided (section 10):** Policy writes the finding; the planner returns the reason code and nothing else, and the Structuring agent does not write the finding.

## 6. Scenarios

Design section 4, quoted: "REQUESTED (as asked, shown even if infeasible, flagged), RECOMMENDED (the algorithm's result), CONSERVATIVE (next longer tenure or one rounding step lower amount for extra DSCR margin). Three give the officer a clear range without choice overload; also the contract caps at 3." And design section 1: "up to 3 scenarios (REQUESTED, RECOMMENDED, CONSERVATIVE)".

- RECOMMENDED is `Plan.chosen`.
- The contract type per scenario is `ProposalScenario(label, amount_paise, tenure_months, emi_paise, rate_bps, binding_constraint)` and `LoanProposal.scenarios` has `max_length=3`.
- The handover calls the CONSERVATIVE rule "mine and has no test yet" (open question 6). D-ST-4 and D-ST-5 (section 10) fix the three scenarios, their order, their binding values and the no-structure case: the list is REQUESTED, RECOMMENDED, CONSERVATIVE in that order, never more than 3. CONSERVATIVE is the same amount at the next longer allowed tenure, else one rounding unit lower at the same tenure, else omitted. A candidate whose amount would be below the effective minimum amount is omitted. With no structure the list holds only REQUESTED. There is no flag field: a difference shows in the scenario's tenure and label.

## 7. Property tests the planner must pass

Design section 7, quoted: "Amount never exceeds requested, policy cap, or capacity principal; EMI <= capacity; monotonic: more DSCR capacity never lowers the amount; amount is a multiple of the rounding unit; idempotent; NO_FEASIBLE has no amount."

| # | Design property | As a test of `plan` | Needs from me |
|---|---|---|---|
| P1 | "Amount never exceeds requested" | `chosen.amount_paise <= requested_amount_paise` | none |
| P2 | "... policy cap" | `chosen.amount_paise <= policy_max_amount_paise` | none |
| P3 | "... capacity principal" | `chosen.amount_paise <= calc(MaxPrincipalReq(capacity, rate, chosen.tenure)).value` | none |
| P4 | "EMI <= capacity" | `chosen.emi_paise <= emi_capacity` for RECOMMENDED | The design does not say whether this also holds for the REQUESTED scenario, which is "shown even if infeasible"; test it for `chosen` only (D-ST-4 shows REQUESTED even when infeasible). |
| P5 | "monotonic: more DSCR capacity never lowers the amount" | for `cfads_a <= cfads_b`, all else equal: `amount(plan_a) <= amount(plan_b)` (a NONE_FEASIBLE plan counts as amount 0) | Vary `cfads_annual_paise`; capacity is monotone in it (`registry.py`). |
| P6 | "amount is a multiple of the rounding unit" | `chosen.amount_paise % rounding_unit_paise == 0` | none |
| P7 | "idempotent" | `plan(x, f) == plan(x, f)` and, through `build_proposal`, the same `proposal_hash` | none |
| P8 | "NO_FEASIBLE has no amount" | `chosen is None` implies no scenario has a feasible `RECOMMENDED`; the agent-level test is: amount 0, EMI 0, `sanctionable False`, and `LoanProposal` validates | none |
| P9 | added by D-ST-4 | when a CONSERVATIVE scenario exists, `conservative.emi_paise <= chosen.emi_paise` | none |
| P10 | added by D-ST-3 and D-ST-5 | `chosen is None` implies the built proposal has `amount_paise == 0`, `emi_paise == 0`, `sanctionable False`, `binding_constraint == "NONE_FEASIBLE"`, and `scenarios` holds only the REQUESTED scenario | none |
| P11 | added by D-ST-5 | the labels of `scenarios` follow the order REQUESTED, RECOMMENDED, CONSERVATIVE with no label repeated; REQUESTED is always present and first; RECOMMENDED is present if and only if `chosen is not None`; CONSERVATIVE is present only when RECOMMENDED is | none |
| P12 | added by D-ST-4 and D-ST-5 | a feasible REQUESTED scenario has binding `REQUESTED`; an infeasible one has `MIN_TICKET`, `DSCR_CAPACITY` or `POLICY_CAP` according to the reason the request failed; `TENURE_LIMIT` appears as a scenario's binding value only when the requested tenure is above the longest allowed tenure and `DSCR_CAPACITY` would otherwise bind | Use the contract spelling `REQUESTED` (D-ST-4). |
| P13 | added by the effective minimum amount (4.2) | every amount the planner reports as feasible (`chosen` and each feasible scenario) is at least `max(min_ticket_paise, rounding_unit_paise)` | none |
| P14 | added by D-ST-1 (extension) | when RECOMMENDED uses a tenure above the requested one, its amount equals the effective minimum amount `max(min_ticket_paise, rounding_unit_paise)` | none |

Example for P5 together with P14: CFADS 13,400,000 gives 10,000,000 at 24 months; CFADS 13,600,000 gives 10,000,000 at 12 months (rate 1500 bp, tenures 12 to 60, requested 12 months, minimum 10,000,000, measured by Sathwik on 15 Dec).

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

1. **[Answered: D-ST-1]** **Candidate tenures, step 3.** "only those <= requested tenure if the request is in the allowed set; else the nearest allowed tenure at or below it". It does not say what happens when the requested tenure is below the smallest allowed one (for example 6 months with options starting at 12), nor above the largest (the failure table gives "nearest allowed at or below", which would be 60).
2. **[Answered: D-ST-1 and D-ST-2]** **Step 3 against step 5 and step 7.** Step 3 limits the tenures to those at or below the requested one. Step 5 then says "try the next longer tenure", which can exceed the requested tenure. Step 7 says "Choose the shortest tenure that gives the largest feasible amount no worse than the requested one". It is not clear whether a tenure longer than requested is allowed, or whether "no worse than the requested one" means amount (at most the requested?), tenure or EMI. Also unclear is how steps 5 and 7 combine: step 5 stops at the first tenure that clears the min ticket, step 7 looks across tenures for the largest amount.
3. **[Open]** **Rounding and the binding constraint.** The minimum (step 4) is taken before the round-down (step 5). A requested amount that is not a multiple of the unit becomes smaller after rounding while the binding constraint stays `REQUESTED`. The design does not say whether that is intended, or whether a rounded-down amount should be reported as `REQUESTED`.
4. **[Answered: D-ST-3 (binding is `NONE_FEASIBLE`) and D-ST-4 (`TENURE_LIMIT`)]** **`MIN_TICKET` and `TENURE_LIMIT` as binding values.** Step 5 says "NO_FEASIBLE_STRUCTURE (binding MIN_TICKET)" and the failure table says the same for "requested below min ticket". The contract allows `MIN_TICKET` as a value, but the contract validator and `Policy`'s `_write_findings` treat only `NONE_FEASIBLE` as "no structure" (amount 0, EMI 0, `sanctionable=False`). A proposal with amount 0 and binding `MIN_TICKET` is not checked by that contract validator, and Policy would not write the finding for it. (Since #186 the decision gate still refuses APPROVE on it, because the gate tests `sanctionable` and the amount, not the binding constraint.) `TENURE_LIMIT`: "record TENURE_LIMIT if that binds" has no definition of "binds", and no place in the tie order. **Decided (D-ST-3 and D-ST-4, section 10):** with no structure the proposal's binding is `NONE_FEASIBLE` (amount 0, EMI 0, `sanctionable` False), and `MIN_TICKET` is a reason code and the REQUESTED scenario's binding when the request fails the minimum ticket. `TENURE_LIMIT` is a scenario's binding only when the requested tenure was above the longest allowed one and `DSCR_CAPACITY` would otherwise bind; otherwise the tie-order value stays. Section 11 checks this against the contract. A requested tenure below the smallest allowed one uses the smallest allowed tenure, visible in the scenario's tenure field (D-ST-1).
5. **[Answered: D-ST-3]** **Codes for the failure rows.** The design names `RISK_INCONCLUSIVE` as a reason and the failure table says "with reason" without listing the other codes. Where the reason travels is not stated: `FindingCodeMeta` for `NO_FEASIBLE_STRUCTURE` has no fields (`contracts/findings.py`), and the Policy agent passes `params={"no_txn_reason": "NO_FEASIBLE_STRUCTURE"}`, which does not carry the cause. **Decided:** Policy writes the `NO_FEASIBLE_STRUCTURE` finding (the design is silent, the handover and the code say Policy); the planner returns the reason codes, a closed set of five (section 5), and the agent carries them in `AgentOutput.missing` as information only. No contract field carries them (11.1 a), nothing reads them and the store keeps none: a known limit, accepted in D-ST-3.
6. **[Answered: out-of-range or INCONCLUSIVE inputs give no structure with a reason, never a guess]** **Formula INCONCLUSIVE after step 2.** The failure table says "EMI overflow/formula port INCONCLUSIVE: no structure; error, never a guess". "No structure" and "error" are two different outcomes (NONE_FEASIBLE with a reason, or a failed agent status). The row "formula port raises: agent status failed" is separate. The planner here returns `chosen=None` with reason `FORMULA_INCONCLUSIVE` (D-ST-3) for INCONCLUSIVE and lets exceptions escape. That is a reading.
7. **[Part answered: INCONCLUSIVE inputs give no structure with a reason; the planner takes the two cash-flow inputs as optional]** **No financial statements.** `CFADS_ANNUAL` and `DEBT_SERVICE_ANNUAL` are INCONCLUSIVE (`NO_FINANCIALS`) on scenario B, and other cases may lack them. The design says "DSCR/capacity INCONCLUSIVE: no structure", but the planner needs numbers to run `DscrEmiCapacityReq`. Whether the agent calls the planner at all, or builds the NONE_FEASIBLE result itself, is not said.
8. **[Open]** **Policy max amount and max tenure.** The design says "policy max amount" and "PROPOSAL-stage rules" but the bundle has no such field; the number is the threshold of `POL-AMT-001`. How to find it (by rule id, by `fact_code == "PROPOSED_AMOUNT"` with operator `LTE`) and what to do if a bundle has none of it, is not stated. `POL-TEN-001` (max tenure 60) is also not in the algorithm: the design does not say whether the tenure candidate set must be capped by it as well as by `tenure_options_months`.
9. **[Answered: D-ST-4 and D-ST-5]** **Scenarios.** "REQUESTED (as asked, shown even if infeasible, flagged)": no field in `ProposalScenario` carries a flag; its EMI and binding constraint when infeasible are not defined (the request may break the policy cap, or the EMI may exceed capacity). CONSERVATIVE: "next longer tenure or one rounding step lower amount" does not say which of the two, or in what order, or what happens when neither gives a feasible amount. Counts: the design says "up to 3 scenarios" and the `LoanProposal` docstring says "plus up to 2 alternative scenarios", while the field has `max_length=3`; whether RECOMMENDED is itself one of the three is unclear. `max_scenarios` (3 in the bundle) is not mentioned in the algorithm.
10. **[Open; the reading stands until answered]** **Grade `INCONCLUSIVE`.** Step 1 says "Grade missing". The contract has a grade value `INCONCLUSIVE` ("not a grade") and the scorecard writes it when too much weight is missing. The planner here treats both as missing and uses `RISK_INCONCLUSIVE`, which is a reading.
11. **[Answered: the planner does not read `ctx.policy`; the agent sets `sanctionable` after the PROPOSAL-stage policy check]** **Step 6.** "Check proposal against PROPOSAL-stage policy rules via `ctx.policy`" gives no action for a failure beyond the failure-table row "HARD policy fail upstream: proposal still produced for the officer, `sanctionable=False`" (which says "upstream"). Whether a failed check at step 6 changes the chosen scenario, or only `sanctionable`, is not stated.
12. **[Open]** **Which application and which FY.** More than one `LoanApplication` in a case, or more than one FY of financial statements, is not addressed. The Cash-Flow handover says there is exactly one FY metric per run.
13. **[Answered: out-of-range inputs give no structure with a reason]** **Overflow, rate and tenure limits.** The kernel answers `OUT_OF_RANGE` above 6000 bps or 360 months and `OVERFLOW` above `MAX_PAISE`. The shipped values are far inside these, so only the failure-table row covers it.

Questions 1, 2, 4, 5 and 9 changed the shape of the result; they are answered by section 10. Open: 3, 8, 10 and 12, and the open part of 7. Section 12 lists the one further point the checks of section 11 left open. The open points can be settled while the planner is written, as long as the answer is recorded here.

## 10. Decisions (Nikhil, Mon 14 Dec 2026)

- **D-ST-1 Tenures.** Candidates are the allowed tenures in ascending order, at or below the requested tenure. If the requested tenure is below the smallest allowed one, use the smallest allowed tenure; this shows in the scenario's tenure field, not as a binding. If none of those tenures reaches the effective minimum amount `max(min_ticket_paise, rounding_unit_paise)`, extend upward one allowed tenure at a time, up to the longest allowed one. An extended tenure (above the requested one) offers only the effective minimum amount. The extension stops at the first allowed tenure above the requested one where that amount is feasible: the DSCR capacity and the policy cap allow at least that amount, and the requested amount is at least that amount. If the requested amount is below the effective minimum amount, no tenure works: `NONE_FEASIBLE` with reason `MIN_TICKET`. A scenario that uses a tenure above the requested one must be visible in the scenario (its tenure and label; there is no flag field, D-ST-4).
- **D-ST-2 Step 7.** Take the largest feasible amount among the candidates; ties go to the shortest tenure. "No worse than the requested one" holds by construction. The extension rule of D-ST-1 applies only when none of those tenures (at or below the requested one) reaches the effective minimum amount.
- **D-ST-3 No structure.** With no structure the proposal's `binding_constraint` is `NONE_FEASIBLE` (amount 0, EMI 0, `sanctionable` False). Reason codes are returned in the planner's `Plan` as information only: the agent carries them in `AgentOutput.missing`, nothing reads them and the store keeps none. This is a known limit; a possible later fix, on the hardening list, is that `CHK_AGENT_INCONCLUSIVE` reads the Structuring status. The REQUESTED scenario's `binding_constraint` shows why the request failed: `MIN_TICKET`, `DSCR_CAPACITY` or `POLICY_CAP`. The reason set is closed: `RISK_INCONCLUSIVE`, `CAPACITY_INCONCLUSIVE`, `CAPACITY_NOT_POSITIVE`, `MIN_TICKET`, `FORMULA_INCONCLUSIVE`. A formula that returns INCONCLUSIVE gives `FORMULA_INCONCLUSIVE`, never a guess. Policy writes `NO_FEASIBLE_STRUCTURE` for every proposal whose binding is `NONE_FEASIBLE`. Exception (section 12): when the grade or the capacity is inconclusive and no other failure reason applies, the REQUESTED scenario's binding is `NONE_FEASIBLE`, not `MIN_TICKET`, `DSCR_CAPACITY` or `POLICY_CAP`; amount and tenure are the requested ones; when only the capacity is inconclusive it carries the grade's rate and `EMI_AMORT` of the requested amount and tenure (0 if that formula is INCONCLUSIVE); when the grade is missing, rate 0 and EMI 0.
- **D-ST-4 Scenario bindings.** There is no flag field; a difference is visible in the scenario's tenure and label. `TENURE_LIMIT` is a scenario's binding only when the requested tenure was above the longest allowed one and `DSCR_CAPACITY` would otherwise bind; otherwise the tie-order value (`POLICY_CAP`, `DSCR_CAPACITY`, `REQUESTED`) stays. The contract spelling is `REQUESTED`.
  - REQUESTED: the requested amount and tenure evaluated exactly, shown even if infeasible.
  - RECOMMENDED: the algorithm's result.
  - Property test P9 (section 7): the CONSERVATIVE EMI is at most the RECOMMENDED EMI.
- **D-ST-5 Scenario list.** The list is REQUESTED, RECOMMENDED, CONSERVATIVE, in that order, never more than 3. CONSERVATIVE is the same amount at the next longer allowed tenure, else one rounding unit lower at the same tenure, else omitted. A candidate whose amount would be below the effective minimum amount is omitted. With no structure the list is only REQUESTED, and REQUESTED binds `REQUESTED` when feasible. Property tests P10 (no structure implies amount 0, `sanctionable` False, binding `NONE_FEASIBLE` and a list of only REQUESTED) and P11 (order and labels); P12 covers the binding values.
- **Also decided.**
  - Effective minimum amount: `max(min_ticket_paise, rounding_unit_paise)`. A candidate whose rounded amount is below it is handled as below the minimum ticket: try the next longer allowed tenure (an extended tenure offers only the effective minimum amount, D-ST-1), else `NONE_FEASIBLE` with reason `MIN_TICKET`. Property test P13: no feasible amount is ever below the effective minimum.
  - Policy writes the `NO_FEASIBLE_STRUCTURE` finding; the planner returns the reason code.
  - The planner is pure and does not read `ctx.policy`; the agent sets `sanctionable` after the PROPOSAL-stage policy check.
  - Out-of-range or INCONCLUSIVE inputs give no structure with a reason, never a guess.
  - The design's worked example is 13,866,132 exact (the EMI rounds up), not "about 13,866,131".
  - Inconclusive grade or capacity with no other failure reason: the REQUESTED scenario's binding is `NONE_FEASIBLE` and the reason code is in `reasons`; no EMI is invented beyond the rule in section 12.
  - `max_scenarios` below 3 drops only CONSERVATIVE (P11 keeps REQUESTED and RECOMMENDED); a value below 2 is a policy-bundle fault.
- **D-ST-6 (15 Dec): an extended tenure offers only the effective minimum amount (D-ST-1); this keeps P5 true.**
- **D-ST-7 (15 Dec): a requested tenure below the smallest allowed one is replaced by the smallest allowed tenure, which is the base candidate, not an extension; it offers the full feasible amount; D-ST-6 extension rules apply only above it.**

## 11. Checks against the code (read on d4c09ef)

Section 11.1 is the contract check from the earlier version of this note; section 11.2 is the check of the three statements behind D-ST-3 to D-ST-5.

### 11.1 Contract check (`contracts/proposal.py`)

- **(a) Is there a field that carries the reason for `NONE_FEASIBLE`?** No. `LoanProposal` has exactly: `schema_version`, `proposal_id`, `case_id`, `run_no`, `amount_paise`, `tenure_months`, `emi_paise`, `rate_bps`, `binding_constraint`, `risk_grade`, `sanctionable`, `rounding_unit_paise`, `rationale_claim_ids`, `scenarios`, `proposal_hash`; `ProposalScenario` has `label`, `amount_paise`, `tenure_months`, `emi_paise`, `rate_bps`, `binding_constraint`. Both are `extra="forbid"`. The nearest field, `rationale_claim_ids`, holds claim ids (`ClaimId`), which are hashes built by `make_claim_id` from a claim code, params and evidence ids (`contracts/ids.py`); it is not a reason code. The reason is therefore not stored in the proposal today. Existing places that hold a code: `AgentOutput.missing` (a tuple of strings, not part of the proposal) and a finding's `params` (the Policy agent writes `no_txn_reason` there).
- **(b) Is `TENURE_LIMIT` in the binding-constraint enum?** Yes. `BindingConstraint = Literal["REQUESTED", "POLICY_CAP", "DSCR_CAPACITY", "MIN_TICKET", "TENURE_LIMIT", "NONE_FEASIBLE"]`. It is one value per proposal and one per scenario, so it competes with the other constraint names for the single slot; the contract has no separate place to "record" a moved tenure.
- **(c) Can REQUESTED and RECOMMENDED be identical, and must the scenario label be unique?** Yes to the first, no to the second. The only validators on `LoanProposal` are `_none_feasible_shape` and `_sanctionable_shape`; `scenarios` has `max_length=3` and nothing else, and `ProposalScenario` has no validator. Two scenarios with identical numbers are accepted, and so are two scenarios with the same `label` (the label is a closed enum, `ScenarioLabel`, but not unique). Whether the chosen terms are also listed among `scenarios` is not defined.

### 11.2 The three statements behind D-ST-3 to D-ST-5

- **(i) Does the agent result carry reason codes, as the Cash-Flow agent's `ZERO_DENOMINATOR` does, and does `CHK_AGENT_INCONCLUSIVE` read them? Partly false.**
  - True: `AgentOutput` (`contracts/agent_io.py`) has `status`, `missing: tuple[str, ...]` and `errors`. Credit-Risk puts "<REASON>:<name>" strings in `missing`, Fraud sets status INCONCLUSIVE when `missing` is not empty, and the graph keeps `status`, `missing` and `errors` per agent in its state (`orchestrator/graph.py`, `agent_status`).
  - False: Cash-Flow's `ZERO_DENOMINATOR` does not travel in the agent result. It is `Metric.inconclusive_reason` on an INCONCLUSIVE `Metric`; `kernel/finance/contract_adapter.py` says the Cash-Flow and Fraud agents "write every kernel INCONCLUSIVE as an INCONCLUSIVE `Metric` with this reason and never move it into `AgentOutput.missing`".
  - False: `CHK_AGENT_INCONCLUSIVE` (`agents/challenger/checklist.py`, `_agent_inconclusive`) reads metrics, not agent results. It fires for an INCONCLUSIVE `Metric` whose code is one of `DSCR`, `BANK_TO_GST_RATIO`, `GST_TURNOVER`. The checklist reads agent statuses only for FAILED (`CHK_AGENT_FAILED`) and FALLBACK (`CHK_FALLBACK_USED`). No Challenger check reads an INCONCLUSIVE agent status or `AgentOutput.missing`.
  - Not found: a store field for `AgentOutput.missing` (a search of `store/*.py` for it found nothing). Whether the worker keeps the graph state anywhere is not verified.
  - So, as the code is today, reason codes in the Structuring result are visible in graph state and nowhere a check, the CAM or the officer reads them. D-ST-3 accepts this as a known limit; the possible later fix, on the hardening list, is that `CHK_AGENT_INCONCLUSIVE` reads the Structuring status.
- **(ii) Are `MIN_TICKET` and `NONE_FEASIBLE` both in the binding-constraint enum? Yes.** `BindingConstraint = Literal["REQUESTED", "POLICY_CAP", "DSCR_CAPACITY", "MIN_TICKET", "TENURE_LIMIT", "NONE_FEASIBLE"]`. The requested term is spelled `REQUESTED` there, and that spelling is used throughout (D-ST-4).
- **(iii) Do the scenario types have no validator beyond what section 11.1 lists? True.** `ProposalScenario` has no validator. `LoanProposal` has `_none_feasible_shape` and `_sanctionable_shape` and `scenarios` has `max_length=3`; there is no uniqueness, order or label check. A scenario list of only REQUESTED, and an infeasible REQUESTED with a non-zero amount, are both accepted by the contract. The `NONE_FEASIBLE` shape check applies to the proposal's own fields, not to its scenarios.

## 12. Needs Nikhil

Nothing is left. **Answered (Sathwik, 15 Dec, checked on `contracts/proposal.py`):** when the grade or the capacity is inconclusive and no other failure reason applies, the REQUESTED scenario stays in the list with binding `NONE_FEASIBLE`, and the reason code is in `reasons`.

- The contract accepts it: `ProposalScenario` has `emi_paise: Paise` (at least 0), `rate_bps` at least 0 and no validator, and the `LoanProposal` validators check only the proposal's own fields. Test: `test_t_pln_21c_contract_accepts_emi_0_and_rate_0_in_the_requested_scenario`.
- Grade missing or INCONCLUSIVE: there is no rate, so `rate_bps` is 0 and `emi_paise` is 0.
- Grade known, capacity INCONCLUSIVE: the rate is known, so `rate_bps` is the grade's rate and `emi_paise` is `EMI_AMORT` of the requested amount and tenure (a formula result, not a guess; 0 if that formula is INCONCLUSIVE or the amount is 0).
- In both cases `amount_paise` and `tenure_months` are the requested ones. The scenario list is empty only for a request no `ProposalScenario` can hold (amount below 0 or tenure below 1, which `LoanApplication` already forbids); `plan_mapping.py` handles a missing REQUESTED scenario.

The points of the earlier versions of this section (the reason field, the spelling of `REQUESTED`, the reason-code names, `NONE_FEASIBLE` with `MIN_TICKET`, the Policy finding, "flagged", the scenario list and where a below-smallest tenure is recorded) are answered by D-ST-1 to D-ST-5 and are removed. The [Open] items of section 9 (3, 8, 10, 12 and the open part of 7) can be settled while the planner is written, as long as the answer is recorded here.
