# Cash-Flow agent design note
Owner: Sathwik. Status: **v1.1, agent REAL (6 Dec 2026, W2-SW-03)**; v1.0 met Checkpoint 2 early on 1 Dec 2026. The agent (`agents/cash_flow/agent.py`) runs steps 1-13 below except step 10 (Week 3) and the re-check input of step 12 (message path: request R-SW-04).
Formula definitions are NOT repeated here: they are in `finance_design.md` (section numbers given). Agent 2 in the architecture: deterministic, 2-minute budget, no LLM for numbers.

## 1. Inputs (through `AgentContext` ports only)
| Input | Port | Used for |
|---|---|---|
| Applicant bank statements (header + transactions) | `CaseReader` | every bank metric |
| Related-party statements | `CaseReader` | **ignored** here (Fraud's graph only) |
| Financial statements (latest full FY) | `CaseReader` | `DSCR` |
| KYC related persons (party keys) | `CaseReader` | `EX_PROMOTER_CAPITAL` |
| Intake findings (`BALANCE_BREAK`) | `CaseReader` | linked to `ABB` |
| `REQUEST_RECHECK` messages to `cash_flow` in this run | graph state via `AgentInput` | `TOTAL_INFLOW_ADJ` |
| Config (`cashflow.*`) | `AgentInput` / config | required months, lookback, EMI tolerances |
| Clock | `Clock` | wall-time guard only; never inside a formula |

## 2. Steps (one run)
| # | Step | Kernel function | Status |
|---|---|---|---|
| 1 | Case-level checks and APPLICANT rows (the kernel takes contract types directly since v0.2.2) | `contract_adapter.case_rows`, `applicant_rows` | DONE |
| 2 | Drop second copies from overlapping statements of one account | `dedupe.dedupe_overlapping` | DONE |
| 3 | Coverage: full / partial / gap months, `MONTHS_COVERED` | `periods.coverage_of` | DONE |
| 4 | Classify every credit (turnover vs excluded, with reason codes) | `cashflow.classify_credits` | DONE (rules 1-6; rule 7 below) |
| 5 | Monthly and range flows: `TOTAL_INFLOW`, `TOTAL_OUTFLOW`, `NET_INFLOW`, `MONTHLY_TURNOVER` | `cashflow.monthly_flows`, `range_flows` | DONE |
| 6 | `CASH_DEPOSIT_SHARE` | `cashflow.cash_deposit_share` | DONE |
| 7 | `BOUNCE_COUNT` (+ received-cheque and ambiguous counts) | `bounces.bounce_count` | DONE |
| 8 | `ABB` per applicant account and combined (the agent writes the combined value only: one RANGE `ABB` per run, A9) | `balances.average_daily_balance` | DONE |
| 9 | `EMI_OUTFLOW` (recurring-debit detection) | `emi.detect_emi_series`, `emi.emi_outflow` | DONE (Week 2) |
| 10 | `MONTH_END_SPIKE_RATIO` | `cashflow` | Week 2 |
| 11 | `DSCR` (financials) and `DSCR_BANK_PROXY` | `dscr.dscr_from_financials`, `dscr.dscr_bank_proxy` | DONE (Week 2) |
| 12 | If a re-check message is present: `TOTAL_INFLOW_ADJ` | `cashflow.total_inflow_adjusted` | kernel DONE (Week 2); message path open (R-SW-04) |
| 13 | Build all metrics in memory, then write them through the writer | agent (`plan`, then `run`) | DONE (Week 2) |
Rule 7 of the classification (`EX_RETURNED_PAYMENT`: the credit leg that gives back the applicant's own failed payment) is applied after step 7: credits that belong to an OWN_PAYMENT bounce event are reclassified (`cashflow.reclassify_returned_payments`, T-CLS-09; DONE 6 Dec 2026).

## 3. Classification of credits (reason codes)
From `finance_design.md` 2.7, implemented as `CreditClass`. First match wins:
`EX_OUT_OF_PERIOD` -> `EX_OWN_TRANSFER` -> `EX_REVERSAL` -> `EX_LOAN_DISBURSAL` -> `EX_INTEREST` -> `EX_PROMOTER_CAPITAL` -> (`EX_RETURNED_PAYMENT`) -> `BUSINESS`.
Every excluded credit is written with its reason code (CCR-003 item 16: `Metric.excluded_ev_ids` + `excluded_reasons`); nothing disappears silently. Out-of-period debits are listed by `cashflow.out_of_period`.

## 4. Period handling and PARTIAL rules
| Situation | Metric status |
|---|---|
| `MONTHS_COVERED >= cashflow.required_months` (12) and no gap month | OK |
| fewer full months than required | every RANGE bank metric PARTIAL, `params.months_covered` set |
| gap month inside the range | PARTIAL, `params.gap_months` listed; ABB never carries a balance across the gap |
| month only partly covered (statement starts or ends mid-month) | that month's MONTH metrics PARTIAL; not counted in `MONTHS_COVERED` |
| several applicant accounts with different coverage | combined ABB over common days only, PARTIAL if any day excluded |
| fewer than `bounce_lookback_months` (6) full months | `BOUNCE_COUNT` PARTIAL |
| no full month at all | `BOUNCE_COUNT` INCONCLUSIVE |
| no bank statement | no bank metrics written; agent status `inconclusive` + MISSING item |
| no financial statements | `DSCR` INCONCLUSIVE (`NO_FINANCIALS`); proxy still written, labelled |
Months are calendar months of `txn_date`; dates are inclusive; financial years run April to March (`periods.py`).

## 5. Metrics written
Catalogue (units, quantisation, period, inputs): `finance_design.md` section 3.
| Code | Definition | Kernel status |
|---|---|---|
| `TOTAL_INFLOW`, `TOTAL_OUTFLOW`, `NET_INFLOW`, `MONTHLY_TURNOVER` | 2.8 | DONE |
| `CASH_DEPOSIT_SHARE` | 2.9 | DONE |
| `BOUNCE_COUNT` | 2.10 (updated 1 Dec 2026: own vs received, ambiguous) | DONE |
| `MONTHS_COVERED` | 2.12 | DONE (`coverage_of`) |
| `AVG_MONTHLY_TURNOVER` | 2.12b | DONE (Week 2, `cashflow.avg_monthly_turnover`) |
| `ABB` | 2.13 | DONE |
| `EMI_OUTFLOW` | 2.11 | DONE (Week 2) |
| `MONTH_END_SPIKE_RATIO` | 2.14 | Week 2 |
| `DSCR`, `DSCR_BANK_PROXY` | 2.4, 2.6 | DONE (Week 2) |
| `TOTAL_INFLOW_ADJ` | 2.8 | DONE (Week 2, kernel) |
Metric ids are deterministic: a hash of `(case_id, run_no, code, period label, account or "*", formula_id, formula_version)`, so a replay writes the same ids and the store ignores the duplicate (idempotent).

## 6. Failure ladder (a deterministic agent has no LLM to fall back from)
| Rung | Meaning here | Examples |
|---|---|---|
| Retry | **Not done by the agent.** The same input always gives the same output, so retrying a calculation is pointless. Transient port/read errors are retried by the orchestrator. | store busy |
| Fallback | a **simpler deterministic path**, always labelled | opening balance missing -> derived from the first row (`balance_source=DERIVED`); printed balance missing -> running balance; no financials -> `DSCR_BANK_PROXY` (separate code, never satisfies a `DSCR` rule) |
| INCONCLUSIVE | the metric cannot be computed honestly; written with a reason, the agent continues with the others | business credits 0 -> `CASH_DEPOSIT_SHARE`; no opening balance and no printed balances -> `ABB`; debt service 0 -> `DSCR` |
| Fail closed | a contract violation or programmer error (`FinanceInputError`: unknown statement id, duplicate ev id, invalid amount) | caught in `run`, turned into an `AgentError`; **no metric of the run is written** (all metrics are built in memory first); status `failed` |
`run` never raises. Logs carry ids only (case, run, metric codes, counts), never narrations, names or amounts.

## 7. The re-check loop (Cash-Flow side)
- **Trigger:** a message `REQUEST_RECHECK`, `code="RECHECK_INFLOW_EXCLUDING"`, from `fraud` to `cash_flow`, `ev_ids` = credit transactions Fraud flagged as round-trip, circular or reversal credits (recon design 8.6).
- **Action:** `TOTAL_INFLOW_ADJ = business credits - those credits`. The ids are a **set** (duplicates ignored); an empty set gives `TOTAL_INFLOW_ADJ = MONTHLY_TURNOVER` summed over the range.
- **Validation (fail closed):** an id that is unknown in this case, or is a debit, makes `TOTAL_INFLOW_ADJ` INCONCLUSIVE (`RECHECK_BAD_EVIDENCE`) with an `AgentError`; it is never silently skipped. The 60-id display cap must not apply to this message (CCR-003 item 10).
- **Output:** the metric lists the excluded ids (`excluded_ev_ids`, reason `EX_FRAUD_FLAGGED`), so Fraud can see which set has already been applied.
- **Termination:** (1) the orchestrator caps re-routes at `graph.max_reroutes_to_fraud` (2); (2) Fraud only sends a new request if its exclusion set is a **strict superset** of the set already applied. Exclusion sets are subsets of a finite set of credits and strictly grow, so the loop ends even without the cap; with the cap it runs at most twice. Cash-Flow's part is a pure function of the message, so recomputation with the same set gives the same metric id and value (no loop on equal input). Test T-LOOP-01 (fake orchestrator, 10 rounds: at most 2 re-checks; an identical request is never emitted).

## 8. Budget
2-minute agent budget (`agents_timeout_s.cash_flow`). Every calculator is O(n log n) in the number of transactions (sorting) plus O(days) for ABB; no unbounded loops, so no operation budget is needed (unlike the cycle search). Measured cost on real-size fixtures: Week 2, once fixtures exist.

## 9. Tests for the agent (Week 2; DONE 6 Dec 2026 as T-CFA-01..14 in `tests/cash_flow/test_cash_flow_agent.py`, except T-LOOP-01, which waits for the re-check message path)
T-CFA-01 stub output validates against `AgentOutput`; T-CFA-02 golden case from fixtures (development seeds) gives the expected metric values; T-CFA-03 replay writes nothing new; T-CFA-04 a `FinanceInputError` gives status `failed`, no metrics written, `run` does not raise; T-CFA-05 no statements -> `inconclusive` + MISSING; T-LOOP-01 re-check loop termination; T-CFA-06 logs contain no narration or amount (log capture).

## 10. As built (6 Dec 2026, W2-SW-03)
- **Periods.** `ABB`, `CASH_DEPOSIT_SHARE`, `MONTHS_COVERED` and the RANGE flows use the applicant statement window; `AVG_MONTHLY_TURNOVER`, `EMI_OUTFLOW` and `DSCR_BANK_PROXY` the full months covered; `BOUNCE_COUNT` its look-back window; `DSCR` its FY (no financial statements: the FY from `dscr.fallback_fy_start`).
- **Evidence.** Every bank metric cites its rows plus the applicant statements' `doc_ev_id`, so a value of 0 still cites the statement that shows it.
- **Statuses.** RANGE metrics follow `cashflow.coverage_status`; `MONTHS_COVERED` is a count and always OK. The agent is `inconclusive` with no applicant statement or when one of the five A9 metrics is INCONCLUSIVE (scenario B: `DSCR` NO_FINANCIALS), else `ok`; `missing` names `BANK_STATEMENT` and `FINANCIAL_STATEMENTS`.
- **Errors.** Reading the case fails as `AGENT_INTERNAL` (retryable); a kernel input violation as `FINANCE_INPUT`; a metric that breaks the contract as `METRIC_CONTRACT` (nothing written); a write failure as `STORE_WRITE` (retryable: a replay writes the same ids); a bug as `AGENT_INTERNAL` (not retryable).
- **Contract limits (no CCR yet).** `Metric` has no params, so excluded-credit reasons, `gap_months` and `balance_source` are not stored; there is no `RECHECK_BAD_EVIDENCE` reason, so a bad re-check id gives `MISSING_INPUT` plus an error.
- **Config.** Agents get no config port; `CashFlowConfig` equals `config/app.yaml` `cashflow.*`, pinned by T-CFA-10.
- **Shared bank view (6 Dec 2026, W2-SW-04).** Steps 1-5 (checks, APPLICANT rows, de-duplication, coverage, classes rules 1-7, monthly flows) moved to `kernel/finance/applicant.py`, which the Fraud agent uses too, so `BANK_TO_GST_RATIO` and `MONTHLY_TURNOVER` share one turnover; no value changed (T-CFA-02).
