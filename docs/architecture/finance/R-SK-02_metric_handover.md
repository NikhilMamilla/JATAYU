# R-SK-02: final metric names, the `INFLOW_CONCENTRATION` definition, and CFADS (Sathwik to Saket)

Owner: Sathwik. Written Mon 7 Dec 2026 (due Wed 9 Dec 12:00). Also answers board section 7, Structuring item 4 (`cfads_annual_paise`).

Updated Mon 7 Dec by W2-SW-10: the `INFLOW_CONCENTRATION` and `MONTH_END_SPIKE_RATIO` rows and the run counts below are measured on `feat/sathwik-inflow-concentration` through the real graph; the evidence line of section 3 now also lists the denominator's rows.

Measured, not recalled. Every scenario (A_clean, B_circular, B_circular_single_account, C_hidden_instruction; seed 1) was run through the real graph and store on `integration` 897476e plus #104, the real Fraud agent (since merged, `integration` 3aaddc8). The metrics were listed with `list_metrics`, and `build_pre_structuring_facts` was called on A and B.

## 1. Final metric names (what the agents write today)

Reading rule for every consumer: select by **code and period kind**, never by code alone. Several codes also have one row per MONTH.

| Code | Writer | Unit, value type | Period kind, rows per run | Status seen (A, C / B, B-single) | Use it for |
|---|---|---|---|---|---|
| `ABB` | Cash-Flow | PAISE, int (signed) | RANGE, exactly 1 (A9) | OK / PARTIAL | `CLAIM_ABB`; scorecard |
| `AVG_MONTHLY_TURNOVER` | Cash-Flow | PAISE, int | RANGE, 1 | OK / PARTIAL | `CLAIM_INFLOW_TREND` |
| `CASH_DEPOSIT_SHARE` | Cash-Flow | **BPS, int** (2500 = 25 %) | RANGE, exactly 1 (A9) | OK / PARTIAL | `POL-CSH-001`, `CLAIM_CASH_SHARE` |
| `BOUNCE_COUNT` | Cash-Flow | COUNT, int | RANGE, exactly 1 (A9); period = **the last 6 full months** (A: 2025-10-01..2026-03-31) | OK / PARTIAL (3 of 6 months) | `POL-BNC-001`, `CLAIM_BOUNCES` |
| `MONTHS_COVERED` | Cash-Flow | MONTHS, int | RANGE, exactly 1 (A9) | OK / OK | `CHK_MISSING_MONTHS` |
| `DSCR` | Cash-Flow | RATIO, Decimal 4 dp | **FY**, exactly 1 (A9) | OK 3.3333 / INCONCLUSIVE `NO_FINANCIALS` | `CLAIM_DSCR`; scorecard. Never `DSCR_BANK_PROXY` |
| `CFADS_ANNUAL` | Cash-Flow | PAISE, int (signed) | **FY**, exactly 1, `DSCR`'s FY (since 7 Dec 2026, W2-SW-14, CCR-006) | OK 200,000,000 / INCONCLUSIVE `NO_FINANCIALS` | Structuring: `DSCR_EMI_CAPACITY`'s CFADS (section 4) |
| `DEBT_SERVICE_ANNUAL` | Cash-Flow | PAISE, int | **FY**, exactly 1, `DSCR`'s FY (since 7 Dec 2026, W2-SW-14, CCR-006) | OK 60,000,000 / INCONCLUSIVE `NO_FINANCIALS` | Structuring: existing debt service (section 4). 0 is a true value (no debt), not missing |
| `DSCR_BANK_PROXY` | Cash-Flow | RATIO | RANGE, 1 | INCONCLUSIVE `ZERO_DENOMINATOR` (no EMI) on all four | Nothing in policy. It is a proxy under its own code |
| `EMI_OUTFLOW` | Cash-Flow | PAISE, int | RANGE 1, **plus 1 per MONTH** | OK / PARTIAL; value 0 on all four | Context only; see section 4 |
| `TOTAL_INFLOW`, `TOTAL_OUTFLOW`, `NET_INFLOW` | Cash-Flow | PAISE, int | RANGE 1, **plus 1 per MONTH** | OK / PARTIAL | `TOTAL_INFLOW` is all credits, not turnover |
| `MONTHLY_TURNOVER` | Cash-Flow | PAISE, int | MONTH only | OK | Monthly trend chart |
| `TOTAL_INFLOW_ADJ` | Cash-Flow | PAISE | RANGE, at most 1; only on a re-check run (since 7 Dec 2026) | OK / PARTIAL; INCONCLUSIVE `MISSING_INPUT` on a bad re-check | Nothing in policy; Fraud reads it back (since 7 Dec 2026, recon 8.6): an OK one that answers the run's re-check can withdraw `GST_BANK_MISMATCH`, so `GST_BANK_MISMATCH_MEDIUM_PLUS` can turn false after a re-check while `ROUND_TRIPPING` stays |
| `BANK_TO_GST_RATIO` | **Fraud** | RATIO, Decimal 4 dp | RANGE, exactly 1, period = whole applicant window (A6) | OK 1.0169 / INCONCLUSIVE `INSUFFICIENT_PERIOD` (since generator 0.4.0, W2-SW-13: B OK 1.2289, its quarterly return; B-single still INCONCLUSIVE) | `CLAIM_GST_BANK_RECON`. Its existence in any status means "Fraud finished this run" |
| `INFLOW_CONCENTRATION` | Cash-Flow | RATIO, Decimal 4 dp (rounded up) | RANGE, exactly 1 | OK 0.3334 on A and on C (C names its buyers on A's schedule) (generator 0.7.0 names the buyers; a lower bound, the label's true top share is 0.4167) / PARTIAL 0.2760 on B and B-single (before 0.7.0: INCONCLUSIVE `MISSING_INPUT` on A and C, PARTIAL 0.1725 on B) | `POL-CON-001`: `case_facts.py` reads it since #255 (R-SW-10, OK only). PASS on A and C (0.3334, at most 0.50); UNKNOWN on B and B-single (PARTIAL). Quote it as "at least" (hardening item 25). Written from W2-SW-10 |
| `MONTH_END_SPIKE_RATIO` | Cash-Flow | **BPS, int** (CCR-003 section 5; finance design 2.14) | **MONTH**, 1 per month | OK 0 bp every month on all four | Nothing in policy; the Fraud agent's window-dressing check (W2-SW-08) |

