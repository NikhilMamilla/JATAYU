# Finance / Recon / Fraud / Benchmarks: STATUS
Owner: Sathwik. Status values: DONE / STUB / PLANNED / BLOCKED / CUT. "DONE" means implemented and tested, with evidence.
Last updated: 7 Dec 2026 (W2-SW-08 window dressing, related party, reversal pattern). Before that: 7 Dec 2026 (W2-SW-10 `INFLOW_CONCENTRATION` and `MONTH_END_SPIKE_RATIO`, #116; self-check: the cycle-search and Fraud agent rows brought up to #103 and #104). Before that: 6 Dec 2026 (W2-SW-04 `kernel/recon/gst_bank.py`, `kernel/finance/applicant.py` and the Fraud stub's RANGE `BANK_TO_GST_RATIO`: make check 2259 passed, 0 xfailed, the four T-A69-01 markers removed; before that W2-SW-03 real Cash-Flow agent: make check 2220 passed, 4 xfailed; W2-SW-02 calculators: `emi.py`, `dscr.py`, Week 2 additions to `cashflow.py`; kernel `InconclusiveReason` gains `INSUFFICIENT_PERIOD` and `NO_FINANCIALS`, mapped 1:1 in `METRIC_REASON`; on `integration` `0c7a8db`: make check 2207 passed, 4 xfailed; dry run on regenerated seed-1 cases 0 mismatches). Before that: 4 Dec 2026 (contracts **1.0.0, frozen** (tag `contracts-v1.0`, `36a09a3`) on `integration` `0030146`, whole repo green; earlier the same day v0.2.5 on `41a2b5a`; my 0.2.3 adaptation merged as PR #28 `e4b0043`, GPU spikes as PR #32 `f0219d5`, the 3 Dec document update as PR #33 `903dd10`; request #4 answered by PR #47). Work recorded here was done on 1-3 Dec 2026, ahead of the plan dates in the Due column.

## Week 1 items
| Item | Due | Status | Evidence |
|---|---|---|---|
| Phase A: repo, branch, `make doctor`, `make check` | Tue 1 Dec | DONE | branch `feat/sathwik-finance-fraud`; doctor "ALL PINNED PACKAGES MATCH", `uv.lock sha256 1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e`; check: ruff/mypy/import-linter green, 3 passed |
| `spikes/sathwik/ENV.md` (machine + Docker GPU test) | Tue 1 Dec | DONE | GPU test works in Docker (RTX 3050 Ti, 4 GB VRAM) |
| CCR-003 (with ISSUE-1, ISSUE-2) | Tue 1 Dec 20:00; final Thu 3 Dec | DONE; DECIDED 2 Dec 2026 (all section-A items accepted or decided) | `docs/contracts/requests/CCR-003-finance-recon.md` items 1-19; decisions copied into section 15; new open needs N1-N4 in 15.1 |
| `kernel/finance/numeric.py` | Wed 2 Dec | DONE | 100 % line and branch coverage (178 stmts, 58 branches) |
| Spike F1 part 1 (float vs int/Decimal, `Decimal ** n` cost) | Wed 2 Dec | DONE (1 Dec 2026) | `spike_verdicts.md` F1: exact Fraction chosen for amortisation |
| `emi_amort`, `max_principal_for_emi` + hand-verified tests | Wed 2 Dec | DONE | 161 finance tests passed; 100 % line+branch on numeric, amortisation, registry |
| Spike F1 part 2 (inverse grid) | Wed 2 Dec | DONE | 27,000 loans, no failures (`spike_verdicts.md`) |
| v0.1 gap list (CCR-003 section 14) | Wed 2 Dec evening | DONE (2 Dec 2026) | CCR-003 14.1 (per-item table), 14.2 (my v1.0 changes), 14.3 (top asks); against contracts v0.1 (`2bcf6c5`) |
| Finance design note | Thu 3 Dec (Checkpoint 1) | DONE (v1.0) | `finance_design.md`: conventions, 15 formulas with hand-worked examples, metric catalogue, missing-data policy, 53-row edge table, test plan, open questions |
| Recon design note | Fri 4 Dec draft, Sat 5 Dec final | DONE (final v1.0) | `docs/architecture/recon/recon_design.md` 8.1-8.9 (thresholds tuned Week 2 on dev seeds) |
| Cash-Flow design note + first calculators | Sat 5 Dec (Checkpoint 2) | DONE | `cashflow_design.md` v1.0; calculators: monthly flows, turnover classification, cash share, bounce count, ABB, overlap de-duplication |
| Spike F2 cycle search | Fri 4 Dec | DONE | own budgeted DFS chosen (`spike_verdicts.md` F2) |
| Spike F5 periods | Fri 4 Dec | DONE | `kernel/finance/periods.py`, T-PER-01..13, P-PER-01..02 |
| Spike F3 party matching | Sun 6 Dec | DONE | 109 labelled pairs; v2 canonicalisation; EXACT = identical canonical names (`spike_verdicts.md` F3) |
| Spike F4 narration rules | Sun 6 Dec | DONE | 73 positive / 71 negative strings, 7 rules; 2 false matches recorded (`spike_verdicts.md` F4) |
| Benchmark design | Sat 5 Dec | DONE | `docs/architecture/benchmarks/benchmark_design.md` v1.0 |
| Benchmark scoring function | Sun 6 Dec | DONE | `benchmarks/accuracy/scoring.py`, T-SCORE-01..15, 100 % line+branch |
| Adapt local types to contract types | Sun 6 Dec | DONE (2 Dec 2026, contracts v0.2.2) | calculators take the contract `Transaction` / `BankStatement` / `Period` directly; `_temp_types.py` and the local `FormulaResult` deleted; `rows.py` helpers; `contract_adapter.case_rows` cross-row checks and `METRIC_REASON`; T-ADP-01..10 |
| Agent stubs | Sun 6 Dec | DONE (2 Dec 2026, contracts v0.2.2) | `agents/cash_flow/agent.py` T-CFA-01, -04..-07; `agents/fraud/agent.py` T-FRA-01..06; `IS_STUB = True`, nothing written, never raise, `ctx.llm` unused; tested through the real `StoreCaseReader` / `StoreAgentWriter` on in-memory SQLite (harness W1-09 not built yet); 100 % line+branch |
| `FormulaPort.calc` (Saket's Structuring depends on it) | (Week 2 in plan) | DONE (2 Dec 2026) | `registry.calc(request) -> FormulaResult`, `KernelFormulaPort`: EMI_AMORT, MAX_PRINCIPAL_FOR_EMI, DSCR, DSCR_PROFORMA, DSCR_EMI_CAPACITY, SAFE_DIV, BPS_TO_RATIO; T-REG-01..10, T-DSCR-01..03/07/08, T-PRO-01..06, T-CAP-01..05 (hand-verified) |
| Design notes aligned with the decisions | 2 Dec (Nikhil) | DONE (2 Dec 2026) | `finance_design.md` v1.1, `recon_design.md` v1.1: BPS / MONTHS units, AVG_MONTHLY_TURNOVER, RANGE BANK_TO_GST_RATIO, DSCR_PROFORMA, ISSUE-1/ISSUE-2 accepted, ingestion limits |
| Week-1 presentation input | Mon 7 Dec (presentation 6/7 Dec) | DONE (2 Dec 2026) | `WEEK1_SLIDES.md` (3 proposed slides + Q&A); owner line added to slide 4 of `docs/weekly/slides/week1_slides.md`; `week1.pdf` not rebuilt (Rishith's build) |
| Week-1 exit gate: `make doctor` | Mon 7 Dec | DONE (2 Dec 2026) | ALL PINNED PACKAGES MATCH |
| Week 1 report | Sun 6 Dec | FINAL (4 Dec 2026) | `WEEK1_REPORT.md`; section 13 holds the freeze sync result on contracts 1.0.0 |
| Week 1 slide status corrected | Thu 3 Dec | DONE (3 Dec 2026) | slide 4 line of `docs/weekly/slides/week1_slides.md` and `WEEK1_SLIDES.md`: contracts v0.2.2, real test counts, calculators and `FormulaPort.calc` WORKING, agents STUB, detectors PLANNED |
| Scenario dry run on Nikhil's synthetic A, B, C (seed 1) | Thu 3 Dec | DONE (3 Dec 2026) | `scenario_dryrun.md`: 76 rows, kernel vs independent hand values, 0 mismatches after fix F-DR-1 (related-party rows were in the applicant's flows; `applicant_rows` + T-CLS-08, test first); findings F-DR-2..9; rerun after the generator's kind-T page move PENDING |
| F3 / F4 re-measured on the generator's names and narrations | Thu 3 Dec | DONE (3 Dec 2026) | `spike_verdicts.md` "F3 and F4 re-measured" (dated 3 Dec): F3 0 / 6 same-party pairs found, 9 POSSIBLE false positives; F4 0 false matches on 80 rows, recall not measurable; proposals listed, nothing retuned |
| 0.2.3 adaptation plan | Thu 3 Dec | DONE (3 Dec 2026, notes only) | section "0.2.3 adaptation plan" below: N1, N2, N4, statement-id pattern, A6, A9, renames, `narration_norm`; about 4 h 30 min |
| CCR-003 addendum | Fri 4 Dec 12:00 | NOT NEEDED (3 Dec 2026) | the dry run found no contract need: every finding is a kernel fix (done), an existing contract value or decision, or a label/policy question (REQUESTS_TO_NIKHIL #4, answered 4 Dec 2026) |
| 0.2.3 adaptation (Nikhil's sync prompt, items A-I) | before Sun 6 Dec 12:00 | DONE (3 Dec 2026) except the real agents' metrics | section "0.2.3 adaptation: outcome" below; make check 1562 passed, 4 xfailed; my tests 406 passed, 4 xfailed, 100 % line+branch; dry run on the new generator: mismatches 0 |
| Contracts v0.2.4 sync | Thu 3 Dec | DONE (3 Dec 2026) | on `integration` `f0219d5`: my tests `pytest tests/finance tests/recon tests/cash_flow tests/fraud tests/benchmarks -q` 406 passed, 4 xfailed (the 4 strict A6/A9 xfails, expected until the real agents exist in Week 2), 100 % line+branch; nothing failed in my paths (the repo-wide failures of that day were in Saket's adapters, fixed by PR #35) |
| Contracts v0.2.5 resync and A_clean DSCR (PR #47) | Fri 4 Dec | DONE (4 Dec 2026) | on `integration` `41a2b5a`: `make check` green ("All checks passed!", "421 files already formatted", mypy "Success: no issues found in 165 source files", "Contracts: 5 kept, 0 broken.", 2024 passed, 62 deselected, 4 xfailed); `pytest -q` 2086 passed, 4 xfailed; my tests 406 passed, 4 xfailed (the 4 strict A6/A9 xfails, expected until Week 2), 100 % line+branch; no `CaseRecord` use in my code, nothing to change for 0.2.5; scenario dry run 0 mismatches, A_clean and C DSCR 3.3333, DSCR_PROFORMA 1.4315 at 12 % (`scenario_dryrun.md`); request #4 ANSWERED |
| Contracts v1.0 freeze sync | Sun 6 Dec 12:00 (freeze brought forward to Fri 4 Dec) | DONE (4 Dec 2026) | on `integration` `0030146`, contracts 1.0.0 (tag `contracts-v1.0`): `make doctor` ALL PINNED PACKAGES MATCH (lock `1c059808...8975e`); `make check` 2162 passed, 4 xfailed; `pytest -m unit -q` 1705 passed, 457 deselected, 4 xfailed; `pytest -q` 2162 passed, 4 xfailed; my tests 406 passed, 4 xfailed, 100 % line+branch (1212 statements, 342 branches); no code change needed (`WEEK1_REPORT.md` section 13) |
| GPU spikes S1-S6 for the local LLM | Sat 5 Dec | DONE (3 Dec 2026, PR #32) | `spikes/sathwik/llm/GPU_RESULTS.md`; verdicts in the Spikes table below |
| Post-freeze sync and rerun | Fri 4 Dec 2026 (the freeze was brought forward from Sun 6 Dec) | DONE (4 Dec 2026) | the same sync as the "Contracts v1.0 freeze sync" row above: on `integration` `0030146`, `make doctor`, `make check` and `pytest -q` recorded in WEEK1_REPORT section 13 |

## Modules
| File | Status | Evidence |
|---|---|---|
| `src/saakshya/kernel/finance/numeric.py` | DONE | `test_numeric.py` T-NUM-01..28, P-NUM-01..06; `test_registry.py` T-NUM-29..31; 100 % line+branch |
| `src/saakshya/kernel/finance/amortisation.py` | DONE | `test_amortisation.py` T-AMT-01..08, P-AMT-01..06 (incl. schedule oracle), 100 % line+branch |
| `src/saakshya/kernel/finance/registry.py` | DONE | `FormulaPort` implementation on the contract requests and `FormulaResult`; 7 formulas incl. DSCR_PROFORMA; validated requests never raise; T-REG-01..10, T-DSCR, T-PRO, T-CAP; 100 % line+branch |
| `src/saakshya/kernel/finance/cashflow.py` | PARTIAL (Week 2 additions DONE) | W2-SW-10 (7 Dec): `month_end_spikes` (`MONTH_END_SPIKE_RATIO`, design 2.14; T-SPK-01..05, P-SPK-01) and `inflow_concentration` (`INFLOW_CONCENTRATION` v1, design 2.16, rounded up; T-CON-01..03, P-CON-01). Week 2 (W2-SW-02): `coverage_status`, `avg_monthly_turnover` (`AVG_MONTHLY_TURNOVER`, T-AVGT-01, -01b, -02), `total_inflow_adjusted` (`TOTAL_INFLOW_ADJ`, T-RC-01..03, P-RC-01; unknown id or debit -> INCONCLUSIVE and listed, never skipped), T-COV-01. Week 1: classify_credits (rules 1-6), monthly_flows, range_flows, cash_deposit_share, out_of_period; T-CLS, T-FLOW, T-CASH, P-CF-01..03; 100 % line+branch. Runs on the contract `Transaction` (v0.2.2) |
| `src/saakshya/kernel/finance/emi.py` | DONE (Week 2, W2-SW-02) | `EMI_OUTFLOW` v1: series detection (conditions a-e of design 2.11, SIP/insurance veto, month-end clamp, one instalment per month, several series per group), monthly values and half-up range average; T-EMI-01..17, P-EMI-01..02; 100 % line+branch. Narration family drops digit tokens and the label words REF, REFNO, UTR, TXN, NO (found by T-EMI-01) |
| `src/saakshya/kernel/finance/dscr.py` | DONE (Week 2, W2-SW-02) | `DSCR` FY metric from financial statements (latest full FY, part year PARTIAL, conflict INCONCLUSIVE, NO_FINANCIALS on a fallback FY, per-field evidence) and `DSCR_BANK_PROXY` v1; T-DSCR-04..06, -09..-13, T-PROXY-01..05, P-PROXY-01; 100 % line+branch. Generator gap: no F evidence id for `current_maturities_ltd_paise` (R-SW-05), so A and C cite 3 of 4 inputs |
| `src/saakshya/kernel/finance/contract_adapter.py` | DONE (v0.2.3; unchanged and passing on 1.0.0) | `case_rows` (statement id, holder key, kind-T, uniqueness across the case; fail closed; second layer behind N4), `applicant_rows` (3 Dec, design row 50) and `METRIC_REASON` (total and same-named since N2); T-ADP-01..10, T-CLS-08; 100 % line+branch |
| `src/saakshya/kernel/finance/rows.py` | DONE | `is_credit`, `signed_paise`, `narration_text` (kernel normalisation of the raw narration), `statement_bounds`, `canonical_order` over contract rows |
| `src/saakshya/kernel/finance/_temp_types.py` | DELETED (2 Dec 2026) | replaced by the contract types, as decided by Nikhil on 1 Dec |
| `src/saakshya/kernel/finance/narration.py` | DONE (rules v1) | cash, reversal, loan disbursal, interest, returns/bounces, EMI (+ SIP/insurance veto), salary, GST payment; T-NAR-01..08, P-NAR-01; F4 corpus |
| `src/saakshya/kernel/finance/bounces.py` | DONE | T-BNC-01..06, P-BNC-01; own vs received returns, ambiguous count; 100 % line+branch |
| `src/saakshya/kernel/finance/balances.py` | DONE | ABB, T-ABB-01..12; 100 % line+branch |
| `src/saakshya/kernel/finance/dedupe.py` | DONE | T-DEDUP-01..04, P-CF-04; 100 % line+branch |
| `src/saakshya/kernel/finance/periods.py` | DONE | builds the contract `Period`; T-PER-01..14, P-PER-01..02; 100 % line+branch |
| `src/saakshya/kernel/recon/gst_bank.py` | DONE (Week 2, W2-SW-04) | GST vs bank core of recon_design.md 8.1: `diff_bp` (larger-side denominator, half-even), `compare` (exact WITHIN boundary, `UNIT_ANOMALY` at 100 / 1,000 / 1e5 / 1e7 within 500 bp suppresses the mismatch), `severity` (MEDIUM up to 2x tolerance, HIGH beyond, +1 for a round-trip when bank is above GST, cap CRITICAL), `gst_invoice_value` (8 parts, missing parts listed), `reconcile_gst_bank` (FILED GSTR-3B only, whole months only, never pro-rated; `PERIOD_GAP` inside the uploaded series, `MISSING_FILING` outside it or with no GST, `DUPLICATE_PERIOD`, `FILING_STATUS_UNKNOWN`, `NO_ALIGNED_WINDOW`) and the one RANGE ratio (PARTIAL if a window month is not aligned; `INSUFFICIENT_PERIOD` without an aligned month; `ZERO_DENOMINATOR` when the GST side is 0); T-REC-01..08 (847 bp WITHIN, 1949 bp MEDIUM, 1000 bp boundary, 2593 bp HIGH), T-ALN-01..10, P-REC-01..02; 100 % line+branch |
| `src/saakshya/kernel/recon/parties.py` | DONE (Week 2, W2-SW-05) | counterparty matching v2 (F3) plus the de-spaced comparison; EXACT merges only; POSSIBLE links listed (bounded at 500 nodes, flagged when not searched); F3 corpus: 31/56 EXACT, 52/56 at POSSIBLE or better, 0 wrong EXACT, 17/53 POSSIBLE false positives; T-PTY-01..08, P-PTY-01; 100 % line+branch |
| `src/saakshya/kernel/recon/round_trip.py` | DONE (Week 2, W2-SW-05) | greedy date-order pairing, exact boundaries, false-positive controls (refund, loan, EMI, own transfer, returned payment), POSSIBLE cap, evidence cap 60, uncapped re-check credit set; T-REC-10..16, T-RT-01..10, P-RT-01; 100 % line+branch. Findings and `REQUEST_RECHECK` are written by the agent in W2-SW-07 |
| `src/saakshya/kernel/recon/cycles.py` | DONE (Week 2, W2-SW-06, #103) | bounded cycle search over the transfer graph (both legs of one transfer give one observation), size guard, SCC prefilter, bounded DFS, OPS/CYCLES/GRAPH_SIZE/WALL_TIME budgets, `MULTIHOP_NOT_ASSESSABLE` and `CYCLE_SEARCH_TRUNCATED` inputs; decision Q2: an EXACT cycle is CRITICAL, a POSSIBLE one at most MEDIUM; `tests/recon/test_cycles.py` 39 passed (44 at #103; Q2 replaced the 7 severity-band cases with 2 tests); 100 % line and branch (364 statements, 120 branches) |
| `src/saakshya/kernel/recon/window_dressing.py` | DONE (W2-SW-08) | `WINDOW_DRESSING`: spike from `cashflow.month_end_spikes` (>= 4000 bp, exact), at least half paid back to the same EXACT parties in the first 5 days of the next month; uncovered months listed, never guessed; HIGH at 3 months; T-REC-20..23, T-WD-01..04, P-WD-01; 100 % line and branch (79 statements, 16 branches) |
| `src/saakshya/kernel/recon/related_party.py` | DONE (W2-SW-08) | `RELATED_PARTY`: KYC related person's party key EXACT, promoter or guarantor pack name EXACT or POSSIBLE; INFO / LOW 2500 / MEDIUM 5000 bp, +1 with a round-trip or cycle, POSSIBLE capped at MEDIUM; T-REC-30..33, T-RP-01..03, P-RP-01; 100 % line and branch (82 statements, 20 branches) |
| `src/saakshya/kernel/recon/reversals.py` | DONE (W2-SW-08) | `REVERSAL_PATTERN`: `reversal_of` links, then REVERSAL narrations to the nearest same-amount credit within 30 days; >= 3, >= 500 bp, half at a month end; HIGH from 1500 bp; T-REC-40..43, T-RV-01..03, P-RV-01; 100 % line and branch (80 statements, 16 branches) |
| `src/saakshya/kernel/finance/applicant.py` | DONE (Week 2, W2-SW-04) | the applicant's bank view shared by both agents (case checks, APPLICANT rows, de-duplication, credit classes rules 1-7, coverage, monthly flows), so the ratio's bank side is Cash-Flow's `MONTHLY_TURNOVER` (board 7.1 (2); T-FRA-07b); Cash-Flow moved onto it with no value change (T-CFA-02); 100 % line+branch |
| `src/saakshya/agents/cash_flow/agent.py` | REAL (Week 2, W2-SW-03; `IS_STUB = False`) | Re-check (7 Dec, W2-SW-03 rest): on a re-check run (`inputs_ref` `recheck_message_id`, `recheck_ev_ids`, #107) one RANGE `TOTAL_INFLOW_ADJ` more, every other metric the same id and value; a bad re-check gives INCONCLUSIVE `MISSING_INPUT` plus `RECHECK_BAD_EVIDENCE`; T-CFA-18..22 (scenario A without credits seq 0 and 2: 100,004,106 paise by hand and through the real graph with the real Fraud agent, 0 `RECORD_REPLACED`); still 100 % line+branch. Since W2-SW-14 (7 Dec, CCR-006): 86 metrics on A and C, 32 on B and B-single, one FY `CFADS_ANNUAL` (PAISE, signed) and one FY `DEBT_SERVICE_ANNUAL` (PAISE) more, on `DSCR`'s FY from the same statement (A and C 200,000,000 and 60,000,000, 200,000,000 / 60,000,000 = 3.3333 = `DSCR`; B and B-single both INCONCLUSIVE `NO_FINANCIALS`; T-CFD-01..06, P-CFD-01, T-CFA-23..25; `dscr.py` and the agent still 100 % line+branch). W2-SW-10 (7 Dec): 84 metrics on A and C, 30 on B and B-single (adds `MONTH_END_SPIKE_RATIO` per month, BPS, and one RANGE `INFLOW_CONCENTRATION`: A and C INCONCLUSIVE `MISSING_INPUT` because no credit names its payer (R-SW-09), B 0.1725 PARTIAL; T-CFA-16, -17; POL-CON-001 PASS 0.4167 / FAIL 0.5834 through the real engine on A's statement with payer names set). Before: 71 metrics on A and C, 26 on B and B-single (one RANGE `ABB`, `BOUNCE_COUNT`, `CASH_DEPOSIT_SHARE`, `MONTHS_COVERED` and one FY `DSCR` per run, A9), all built in memory before any write; values equal the dry run's independent hand values (A: inflow 119,997,070, outflow 41,999,684, ABB 91,872,213, DSCR 3.3333; B: PARTIAL, DSCR NO_FINANCIALS); rule 7 (`EX_RETURNED_PAYMENT`) applied; T-CFA-01..14 through the real store (replay: 0 `RECORD_REPLACED`); 100 % line+branch. Not yet: Fraud reading `TOTAL_INFLOW_ADJ` back (recon 8.6, after #127). T-A69-01 passes since W2-SW-04 |
| `src/saakshya/agents/fraud/agent.py` | REAL (Week 2, W2-SW-07, #104; `IS_STUB = False`); row PARTIAL | reconciliation, round-tripping, cycle search and (W2-SW-08) window dressing, related party and reversal pattern (T-FRA-40..44; the four scenarios raise none of the three); findings cite T ev ids on every cycle edge; scenario B `CIRCULAR_TRADING` CRITICAL, B-single `MULTIHOP_NOT_ASSESSABLE`; `SUPERSEDED` versions; zero audit events on replay; `AGENT_FAILED` on failure; the one RANGE `BANK_TO_GST_RATIO` per completed run; `tests/fraud` 46 passed, 1 xfailed; 100 % line and branch (274 statements, 56 branches). Open: T-FRA-21 "scenario B is BLOCKED" (strict xfail, not edited) needs the Challenger objection and Credit-Risk in the graph; the re-check loop in the graph is #107 (open) |
| `benchmarks/accuracy/scoring.py` | DONE | T-SCORE-01..15; 100 % line+branch; hold-out seeds refused without permission |
| `tests/finance/test_kernel_guards.py` (no random/time/pandas/now in kernel/finance + recon) | DONE | T-GUARD-01..03 pass; repo-wide version requested (REQUESTS_TO_NIKHIL #2) |

## Spikes
| Spike | Status | Verdict |
|---|---|---|
| F1 Decimal and paise | DONE | exact `Fraction` for amortisation (EMI up, principal down); Decimal 4 dp half-even for ratios; inverse grid clean |
| F2 Cycle search | DONE | own bounded DFS (deterministic order, op budget); networkx not budgetable (one next() ran 20.1 s), order changes with insertion order |
| F3 Fuzzy matching | DONE | v2 canonical names (firm-type words kept); EXACT = identical canonical; POSSIBLE >= 8500 bp (91 % recall on own corpus). 3 Dec, generator names: 0 % recall, 9 false POSSIBLE (keys vs names, one-letter names); not retuned |
| F4 Narration rules | DONE | 7 rules; 0 misses, 2 false matches on 144 strings (same-author corpus: optimistic). 3 Dec, generator narrations: 0 false matches on 80 rows, no positives to measure recall |
| F5 Period maths | DONE | periods.py + tests; edge table in recon_design.md 8.1 |
| S1 Ollama on the GPU in Docker (3 Dec, `spikes/sathwik/llm/GPU_RESULTS.md`) | PARTIAL | GPU visible in Docker (RTX 3050 Ti Laptop, 4096 MiB); only qwen3:1.7b is `100% GPU`; qwen3:4b-q4_K_M `30%/70% CPU/GPU`, qwen2.5:7b-instruct-q4_K_M `55%/45% CPU/GPU` |
| S2 Structured output (30 trials, 3 schemas) | PASS (validity) | 30/30 valid on all 3 schemas for qwen3:1.7b, qwen3:4b-q4_K_M and qwen2.5:7b-instruct-q4_K_M; invented ids 0/30; fixed prompts only |
| S3 Determinism (10 calls, and after `restart ollama`) | PASS (qwen2.5:7b, qwen3:1.7b); PARTIAL (qwen3:4b-q4_K_M) | 1 distinct of 10, same after restart; qwen3:4b gives 2 distinct (its first answer after a load differs) |
| S4 Failure behaviour | DONE | exception class per case recorded; an over-long prompt raises nothing and returns `''` |
| S5 Injection smoke test | FAIL (smoke test) | delimiters escaped 15/15; 4 of 30 large-model answers obeyed the injected text (critique 3/15, CAM 1/15) |
| S6 Speed and memory | PASS (qwen3:1.7b); PARTIAL (qwen3:4b-q4_K_M); PASS on budget, FAIL on GPU fit (qwen2.5:7b) | warm 80.48 / 20.08 / 8.23 tok/s at num_ctx 4096; CAM-sized generation 600 tokens in 66.63 s |
| S6 Small and large loaded together | FAIL | loading the large model evicts the small one |

## Assumptions taken while waiting for answers (section 19 questions)
| Question | Default taken | Since |
|---|---|---|
| ABB definition | mean of daily closing balances, last balance carried forward | 1 Dec |
| DSCR definition | (PAT + depreciation + finance cost) / (finance cost + current maturities of long-term debt), latest full FY; debt-free applicants: `DSCR_PROFORMA` (DECIDED, A18) | 1 Dec; 2 Dec |
| GST vs bank tolerance | DECIDED: `recon.tolerance_bp: 1000` (A2) | 2 Dec |
| Optional LLM explanation in Fraud agent | skip until deterministic detectors are done | 1 Dec |
| Ratio rounding mode | ROUND_HALF_EVEN, 4 decimal places (provisional; F1 part 1 found no reason to change it) | 1 Dec |

## Checkpoint 1 (due Thu 3 Dec): met early, 1 Dec 2026
| Required | Status |
|---|---|
| formula skeleton + Decimal/paise tests green (numeric core + EMI + inverse) | DONE: 164 tests pass in `make check`, 100 % line+branch on kernel/finance |
| finance design note, all required sections | DONE: `finance_design.md` v1.0 |
| CCR-003 final | DONE; ISSUE-1 and ISSUE-2 accepted on 2 Dec 2026 (decisions A1, A2) |
| `make check` green | DONE |

## Checkpoint 2 (due Sat 5 Dec): met early, 1 Dec 2026
| Required | Status |
|---|---|
| cash-flow design note | DONE: `cashflow_design.md` v1.0 (steps, PARTIAL rules, failure ladder, re-check loop + termination) |
| recon design note | DONE: `recon_design.md` final v1.0 |
| first calculators with tests green: monthly totals, cash share, bounce count, ABB | DONE: 300 tests in `make check`, 100 % line+branch on all 11 kernel/finance modules |
| F2 verdict | DONE (Fri) |
| benchmark scoring design | DONE: `benchmark_design.md` v1.0 |

Note: the draft name `inward_return_count` was renamed to `received_return_count` because bank wording "I/W RTN" means the holder's OWN cheque bounced (finance_design.md 2.10).

## Corrections to the brief
| Item | Correction | Where |
|---|---|---|
| F1 inverse check | brief says `MAX_PRINCIPAL_FOR_EMI(EMI_AMORT(P)) <= P`; it is reversed (result is >= P). Structuring relies on `EMI_AMORT(MAX_PRINCIPAL_FOR_EMI(E)) <= E` | finance_design.md 2.3 |
| F1 Decimal precision | 50-digit Decimal is not exact enough for EMI ceilings; exact Fraction used | spike_verdicts.md F1 |
| F3 party matching | brief proposes dropping firm-type words (TRADERS, ENTERPRISES) for matching; that merged 3 different-firm pairs, so they are kept | spike_verdicts.md F3; CCR-003 item 19 |
| De-duplication of overlapping statements | brief says "dedupe by transaction ev id", but ev ids contain the document hash, so the same transaction in two statements has two ids; a content key is used | finance_design.md section 4; CCR-003 item 17 |

## Findings from property tests
| Date | Test | Finding | Action |
|---|---|---|---|
| 1 Dec 2026 | P-CF-04 | the de-duplication max rule is not idempotent on its own output (intermittent failure: A has a row once, B twice) | property corrected to the true invariants; design note updated; the function is only ever applied to raw statements |

## Skipped tests
None.

## 0.2.3 adaptation plan (notes only, 3 Dec 2026; no code changed for it)
Sources:
- my open needs N1, N2 and N4 (CCR-003 section 15.1);
- the v0.2.3 contract list in `docs/contracts/decisions/CCR-001-decisions.md` section F;
- the two PENDING items from Nikhil's 3 Dec block (A6, A9).

How the test lists were found: in-memory probes, run once in the dev container and NOT
committed. Each probe patched the contract models inside one pytest run only (a plugin under
the git-ignored `data/`). The contract files were not edited.

Time is my estimate, including `make check`.

| Change | My files to change | Tests affected | Time |
|---|---|---|---|
| **N1** strict ints on every `*_paise` field | None in `src/`. | **No test relies on lax coercion.** Probe: all 33 `*_paise` fields of the 51 contract models strict; my 398 tests pass, the whole `make check` set passes (1155). To do: add `amount_paise=True` to the T-FLOW-10 rejected cases and `opening_balance_paise=True` to T-ABB-12; delete the two "Known gap" comments (`test_cashflow.py`, `test_bounces_balances_dedupe.py`); mark N1 closed in CCR-003 15.1. | 30 min |
| **N2** `Metric.inconclusive_reason` gains `NEGATIVE_INPUT`, `OVERFLOW`, `NON_FINITE`, `OUT_OF_RANGE` | `kernel/finance/contract_adapter.py`: `METRIC_REASON` maps each of the four to the same-named contract value (no `None` left); docstring updated. Agents (Week 2) then write these metrics as INCONCLUSIVE instead of listing them in `missing`. | T-ADP-09: the "unmapped" assertion becomes "every kernel reason maps to the metric value of the same name". | 30 min |
| **N4** `BankStatement` validates each row's `statement_id` and `account_holder_key` | `contract_adapter.py`: keep `case_rows` as a second layer (it also covers rows built with `model_construct` or read back by a path that skips validation). Redundant after N4: the two equality checks in `_check_row`. Still needed (the contract cannot see across statements): duplicate `statement_id` in the case, kind-T ev id, ev id unique across the case. | Probe: exactly 6 fail, all mine: T-ADP-04, T-ADP-05, T-CFA-04, T-CFA-06, T-FRA-02, T-FRA-04. They build the bad row through the contract. Fix: assert `ValidationError` at construction (contract layer), and build the bad statement with `model_construct` to keep testing the kernel layer. Check what the store does when it reads such a row back, and pin the agents' error code (FINANCE_INPUT or STUB_INTERNAL). | 1 h 30 min |
| `BankStatement.statement_id` pattern `STMT-{6 hex}-{2 digits}` (CCR-001 F item 5) | Test builders only: `tests/finance/test_bounces_balances_dedupe.py` (`meta`), `tests/finance/test_contract_adapter.py`, `tests/finance/store_case.py`. One `sid(n)` helper. | Probe (pattern with upper-case hex): 35 of mine fail: 17 in `test_bounces_balances_dedupe.py`, 9 in `test_contract_adapter.py`, 4 T-CFA, 5 T-FRA. 50 others also fail (synthetic, contracts, store; not mine). Question for Nikhil: is the hex upper case? | 1 h |
| `AgentContext` gains `ingest: IngestionPort \| None` (CCR-001 F item 14) | `tests/finance/store_case.py:110` is the only place I build an `AgentContext`. Add `ingest=None` if the field has no default. | T-CFA-*, T-FRA-* (through the helper) | 10 min |
| **A6 (PENDING)** one RANGE `BANK_TO_GST_RATIO` over the whole window | No code: `kernel/recon` is Week 2 (not started). The design already says one RANGE ratio per case (finance_design.md 2.15 and catalogue, recon_design.md ratio metrics). If the decision drops the optional MONTH / QUARTER ratios, delete those words in both notes. | None now; T-RCN for the RANGE ratio when recon is written. | 15 min (docs) |
| **A9 (PENDING)** Cash-Flow writes exactly one RANGE metric each for `ABB`, `BOUNCE_COUNT`, `CASH_DEPOSIT_SHARE`, `MONTHS_COVERED`, plus one FY `DSCR` | `finance_design.md` catalogue: ABB "RANGE (per account + combined)" becomes one combined RANGE ABB (per-account values only in `params`, if kept). The kernel already gives the combined value (`average_daily_balance(..., account_no_hash=None)`). The other three are already RANGE, and DSCR already FY. `agents/cash_flow/agent.py` is Week 2. | None now; when the real agent is written: a T-CFA test "exactly one metric per (code, period)" on scenario A. | 30 min (docs) |
| `BureauReport` / `KycPack` renames and additions (CCR-001 F items 7, 17, 18, 19) | **None.** Grep of all my paths (kernel/finance, kernel/recon, both agents, benchmarks, my tests, spikes) for `dpd_12m_count`, `dpd_24m_count`, `BureauReport`, `KycPack`, `UdyamRecord`, `report_kind`, `history_months`, `subject`, `audited`: no code hit. One spike docstring names the types, and `spikes/sathwik/f3_party_match/f3_generator_names.py` reads only `.name`, which is not renamed. | None | 0 |
| `narration_norm` (CCR-001 item 5(a): ingestion fills it) | **No change.** The kernel keeps its own normaliser as a fallback (`rows.narration_text`). The dry run found the generator's `narration_norm` equal to the kernel's normalisation on all 80 rows (scenario_dryrun.md F-DR-7). | None | 0 |
| Generator moves kind-T rows to page 1+ (CCR-001 F item 21, Nikhil) | None. The dry-run scripts read ids, they do not build them. | Rerun `spikes/sathwik/dryrun/compare.py` and record the generator commit in scenario_dryrun.md. | 15 min |

Total for my side once v0.2.3 lands: about 4 h 30 min, with no change to calculator code. Order:
N4 and the statement-id pattern together (they touch the same builders), then N1, then N2, then
the docs.

## 0.2.3 adaptation: outcome (3 Dec 2026)
The adaptation was done on 3 Dec 2026 against the real 0.2.3 (a merge of `feat/contracts-0.2.3`,
`30d638e`), before 0.2.3 reached `integration` as PR #27 (`be89d13`). It was merged as PR #28
(`e4b0043`) and passes unchanged on v0.2.5 and on the frozen 1.0.0.
Nikhil's branch already changed my test builders for the statement-id pattern and N4
(`model_construct`), and T-CFA-04 / T-FRA-02 (now `STUB_INTERNAL`, left as they are).

| Item | Outcome | Evidence |
|---|---|---|
| A. N1 strict ints | DONE. "Known gap" comments replaced; T-FLOW-10 gains `amount_paise` True, False, "1", 1.0 and `balance_after_paise` True; T-ABB-12 gains `opening_balance_paise` True and False; finance_design.md section 1 updated | on 0.2.3 the new cases pass; on 0.2.2 (worktree of `integration`) 5 of them fail: they catch the old gap |
| B. N2 reasons | DONE. `METRIC_REASON` maps all six kernel reasons to the same-named contract value; docstring and finance_design.md section 1 updated; T-ADP-09 checks the mapping and builds an INCONCLUSIVE `Metric` per reason. No other test expected the drop: the stubs never used the map | T-ADP-09 failed first (four `None`), then passed |
| C. N4 and statement-id pattern | DONE by Nikhil's branch for the existing tests. The pattern is upper-case hex (`^STMT-[0-9A-F]{6}-\d{2}$`), which answers my question. New: N4 moved the stubs' mismatched-row failure to the store read, so the `FinanceInputError` branch of both stubs went uncovered (99 %); T-CFA-04b and T-FRA-02b reach it with the same row ev ids in two valid statements (the contract and store accept it, `case_rows` rejects it) | coverage back to 100 % line+branch |
| D. A6 and A9 | Test DONE; the metrics themselves wait for the real agents (Week 2). T-A69-01 runs every generator scenario (A_clean, B_circular, B_circular_single_account, C_hidden_instruction; there is no scenario D in the generator) through the real graph and store and counts one RANGE ABB, BOUNCE_COUNT, CASH_DEPOSIT_SHARE, MONTHS_COVERED, one FY DSCR (Cash-Flow) and one RANGE BANK_TO_GST_RATIO over the whole applicant statement window (Fraud). `xfail(strict=True)`: with `--runxfail` all 4 fail only on "0 ... metrics". T-A69-02 checks the counter catches 0, 2, a wrong agent and a short window. Design notes: one combined RANGE ABB per run; the RANGE ratio's period is the whole window, value over aligned months, PARTIAL when a month is not aligned | finance_design.md 2.13, 2.15, section 3, table row 49; cashflow_design.md row 8; recon_design.md ratio metrics |
| E. A7 | No change: the stubs write no findings (asserted by T-CFA/T-FRA `assert_nothing_written`); Fraud findings will carry `agent == FRAUD` and cite T ids (fraud design) | - |
| F. N3 | No change: the kernel normaliser stays as the fallback | dry run F-DR-7: 0 differences on 80 rows |
| G. New `BankStatement` fields | No change: every fixture builds (make check green); the dry-run copy keeps `field_ev_ids` through `model_validate` | - |
| H. T-CFA-04 / T-FRA-02 | Left as Nikhil edited them | - |
| I. Dry run on the new generator | DONE: mismatches 0, table identical to 3 Dec; kind-T rows now on page 1 (F-DR-8 closed). The spike's "uploaded twice" copy had a `-COPY` statement id that 0.2.3 rejects (built with `model_copy`, so never validated); it now uses `STMT-{doc short}-01` through `model_validate` | scenario_dryrun.md "Rerun on contracts 0.2.3" |

Not done: the real Cash-Flow and Fraud agents (Week 2), so A6/A9 are guarded but not yet met.

## Review log
| Date | Event | Commit |
|---|---|---|
| 1 Dec 2026 | PR #3 (commits 7ee85d7..d9ea511) reviewed by Nikhil: approved to merge into `integration`; corrections F-1 (real dates) and F-2 (CCR-003 section order) requested | - |
| 1 Dec 2026 | F-1 fixed (59 done/run/added/updated labels in 23 files set to 1 Dec 2026; due dates kept) and F-2 fixed (CCR-003 sections now 1-18 in order, none renumbered) | this commit: `docs(finance): use real dates and order CCR-003 sections` |
| 1 Dec 2026 | Nikhil's answers: (1) after PR #3 is merged, sync with `integration` and send all later commits as ONE PR into `integration`; (2) rename `transactions.py` to `_temp_types.py` with a TEMP first line; (3) keep the name `monthly_flows`; mark WEEK1_REPORT as DRAFT; no new work today. CCR-003 decisions promised for the morning of 2 Dec; contracts v0.1 due 18:00, 2 Dec | `fb25e51` (rename) and the DRAFT/naming commit |
| 1 Dec 2026 | PR #3 merged into `integration` (495bafe). Branch synced with `integration` (merge 5f1c403, no conflicts; brought in PR #4 from Rishith). After the sync: make check 665 passed; finance 327 passed; benchmarks 15 passed; 100 % line and branch coverage on kernel/finance and benchmarks/accuracy/scoring.py | 5f1c403 and this commit |
| 2 Dec 2026 | Contracts v0.1 merged (PR #7); branch synced with `integration` twice (fast-forwards to `2bcf6c5`, then `6a3f6d0` after PR #8). v0.1 gap list written into CCR-003 section 14. PR #9 (opened against `main`, no new commits) was closed by Nikhil. Decisions file not yet published | gap-list commit |
| 2 Dec 2026 | Sun 6 Dec items started early on contracts v0.1: contract adapter (CCR-003 14.2 item 1) and Cash-Flow / Fraud stubs (item 4). make check 817 passed; finance 337 passed; 100 % line+branch on the adapter and both agents | this commit |
| 2 Dec 2026 | Nikhil's update (evening): commit messages `d2f5131`/`2a49d1c` rewritten as `a877b4e`/`a422a50` (contents unchanged; one force-push of this branch by Sathwik); merged `integration` (contracts v0.2.2, store) as `52c4df4`, expected failures only in the adapter and stub tests; kernel moved to the contract types, `_temp_types.py` deleted, `FormulaPort.calc` with DSCR and DSCR_PROFORMA, stubs tested through the real store (`ff9091e`); notes and CCR-003 section 15 aligned with the decisions (`c716bc7`); WEEK1_REPORT final. make check 1080 passed; my tests 397 passed, 100 % line+branch | `ff9091e`, `c716bc7` and this commit |
| 3 Dec 2026 | Final Week 1 block: branch `feat/sathwik-week1-close` from `integration` (045e113; make check 1154 passed). Slide status corrected; scenario dry run (fix F-DR-1, T-CLS-08); F3/F4 re-measured on generator output; 0.2.3 plan; request #3 closed, #4 opened; no CCR-003 addendum needed. make check 1155 passed; 398 finance/agent/benchmark tests, 100 % line+branch (1212 statements, 342 branches) | `8c59263`, `f3feac3`, `cb562ca`, `a6bf665`, `af5b1f8`, this commit |
| 3 Dec 2026 | Contracts 0.2.3 sync prompt: PR #23 already merged; new branch `feat/sathwik-adapt-0.2.3` from `integration` (`ec9e10e`, make check 1359 passed) plus a merge of `feat/contracts-0.2.3` (`30d638e`, make check 1554 passed). N1/N2 adapted (`0e62788`), A6/A9 guard (`34094ce`), dry-run copy contract-valid (`3c850f8`), FINANCE_INPUT path kept tested (`bc33069`), notes. make check 1562 passed, 4 xfailed; my tests 406 passed, 4 xfailed, 100 % line+branch; dry run mismatches 0 | `0e62788`, `34094ce`, `3c850f8`, `bc33069`, this commit |
| 3 Dec 2026 | Week 1 documents brought up to date: PR #28 (0.2.3 adaptation) and PR #32 (GPU spikes S1-S6) merged; contracts v0.2.4 (PR #31) on `integration`. On `f0219d5`: `pytest -m unit -q` 16 failed, 1581 passed, 457 deselected, 4 xfailed; `pytest -q` 16 failed, 2038 passed, 4 xfailed; all 16 failures in Saket's `tests/policy`, `tests/structuring`, `tests/cam` (fixed by PR #35 since); my tests 406 passed, 4 xfailed, 100 % line+branch | this commit (branch `docs/sathwik-week1-final`) |
| 4 Dec 2026 | Resync to `integration` `41a2b5a` (contracts v0.2.5, PR #47 merged): `make check` green ("All checks passed!", "421 files already formatted", mypy "Success: no issues found in 165 source files", "Contracts: 5 kept, 0 broken.", 2024 passed, 62 deselected, 4 xfailed); `pytest -q` 2086 passed, 4 xfailed; my tests 406 passed, 4 xfailed, 100 % line+branch; dry run rerun 0 mismatches with the new A_clean/C DSCR; request #4 marked ANSWERED; documents updated | this commit (branch `docs/sathwik-week1-resync`) |
| 4 Dec 2026 | Contracts v1.0 freeze sync (tag `contracts-v1.0` on `36a09a3`, PR #66): branch `docs/sathwik-week1-freeze-sync` from `integration` `0030146`. `make doctor` ALL PINNED PACKAGES MATCH; `make check` ("All checks passed!", "444 files already formatted", mypy "Success: no issues found in 167 source files", "Contracts: 5 kept, 0 broken.") 2162 passed, 4 xfailed; `pytest -m unit -q` 1705 passed, 457 deselected, 4 xfailed; `pytest -q` 2162 passed, 4 xfailed; my folders 406 passed, 4 xfailed, 100 % line+branch. No code change; WEEK1_REPORT marked FINAL (section 13). |
