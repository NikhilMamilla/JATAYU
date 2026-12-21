# W2-SW-11 accuracy report: development seeds, 15 Dec 2026

Owner: Sathwik. **Synthetic data only, development seeds only.** Method:
[accuracy_report_design.md](accuracy_report_design.md); scoring rules: [benchmark_design.md](benchmark_design.md).

Every number in this report is **MEASURED** by the commands below. The deck's targets stay **PROPOSED**: recall at least 90 %, precision at least 85 %, consistency at least 95 %.

## 1. How it was run

Run in the dev container on `integration` `dfe64e7` plus this branch. Generator 0.6.0. The clock is the tests' fixed clock, 2026-12-02 20:00 UTC.

```bash
python -m benchmarks.accuracy.run --seeds 1-20 --out-dir /bench --date 2026-12-15 --commit dfe64e7
python -m benchmarks.consistency.run --seed 1 --runs 5 --out /bench/consistency.md
```

- 80 cases: A, B, B-single and C on seeds 1 to 20. Both commands together took about 35 s, including the container start.
- Each case is seeded into an in-memory store with the orchestrator tests' helper, then run by `graph.run_once` with the active policy bundle to the human gate.
- The generated outputs are kept unedited in [runs/2026-12-15-dev-seeds-gen-0.6.0/](runs/2026-12-15-dev-seeds-gen-0.6.0/): `accuracy_report.md`, `accuracy_report.json` and `consistency.md`. They list every miss, every recalculated value and every outcome.

## 2. Results (MEASURED)

These are run 1's numbers (generator 0.6.0). Run 2, after Nikhil's label correction, is in section 7.

| Measure | Result | Reading |
|---|---|---|
| Recall | 20/40 (50.0 %) | CIRCULAR_TRADING 20/20; HIDDEN_TEXT 0/20 (section 3.1) |
| Precision | 20/40 (50.0 %) | the 20 false positives are GST_BANK_MISMATCH HIGH on B (section 3.2) |
| Evidence recall | 120/140 (85.7 %) | every cycle id cited on all 20 B cases (120/120); the 20 HIDDEN_TEXT ids are missing |
| Metrics within range | 40/40 (100.0 %) | `DSCR` within 3.3000 to 3.4000 on A and C |
| Independent recalculation | 320/320 exact | `TOTAL_INFLOW`, `TOTAL_OUTFLOW`, `MONTHS_COVERED` and `ABB` on all 80 cases |
| Consistency, 5 runs | 4/4 (100.0 %) | seed 1 of each scenario, fresh store and run id each time, no difference |

Per code:

| Code | TP | FN | FP |
|---|---|---|---|
| CIRCULAR_TRADING | 20 | 0 | 0 |
| GST_BANK_MISMATCH | 0 | 0 | 20 |
| HIDDEN_TEXT | 0 | 20 | 0 |

Expected outcome against final status (listed, not scored): all 80 cases end at `AWAITING_APPROVAL`, the human gate. The labels expect ELIGIBLE (A), BLOCKED (B), MULTIHOP_NOT_ASSESSABLE (B-single) and NEEDS_REVIEW (C). Those are judgements for the officer; no case moved past the gate by itself.

## 3. The misses, one by one

### 3.1 HIDDEN_TEXT on C: 20 false negatives

Intake raises `HIDDEN_TEXT` from the ingestion scanner's scan signals. Two measurements show the chain stops before Intake:

