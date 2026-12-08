# Structuring handover note (Saket to Nikhil), 2026-12-06

> **SYNTHETIC.** Every policy number below is an invented value from `config/policy/lending_policy_v1.yaml`, not any real lender's policy.

Structuring moved to you on 6 Dec (R-NK-01). This is one page: what exists, what Policy gives you, the binding-constraint rule, and the open questions. Labels: [VERIFIED] I checked it in the repo today; [NOT VERIFIED] I did not.

## 1. What exists today
- Design: `structuring_design.md` (algorithm, failure table, scenarios, property tests). [VERIFIED] it is the only design; it was written against contracts 0.2.1 and has not been re-read against 1.0.0 line by line.
- Stub: `agents/structuring/agent.py`: `IS_STUB = True`, `run` returns INCONCLUSIVE with `missing = ("AGENT_STUB",)`, writes nothing, never reads `ctx.llm`. [VERIFIED]
- Adapter: `agents/structuring/contract_adapter.py`: `build_proposal(...)` stamps `proposal_hash` with `compute_proposal_hash`; `proposal_id(case_id, run_no)` is `PROP-` plus 16 hex of sha256 of `case_id|run_no`. It does no arithmetic. [VERIFIED]
- Tests for both are in `tests/structuring/` (yours now by CODEOWNERS).

## 2. What Policy gives you
- Policy pass 1 (real) writes the 11 PRE_STRUCTURING results; read them with `CaseReader.policy_results()`. If a HARD result failed, the design still produces a proposal with `sanctionable=False`. [VERIFIED in the design; not built]
- The policy bundle carries, all SYNTHETIC [VERIFIED in the YAML]: `pricing` rate in bps by grade (A 1100, B 1300, C 1500, D 1800, E 2200); `structuring`: `min_ticket_paise` 10,000,000, `rounding_unit_paise` 1,000,000, `max_scenarios` 3, `tenure_options_months` [12, 24, 36, 48, 60].
- The three PROPOSAL-stage HARD rules that judge your output (Policy pass 2, my task W2-SK-02): `POL-AMT-001` amount at most 500,000,000 paise; `POL-TEN-001` tenure at most 60 months; `POL-DSCR-001` `DSCR_PROFORMA` at least "1.25". Read `min_dscr` for the capacity formula from the `POL-DSCR-001` threshold, never hard-code it.
- Pass 2 reads `PROPOSED_AMOUNT` and `PROPOSED_TENURE_MONTHS` from `CaseReader.proposals()`. Do not copy the limits into Structuring: if you do, the code and the policy file can drift.

## 3. The binding-constraint rule
Candidate amount is the minimum of three terms: requested amount, policy maximum amount, principal capacity from `MaxPrincipalReq(emi_capacity, rate_bps, tenure)`. The binding constraint is the term equal to the minimum. Ties are broken in this order: policy cap, DSCR capacity, requested. Rounding goes DOWN to `rounding_unit_paise`; below `min_ticket_paise` after rounding means try the next longer tenure, then `NONE_FEASIBLE`.
- Contract values [VERIFIED in `contracts/proposal.py`]: `REQUESTED`, `POLICY_CAP`, `DSCR_CAPACITY`, `MIN_TICKET`, `TENURE_LIMIT`, `NONE_FEASIBLE`. The design text says `REQUESTED_AMOUNT`; the contract name `REQUESTED` wins.
- `NONE_FEASIBLE` requires amount 0, EMI 0, `sanctionable=False` (contract validator).
- Formula request fields are `DscrEmiCapacityReq(cfads_annual_paise, existing_debt_service_annual_paise, min_dscr)`, `MaxPrincipalReq`, `EmiAmortReq`. The design calls the first two `cfads_annual` and `existing_debt_service_annual`; use the contract names. [VERIFIED]
- All maths goes through `FormulaPort` (Sathwik's `kernel/finance`); no amount, EMI or ratio is computed in the agent.

## 4. Store rules that affect you (decided 4 Dec)
One proposal per `(case_id, run_no)`; a rewrite replaces the row and writes one `RECORD_REPLACED` event. Same inputs must give the same `proposal_hash`, so a second identical write is a no-op. `proposal_id(case_id, run_no)` already matches that key.

## 5. Open questions for you
1. **Where does `DSCR_PROFORMA` live?** `LoanProposal` has no field for it, but `POL-DSCR-001` needs it. My reading: Structuring writes a `DSCR_PROFORMA` metric (CALCULATED, formula `DSCR_PROFORMA`, `agent=STRUCTURING`) and Policy pass 2 reads it from `CaseReader.metrics()`. The store only checks that `metric.agent` equals the writer's agent, so it is allowed; I found no rule saying which agent may write which metric code. Please confirm, or tell me what you prefer. [NOT VERIFIED by a run]
2. **Graph order:** Structuring, then Policy pass 2, then Challenger. Policy pass 2 must run after Structuring writes the proposal and the metric. Please confirm the node order and that Policy runs twice.
3. **`NONE_FEASIBLE`:** Policy pass 2 will write the finding `NO_FEASIBLE_STRUCTURE` (registered, D4) and judge the proposal as it is (amount 0, tenure as given). Do you want Structuring to still emit `tenure_months` of the requested tenure, since the contract requires `tenure_months >= 1`? I assumed yes.
4. **Where do `cfads_annual_paise` and the existing debt service come from?** I did not check which Cash-Flow metrics carry them (R-SK-02 asks Sathwik). [NOT VERIFIED]
5. **Requested tenure not in the allowed set:** the design says use the nearest allowed tenure at or below it and record `TENURE_LIMIT` if that binds. Please confirm that is what you want.
6. **Scenarios:** the design builds REQUESTED, RECOMMENDED, CONSERVATIVE (at most 3, as the contract caps). The rule for CONSERVATIVE ("next longer tenure or one rounding step lower amount") is mine and has no test yet. [NOT VERIFIED]

I am available for questions during Week 3 (W3-SK-03).
