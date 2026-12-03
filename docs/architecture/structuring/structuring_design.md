# Loan Structuring design (Saket). Status: DESIGN only (stub marker exists)

> **SYNTHETIC.** Every policy number quoted in this document (limits, thresholds, rates, tenures, ratios, day counts) is an invented value from `config/policy/lending_policy_v1.yaml`. It is not any real lender's policy. Policy limits are enforced in code; the LLM never overrides a HARD rule.

## 1. Inputs and outputs
Inputs: `LoanApplication` (requested amount, tenure); policy bundle (`structuring` params, `pricing`, PROPOSAL-stage rules); Cash-Flow metrics (`DSCR_EMI_CAPACITY` via `FormulaPort`, `DSCR`); risk grade (A to E) for the rate. Output: `LoanProposal` plus up to 3 scenarios (REQUESTED, RECOMMENDED, CONSERVATIVE), `proposal_hash` via Nikhil's `compute_proposal_hash`.

## 2. Algorithm (integer paise only; EMI and capacity maths only through `FormulaPort`)
1. Rate: `rate_bps = pricing[grade]`. Grade missing gives NO_FEASIBLE_STRUCTURE (reason RISK_INCONCLUSIVE).
2. EMI capacity from `DscrEmiCapacityReq(cfads_annual, existing_debt_service_annual, min_dscr)` (min_dscr read from the policy rule threshold, never hard-coded). INCONCLUSIVE or capacity <= 0 gives NO_FEASIBLE_STRUCTURE.
3. For each allowed tenure (shortest first, only those <= requested tenure if the request is in the allowed set; else the nearest allowed tenure at or below it): principal capacity = `MaxPrincipalReq(emi_capacity, rate_bps, tenure)`.
4. Candidate = min(requested, policy max amount, capacity principal). Binding constraint = whichever term equals the minimum; **ties broken in this order: POLICY_CAP, DSCR_CAPACITY, REQUESTED_AMOUNT**.
5. Round DOWN to `rounding_unit_paise`. Below `min_ticket_paise` after rounding: try the next longer tenure; if none works, NO_FEASIBLE_STRUCTURE (binding MIN_TICKET).
6. EMI = `EmiAmortReq(amount, rate_bps, tenure)`. Check proposal against PROPOSAL-stage policy rules via `ctx.policy`.
7. Choose the shortest tenure that gives the largest feasible amount no worse than the requested one.

Worked example (illustration computed with Python Decimal; Sathwik's formula owns the exact rounding): requested Rs 40,00,000 (400,000,000 paise), 36 months, grade C (1500 bps), EMI capacity Rs 1,20,000 (12,000,000 paise). Principal capacity at 36 months about 346,167,208 paise. Candidate = min(400,000,000; 500,000,000; 346,167,208) = 346,167,208, binding = DSCR_CAPACITY. Rounded down to the 1,000,000 unit: 346,000,000. EMI about 11,994,204 paise (below capacity, so DSCR holds). The requested amount's EMI would be about 13,866,131, which exceeds capacity.

## 3. Failure modes
| Case | Behaviour |
|---|---|
| DSCR/capacity INCONCLUSIVE | no structure; finding NO_FEASIBLE_STRUCTURE with reason; Challenger objection |
| grade or rate missing | NO_FEASIBLE_STRUCTURE |
| capacity zero or negative | NO_FEASIBLE_STRUCTURE, decline or reduced path |
| requested below min ticket | NO_FEASIBLE_STRUCTURE, binding MIN_TICKET |
| tenure not in allowed set | use nearest allowed at or below; record TENURE_LIMIT if that binds |
| EMI overflow/formula port INCONCLUSIVE | no structure; error, never a guess |
| rounding down to zero | NO_FEASIBLE_STRUCTURE |
| formula port raises | agent status failed (guarded by orchestrator) |
| HARD policy fail upstream | proposal still produced for the officer, `sanctionable=False` |

## 4. Scenarios (why exactly three)
REQUESTED (as asked, shown even if infeasible, flagged), RECOMMENDED (the algorithm's result), CONSERVATIVE (next longer tenure or one rounding step lower amount for extra DSCR margin). Three give the officer a clear range without choice overload; also the contract caps at 3.

## 5. LLM role
None numeric. At most one rationale sentence built from claims with placeholders, produced by the CAM Writer from `CLAIM_PROPOSAL` and `CLAIM_BINDING_CONSTRAINT`.

## 6. proposal_hash
Computed by `compute_proposal_hash` over all fields except the hash; same inputs give the same hash (idempotent re-run).

## 7. Planned property tests
Amount never exceeds requested, policy cap, or capacity principal; EMI <= capacity; monotonic: more DSCR capacity never lowers the amount; amount is a multiple of the rounding unit; idempotent; NO_FEASIBLE has no amount.

## 8. Dependencies (exact ids, v0.2.1)
`EMI_AMORT`, `MAX_PRINCIPAL_FOR_EMI`, `DSCR_EMI_CAPACITY`, `DSCR` (for `DSCR_PROFORMA`), `BPS_TO_RATIO` optional. Risk grade from Rishith's `RiskAssessment`.