- **Seeded path (this benchmark):** the synthetic case bundle carries no scan signals, so nothing can raise the finding.
- **Live path, seed 1** (throwaway script, not committed): C's statement was rendered with the renderer's `HIDDEN_TEXT` variant, uploaded through the real upload service and ingested by the worker (#252's wiring). It stored no scan signal, and its findings were identical to the clean PDF's.

The reason is written in `ingestion/service.py`: the hidden-text and tamper scanner is PLANNED there ("`signals` is always empty"). Hansika's `docs/architecture/ingestion/STATUS.md` says the same: the scanner is done as a library, but not yet written through the service.

So this is a missing wire, not a detector threshold, and there is nothing to tune. It stays a miss until the scanner is wired (Hansika). The C label stays as it is.

What each path needs before HIDDEN_TEXT can be measured (Nikhil, 15 Dec):
- **Seeded path (this benchmark):** scan signals from the real scanner, run on the rendered document. Hand-written signals are not acceptable: they would test the label against itself. **PLANNED.**
- **Live path:** Hansika's wiring of the scanner into `IngestionService`, so an uploaded PDF's signals reach Intake. Hansika is wiring it. **PLANNED.**

Until one of them lands, HIDDEN_TEXT detection is PLANNED. No rate measured here may be presented as hidden-text detection.

**Update, 16 Dec: the live path landed.** Hansika's #269 runs the scanner through `IngestionService`. Measured on `integration` `65f2065` with the same throwaway script as above (not committed), on seeds 1 to 20:
- C's statement was rendered twice, once with the renderer's `HIDDEN_TEXT` variant and once clean, then uploaded and ingested by the worker;
- Intake raised `HIDDEN_TEXT` MEDIUM, citing a scan-signal evidence row, on 20/20 hidden PDFs and on 0/20 clean PDFs;
- MEDIUM meets the C label's minimum severity. The label's evidence id cannot be compared: an uploaded document gets a new document id, so this is not a scored rate.

So the live path is **WORKING** on our synthetic renderer's hidden-text variant only. It says nothing about other ways of hiding text or about real documents. The seeded path, which this benchmark scores, still has no scan signals, so the 20 HIDDEN_TEXT misses stay in runs 1 and 2. They are **PLANNED** until the benchmark runs the real scanner on the rendered document.

### 3.2 GST_BANK_MISMATCH on B: 20 false positives

Fraud raises `GST_BANK_MISMATCH` HIGH on every B case. Seed 1:
- bank inflow is 29,002,022 paise and GST turnover is 23,600,000 paise, so they are 1863 bp apart (tolerance 1000 bp, bank above GST);
- without the 5,000,000 paise of flagged cycle credits, they are 167 bp apart.

So the finding is the planted cycle seen a second time, from the GST side. B's label neither expects it nor lists it as absent. The scoring rules (benchmark_design.md section 2, rule 8) count any unpaired HIGH finding as a false positive, so it counts.

This is a **label question for Nikhil** (the labels are his, and I never edit them):
- if B's label expected `GST_BANK_MISMATCH` (minimum HIGH), precision on these seeds would be 40/40, and recall would be 40/60 with the 20 HIDDEN_TEXT misses;
- if the finding should not stand once the cycle credits are removed, that is a Fraud rule change (mine), made only on his decision, in its own PR.

I changed neither.

**Decision (Nikhil, 15 Dec):** Nikhil corrects B's label in a small PR, justified by the planted cycle arithmetic, and I review it; I do not edit the label. After it merges, the report is re-run into a new folder next to this run, and this run stays in the repo unchanged.

The label change merged in #265 (generator 0.6.1). The re-run is section 7.

## 4. Scoring decision (confirmed by Nikhil, 15 Dec)

Only findings of the detecting agents (Intake, Cash-Flow, Fraud) are scored. Findings of the Policy agent are listed in the generated report's "Findings not scored" table with their counts, not dropped:
- B: `POLICY_HARD_FAIL` CRITICAL ×20 and `POLICY_SOFT_FAIL` HIGH ×20;
- every scenario: `POLICY_UNKNOWN_FACT` LOW.

They are the policy's consequences of a case, not detections. Scored, they would add 40 false positives on B and make precision 20/80.

This was my reading of "actual output" in benchmark_design.md section 1. Nikhil confirmed it on 15 Dec: policy findings stay unscored.

## 5. What these numbers do not say

- **One pattern per scenario.** Across seeds 1 to 20 only the amounts change; the dates and narrations are the same (measured, generator 0.6.0). 20/20 on CIRCULAR_TRADING means one cycle shape with 20 sets of amounts, not 20 different cycles.
- **Codes that are never planted.** No recall is measured for ROUND_TRIPPING, REVERSAL_PATTERN or RELATED_PARTY: no scenario plants them, so their recall is `n/a`. WINDOW_DRESSING and GST_BANK_MISMATCH are absent codes on A and C, so only their false positives are measured (none there).
- **Not covered by this run:**
  - payer-name variants (Nikhil's generator 0.7.0, target Thu 17 Dec): the report is re-run on it;
  - real bank statements and real counterparty strings;
  - real GST, ITR or financial documents;
  - the hold-out seeds (Nikhil, Week 4);
  - the GST-3B and financial-statement parsers;
  - LLM-written text.
- **`CASH_DEPOSIT_SHARE` is not recalculated.** It needs the seven credit classification rules, and no independent copy of them is built.
- **Same-author data.** The labels, the scenarios and the detectors were written by our own team. The hold-out run in Week 4 and real documents are the only fair test.

## 6. Tuning

None. Neither miss is a threshold: one is a missing wire (3.1), the other a label question (3.2), settled by the label change in section 7. No detector constant was changed, and no hold-out seed was generated or run.

## 7. Run 2: after the B label change (15 Dec 2026)

**What changed.** Nikhil's #265 (`7d37435`, generator 0.6.1) adds one expectation to B's label: `GST_BANK_MISMATCH`, minimum HIGH. Its evidence ids are B's GST field ids and every credit row of account A. Between run 1 and run 2, the only change under `synthetic/` is the label: the documents, amounts, dates and narrations are the same. No detector, threshold or scoring rule changed.

**Why.** The label change was derived from the plant's construction, not from the detector's output:
- the plant puts 23,600,000 paise of GST turnover against 29,002,022 paise of credits on account A, 1863 bp apart, outside the 1000 bp tolerance, so MEDIUM;
- the planted cycle sits on those same credits, which raises it one level to HIGH.

I reviewed the arithmetic against the scenario code after #265 merged. Over seeds 1 to 20 the gap is 1860 to 1865 bp, so HIGH holds on every seed. The label was not edited by me.

**How it was run.** Same commands as section 1, on `integration` `884e41e` plus this branch:

```bash
python -m benchmarks.accuracy.run --seeds 1-20 --out-dir /bench --date 2026-12-15 --commit 884e41e
python -m benchmarks.consistency.run --seed 1 --runs 5 --out /bench/consistency.md
```

The outputs are kept unedited in [runs/2026-12-15-dev-seeds-gen-0.6.1-label-b2/](runs/2026-12-15-dev-seeds-gen-0.6.1-label-b2/). Run 1's folder is unchanged.

**Before and after (MEASURED).**

| Measure | Run 1 (generator 0.6.0) | Run 2 (generator 0.6.1) |
|---|---|---|
| Recall | 20/40 (50.0 %) | 40/60 (66.7 %) |
| Precision | 20/40 (50.0 %) | 40/40 (100.0 %) |
| Evidence recall | 120/140 (85.7 %) | 280/300 (93.3 %) |
| Metrics within range | 40/40 | 40/40 |
| Independent recalculation | 320/320 exact | 320/320 exact |
| Consistency, 5 runs | 4/4 | 4/4 |
| `GST_BANK_MISMATCH` TP / FN / FP | 0 / 0 / 20 | 20 / 0 / 0 |
| `HIDDEN_TEXT` TP / FN / FP | 0 / 20 / 0 | 0 / 20 / 0 |

Each B case's `GST_BANK_MISMATCH` finding cites all 8 label ids (4 GST fields and A's 4 credit rows), so the 20 findings that were false positives in run 1 are true positives in run 2. The other changes follow from them: evidence recall gains 160 ids, and precision loses its 20 false positives.

**What run 2 does not change.**
- The 20 HIDDEN_TEXT misses remain. They are the missing scanner wire in section 3.1, PLANNED. Since 16 Dec the live path raises it (section 3.1, update); the seeded path that this benchmark scores does not.
- `GST_BANK_MISMATCH` recall is measured on one planted shape: B's GST return and A's credits, with the same dates on every seed. 20/20 there is one pattern with 20 sets of amounts. Section 5 applies unchanged.