Run counts (W2-SW-14): 89 metrics on A and C, 35 on B and B-single. Of those, Cash-Flow writes 86 and 32 (W2-SW-14 adds one FY `CFADS_ANNUAL` and one FY `DEBT_SERVICE_ANNUAL`; W2-SW-10 had 84 and 30; before W2-SW-10: 71 and 26; it adds 1 RANGE `INFLOW_CONCENTRATION` and 1 `MONTH_END_SPIKE_RATIO` per month), Fraud 1, Credit-Risk 2.

Evidence: every bank metric cites its transaction rows **plus the statement's document evidence id**. So a `BOUNCE_COUNT` of 0 cites the statement's page evidence id (kind P), not a transaction; measured on A (`EMI_OUTFLOW` 0 is the same). `CLAIM_BOUNCES` must accept that.

## 2. Mismatches found in Policy and CAM (Saket's files; I changed nothing there)

1. **`POL-CSH-001` can never get its fact.**
   - `case_facts.py` keeps `CASH_DEPOSIT_SHARE` only when `isinstance(value, Decimal)`. The contract unit is BPS, an int (CCR-003 line 145).
   - Measured on clean scenario A: Cash-Flow writes `CASH_DEPOSIT_SHARE` = 0, OK. `build_pre_structuring_facts` returns no `CASH_DEPOSIT_SHARE`, so the rule is UNKNOWN and gives WARN.
   - Fix, either:
     - `Decimal(value) / 10000`, which is exact, then compare with `"0.40"`; or
     - a threshold of `4000` in bps.
