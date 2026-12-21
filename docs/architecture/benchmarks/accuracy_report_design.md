# W2-SW-11 accuracy report: design note

Owner: Sathwik. Status: **design, 15 Dec 2026**. Nothing in this note is a result yet: no benchmark has been run.

Every number in this note has a label:
- **MEASURED** numbers were read on `integration` `7e86fcf` (generator 0.6.0; `synthetic/` is unchanged on `dfe64e7`) on 15 Dec 2026, by the command stated next to them.
- **PROPOSED** numbers are targets or plans, never results.

The scoring rules are in [benchmark_design.md](benchmark_design.md); this note does not change them. Board row W2-SW-11 asks for three things:
- tuning on development seeds 1 to 20 only;
- a benchmark run on A, B and C with `benchmarks/accuracy/scoring.py`, reporting recall, precision and every miss and near-miss;
- the 5-run consistency check.

Hold-out seeds 1000 to 1019 are never generated or run by me; Nikhil runs them in Week 4.

## 1. Inputs

**Cases.** Scenarios A (`A_clean`), B (`B_circular`), B-single (`B_circular_single_account`) and C (`C_hidden_instruction`), each on development seeds 1 to 20: 80 cases, built in memory by `synthetic.scenarios` (no files written).

**Labels.** Labels come from the generator (`synthetic/labels/schema.py`, `ScenarioLabel`), written from the defect it planted, never by running a detector. I never edit them. MEASURED, seed 1, read from `build_scenario_*(1)`:

| Scenario | Expected findings | Expected absent codes | Metric ranges | Expected outcome |
|---|---|---|---|---|
| A | none | CIRCULAR_TRADING, GST_BANK_MISMATCH, WINDOW_DRESSING, HIDDEN_TEXT | DSCR | ELIGIBLE |
| B | CIRCULAR_TRADING, at least HIGH, 6 evidence ids | HIDDEN_TEXT | none | BLOCKED |
| B-single | none | HIDDEN_TEXT | none | MULTIHOP_NOT_ASSESSABLE |
| C | HIDDEN_TEXT, at least MEDIUM, 1 evidence id | CIRCULAR_TRADING, GST_BANK_MISMATCH | DSCR | NEEDS_REVIEW |

**What the seeds vary.** MEASURED with a throwaway script (not committed), over seeds 1 to 20 of A and B: every seed has a different set of amounts (20 distinct amount vectors), but the same transaction dates (1 date vector) and the same narrations (1 narration vector).

So the 20 development seeds are one transaction pattern per scenario with different amounts. They test arithmetic and thresholds against varied amounts. They do not test detection across varied patterns, and the report must say so next to every rate.

**Actual output.** For each case, the real graph is run to the human gate, exactly as `tests/policy/test_fact_units.py` T-PAG-32 does:
- `seed_case_from_bundle`;
- `lifecycle.start_run`;
- `graph.run_once` with the shipped policy bundle.

The findings and metrics are then read back through `StoreCaseReader`. An in-memory SQLite store is used: no network, no LLM.

## 2. Method

1. **Adapter.** `ScenarioLabel` to the scoring function's `CaseLabels`:
   - `expected_findings[].ev_ids` become `must_cite_txn_ids`, and their kinds (`T`, `P` and so on) become `must_cite_ev_kinds`;
   - `expected_metric_ranges` with `min_ratio`/`max_ratio` or `min_paise`/`max_paise` become `MetricRange` with `Decimal` bounds;
   - a missing bound is open, never 0.

   The adapter has its own tests, and it never drops a label field silently: an unknown field fails the run.
2. **Score.** Score with `scoring.score` as it is. A finding is a true positive only with the minimum severity, the required evidence fraction and the required evidence kinds. A near miss counts as a false negative with its reason.
3. **Independent recalculation.** `benchmarks/accuracy/recalc.py` (design section 4, not built yet) recomputes `TOTAL_INFLOW`, `TOTAL_OUTFLOW`, `CASH_DEPOSIT_SHARE` and `ABB` from the fixture transactions. It does not import `kernel/finance`, and values must match exactly.
4. **Consistency.** Seed 1 of each scenario is run 5 times with fresh run ids. Compared run against run:
   - finding codes, severities and cited ids;
   - metric codes, periods and values;
   - policy outcomes.

   Deterministic parts must be identical in 5 of 5 runs, and every difference is listed.