2. **`cam_design.md` claim table:**
   - `CLAIM_INFLOW_TREND` reads `AVG_TURNOVER`. The code is `AVG_MONTHLY_TURNOVER`.
   - `CLAIM_CASH_SHARE` says RATIO. The metric is BPS, so convert at render time: 2500 bp is 25.00 %.
   - `CLAIM_BOUNCES`: "the review window" is the metric's own period, the last 6 full months.
3. **`POL-BNC-001` wording.**
   - The description says "in the statement window", following the CCR-002 decision, which says "the RANGE count over the whole statement window".
   - The code, finance design 2.10 and the scorecard all use the last 6 full months.
   - Suggest "in the last 6 full months covered"; Nikhil to correct the CCR-002 decision text.
4. **`CLAIM_NO_FRAUD_SIGNALS`: what "only when the checks ran" means with the real Fraud agent.**
   - The real agent always writes `MULTIHOP_NOT_ASSESSABLE` (MEDIUM, basis MISSING) on a single-account case. Measured, the Fraud findings are:
     - A and C: `MULTIHOP_NOT_ASSESSABLE`;
     - B: `CIRCULAR_TRADING` CRITICAL and `MISSING_FILING` (since generator 0.4.0, W2-SW-13: `GST_BANK_MISMATCH` HIGH, 1863 bp, instead of `MISSING_FILING`);
     - B-single: `MULTIHOP_NOT_ASSESSABLE`, `POSSIBLE_SAME_PARTY` LOW and `MISSING_FILING`.
   - Proposed rule. Emit `CLAIM_NO_FRAUD_SIGNALS` only when both hold:
     - (a) the RANGE `BANK_TO_GST_RATIO` exists for the run;
     - (b) there is no OPEN Fraud finding with basis `RISK_INDICATOR` or `CONTRADICTION`.
   - OPEN Fraud findings with basis MISSING (`MULTIHOP_NOT_ASSESSABLE`, `CYCLE_SEARCH_TRUNCATED`, `MISSING_FILING`) are limitations, not signals. Each must still appear in the CAM, so "no signals" never reads as "everything was checked". With this rule, A and C may say "no fraud signals" and must also state that multi-hop checks were not possible with one account.
5. **No claim wording changes because of the xfail markers.** The four T-A69-01 markers came off in #98 with test ids and assertions unchanged.

## 3. `INFLOW_CONCENTRATION` v1 (definition; implemented in W2-SW-10)

- **Plain English:** the share of the applicant's business credits that came from its single largest counterparty.
- **Maths:** `max over counterparties (business credits from that counterparty) / business credits`, both summed over the applicant statement window.
  - "Business credits" is the same set as `CASH_DEPOSIT_SHARE` and turnover use: credits that are not `EX_OWN_TRANSFER`, `EX_REVERSAL`, `EX_LOAN_DISBURSAL`, `EX_INTEREST`, `EX_PROMOTER_CAPITAL`, `EX_RETURNED_PAYMENT` or `EX_OUT_OF_PERIOD`.
  - It covers applicant statements only.
- **Counterparty:** a node of `kernel/recon/parties.resolve_parties`. Rows merge only on an EXACT match: the same Intake `party_key`, or an identical canonical name.
  - POSSIBLE matches never merge, so the value is a lower bound when one buyer appears under spellings that only POSSIBLE-match. Quote it as "at least" (hardening item 25). Shipped, merged and true readings on the dev seeds are in `finance_design.md` 2.16 (decision 68).
  - Cash credits (the `CASH_DEPOSIT_SHARE` cash rule) and credits that name no counterparty count in the denominator but are never attributed to a counterparty. This is explicit, because a cash row whose `counterparty_raw` names something (for example `CASH DEPOSIT`) would otherwise form a name node in `resolve_parties`.
- **Unit and rounding:** RATIO, 4 dp, rounded **up**, so it is never understated against a "less than or equal" limit.
  - Example: 2,000,001 / 4,000,000 = 0.50000025 gives **0.5001**, so `POL-CON-001` FAILs. Half-even would give 0.5000 and PASS.
  - This is the only RATIO metric rounded up, and the reason is that boundary.
- **Status:**
  - business credits = 0: INCONCLUSIVE `ZERO_DENOMINATOR`;
  - no business credit names a counterparty: INCONCLUSIVE `MISSING_INPUT` (a 0 would be a guess);
  - otherwise the window's status (PARTIAL when the window is partial, as with the other RANGE metrics).
- **Period and count:** RANGE, the applicant statement window, exactly one per run.
- **Evidence:** the top counterparty's credit transaction ids, then the other business credits' (the denominator, so the fraction can be rebuilt from the evidence), then the statements' document evidence ids. On a tie, the smaller node key wins; the value is the same either way.
- **Worked example (golden test in W2-SW-10).** Business credits are Rs 50,00,000:
  - SHAKTI TEXTILES PVT LTD and M/S Shakti Textiles, one EXACT node: Rs 20,00,000;
  - MEHTA STEEL WORKS: Rs 15,00,000;
  - cash deposits: Rs 5,00,000;
  - credits with no counterparty: Rs 10,00,000.

  The value is 20,00,000 / 50,00,000 = **0.4000**, so `POL-CON-001` (at most 0.50) PASSes.
- **For `case_facts.py`:** read the one RANGE `INFLOW_CONCENTRATION` as a Decimal and compare with `"0.50"`; no conversion is needed. Until it exists the fact stays absent and the SOFT rule gives WARN, as today.

## 4. CFADS for Structuring (board section 7, item 4)

- **Agree with a small CCR adding `CFADS_ANNUAL`** (Cash-Flow, PAISE, int, FY, exactly one per run). The value is `DSCR`'s numerator from the same financial statements that `DSCR` picks: `profit_after_tax + depreciation + finance_cost`, with the same evidence, statuses (`NO_FINANCIALS`, PARTIAL part year) and FY.
- **Do not take existing debt service from `EMI_OUTFLOW` x 12.** Scenario A shows why:
  - FY2025-26: CFADS = 120,000,000 + 30,000,000 + 50,000,000 = 200,000,000 paise;
  - debt service = finance cost 50,000,000 + current maturities 10,000,000 = 60,000,000 paise;
  - so `DSCR` = 3.3333.
  - But `EMI_OUTFLOW` is 0 on A: the bank statement shows no EMI-like series. `EMI_OUTFLOW` x 12 would count A as debt-free and overstate its borrowing capacity by Rs 6 lakh a year of debt service.
- **Proposal:** the same CCR also adds `DEBT_SERVICE_ANNUAL` (= `DSCR`'s denominator, `finance_cost + current_maturities_ltd`, same FY and evidence). `DSCR_EMI_CAPACITY` then gets CFADS and existing debt service from one source, consistent with `DSCR`.
- **DONE (7 Dec 2026, W2-SW-14; CCR-006, contracts 1.1.0, #145).** Cash-Flow writes both codes as in section 1. Final rules (CCR-006): `DEBT_SERVICE_ANNUAL` = 0 is a true value; missing current maturities makes only `DEBT_SERVICE_ANNUAL` INCONCLUSIVE `MISSING_INPUT`; evidence per code (`CFADS_ANNUAL`: PAT, depreciation, finance-cost F ids; `DEBT_SERVICE_ANNUAL`: finance-cost, current-maturities F ids), cite the ids that exist and INCONCLUSIVE only when none of that code's ids exists, as `DSCR`; INCONCLUSIVE `OVERFLOW` above the paise cap. Scenario A: 200,000,000 / 60,000,000 = 3.3333 = `DSCR` (T-CFA-23). Definition: finance_design.md 2.4a.
- Both numbers come from the statement `dscr_from_financials` already picks; the formula computes them as `cfads` and `debt_service` (`registry._dscr_value`). So writing them is about 0.25 days for me once the codes exist. Nikhil writes the CCR (board item 4); I can draft it if he prefers.