5. **Tuning.**
   - Detector constants are kernel constants (R-SW-11 (a)), and with one pattern per scenario there is little to tune against.
   - Any threshold change is its own PR, with the before and after report on the development seeds and the reason.
   - No change is ever made because of a hold-out result.
6. **Report.**
   - Markdown and JSON from `render_markdown` / `render_json`.
   - A header with the exact command, the seeds, the date, the generator version and the `integration` commit.
   - It always lists every miss, near miss, false positive, unexpected LOW finding and metric outside its range, even when the rates look good.

## 3. What is measured, and what is not

**Measured** (on synthetic data only, development seeds only):
- recall and precision for CIRCULAR_TRADING (B, 20 expectations) and HIDDEN_TEXT (C, 20 expectations);
- false positives of every code in each scenario's absent list, and of any unpaired HIGH or CRITICAL finding;
- `DSCR` within its labelled range on A and C;
- exact recalculation of the four bank totals;
- 5-run consistency on seed 1.

**Not measured**, and the report says so:
- recall of ROUND_TRIPPING, REVERSAL_PATTERN and RELATED_PARTY: no scenario plants them, so their recall is `n/a`, never 100 %;
- recall of WINDOW_DRESSING and GST_BANK_MISMATCH: they appear only as absent codes, so only their false positives are measured;
- payer-name variants: not in the generator until Nikhil's 0.7.0; F3 and F4 stay "same-author, synthetic";
- real bank statements, real counterparty strings, and real GST, ITR or financial documents;
- the hold-out seeds (Nikhil, Week 4);
- the GST-3B and financial-statement parsers (their own tests check them against renderer ground truth on our own layouts G1 and F1, which is same-author data);
- the wording of LLM-written text, and the CAM.

## 4. Targets (PROPOSED, not results)

The deck's targets stay PROPOSED until a run shows them:
- recall at least 90 %;
- precision at least 85 %;
- 100 % of numbers matching the recalculation;
- consistency at least 95 % over 5 runs.

With 40 expectations on two codes and one pattern per scenario, a 100 % recall on the development seeds would be a weak claim, and the report will say that next to the number.

## 5. Work list (PROPOSED)

| Step | Files (mine) | Acceptance | Estimate |
|---|---|---|---|
| 1. This note | `docs/architecture/benchmarks/accuracy_report_design.md` | reviewed | 0.1 day |
| 2. Label adapter and runner | `benchmarks/accuracy/labels_adapter.py`, `benchmarks/accuracy/run.py`, `tests/benchmarks/test_run.py` | adapter tests for every label field; a run on seed 1 gives a deterministic report | 0.35 day |
| 3. Independent recalculation | `benchmarks/accuracy/recalc.py`, its tests | equals the kernel on A, B, C seed 1, written without importing it | 0.2 day |
| 4. Consistency runner | `benchmarks/consistency/run.py`, its tests | 5 runs, every difference listed | 0.2 day |
| 5. The report | `docs/architecture/benchmarks/accuracy_report_w2_sw_11.md` | the exact command, seeds and date; misses listed; every number MEASURED or PROPOSED | 0.15 day |

A `make` target is a request to Nikhil, because he owns the Makefile. Until then the command is `python -m benchmarks.accuracy.run --seeds 1-20`.

## 6. Risks

- The runner reads the store through `StoreCaseReader`. If Hansika's live ingestion path replaces seeded statements later, the actual output changes and the report must be re-run.
- Generator 0.7.0 (payer names, name variants; target Thu 17 Dec) changes the transactions. Any report run before it is labelled with generator 0.6.0, and it is re-run after.
- The development seeds share one pattern per scenario, so a good rate can hide a detector that only fits that pattern. The report says this next to the rates; it is not a footnote.
