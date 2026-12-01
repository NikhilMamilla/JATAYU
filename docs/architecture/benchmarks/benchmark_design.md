# Benchmark harness design (accuracy and consistency)
Owner: Sathwik. Status: **v1.0 design (1 Dec 2026)**. The scoring function is implemented (1 Dec 2026) (`benchmarks/accuracy/scoring.py`); full runs are Week 4.
Targets in the deck (recall >= 90 %, precision >= 85 %, 100 % of numbers match recalculation, 100 % of claims cited, consistency >= 95 % over 5 runs) are **proposed targets, not results**. Nothing in code, docs or slides may state them as achieved until a run shows it.

## 1. Inputs
- **Labels** (owned by Nikhil's generator; never written or edited by Sathwik, risk R4), one file per scenario and seed:
  `{scenario_id, seed, synthetic: true, expected_findings: [{code, min_severity, must_cite_txn_ids, must_cite_ev_kinds}], expected_absent_codes, expected_metric_ranges: [{code, min, max}], expected_case_outcome_hint}`
- **Actual output** of the pipeline for that case: findings (`finding_id, code, severity, ev_ids`) and metrics (`code, period, value, status`).
- **Seeds:** `--seeds` defaults to the development seeds 1-20. Hold-out seeds 1000-1019 are run **only by Nikhil** in Week 4; the harness refuses them unless an explicit `--holdout` flag is given, and that flag is documented for Nikhil only. Sathwik never tunes a detector on hold-out output.
- No network access; reads local files only.

## 2. Matching findings to expectations
Severity order: INFO < LOW < MEDIUM < HIGH < CRITICAL.
1. **De-duplicate actual findings:** two findings with the same code and the same set of cited transaction ids count once (the one with the higher severity, then the smaller `finding_id`).
2. **Pair expectations with findings** of the same code, deterministically: expectations sorted by `(code, sorted must_cite ids)`; for each, the unmatched actual finding of that code with the highest evidence fraction, then the higher severity, then the smaller `finding_id`. Each actual finding pairs with at most one expectation.
3. **Evidence fraction** = `|cited ∩ must_cite| / min(|must_cite|, 60)` (60 = the finding evidence cap; a finding cannot cite more). An expectation with no `must_cite_txn_ids` has fraction 1.
4. **Evidence threshold per code** (default 100 %): `CIRCULAR_TRADING` 100 % (every cycle edge), `ROUND_TRIPPING` 100 %, `WINDOW_DRESSING` 100 %, `REVERSAL_PATTERN` 100 %, `RELATED_PARTY` 100 %, `GST_BANK_MISMATCH` 50 % (the largest contributors are cited, not all), `MISSING_FILING` / limitation codes n/a (no transaction evidence).
5. **True positive (TP):** paired, `severity >= min_severity`, evidence fraction >= threshold, and the cited kinds include `must_cite_ev_kinds`.
6. **Near miss:** paired but failing severity or evidence. It counts as a **false negative** for the expectation (reason `WRONG_SEVERITY` or `PARTIAL_EVIDENCE`), and the actual finding is **not** also a false positive (it is listed as a near miss).
7. **False negative (FN):** an expectation with no TP.
8. **False positive (FP):** an unpaired actual finding whose code is in `expected_absent_codes`, or any unpaired HIGH/CRITICAL finding. Unpaired LOW/MEDIUM findings not in the absent list are listed as `unexpected_low` but not counted (labels do not enumerate every low-level signal).
9. Noise traps (benign look-alikes in the fixtures) are scored through `expected_absent_codes`: a flagged noise trap is an FP.

## 3. Rates (never 100 % by default)
- `recall = TP / (TP + FN)`, `precision = TP / (TP + FP)`, `evidence_recall = cited required ids / required ids` (over all expectations).
- A zero denominator gives **`n/a`**, never 0 % or 100 %.
- Reported per code, per scenario and overall, always with the raw counts next to the percentage (e.g. `9/10 (90.0 %)`). Percentages are computed with integer basis points (no float), shown to one decimal.

## 4. Metric accuracy
- **Range check:** each `expected_metric_ranges` entry: the metric exists, status OK or PARTIAL, `min <= value <= max`.
- **Recalculation check:** a small independent calculator in `benchmarks/accuracy/recalc.py` (written separately from `kernel/finance`, not importing it) recomputes `TOTAL_INFLOW`, `TOTAL_OUTFLOW`, `CASH_DEPOSIT_SHARE` and `ABB` from the fixture transactions; values must match **exactly**. Any difference is listed with both values.

## 5. Report
- Markdown (for humans) and JSON (for diffs and CI), both deterministic: sorted keys, sorted rows, no timestamps inside the scored content (run metadata in a separate header).
- **Always lists the misses** (every FN with its reason, every FP, every near miss, every metric outside its range), even when the rates look good.
- Labels every number as synthetic-data results.

## 6. Consistency (5-run check, Week 4)
Run the same case 5 times (fresh run ids, same inputs); compare finding codes + severities + cited ids and metric values. Deterministic parts must be identical in 5/5 runs; LLM-written text is compared only for claim ids and placeholder values, not wording. Report the share of cases identical across all 5 runs. README in `benchmarks/consistency/`.

## 7. Tests for the scoring function (T-SCORE-xx, implemented 1 Dec 2026)
| Id | Case | Expected |
|---|---|---|
| T-SCORE-01 | perfect match | recall 100 %, precision 100 % |
| T-SCORE-02 | expected finding missing | FN 1, recall 0/1, miss listed |
| T-SCORE-03 | extra HIGH finding | FP 1 |
| T-SCORE-04 | right code, severity below minimum | near miss, FN 1, no FP |
| T-SCORE-05 | cycle finding citing 3 of 4 edge transactions | PARTIAL_EVIDENCE, FN |
| T-SCORE-06 | noise trap flagged (code in absent list) | FP 1 |
| T-SCORE-07 | empty labels and empty output | all rates `n/a` |
| T-SCORE-08 | duplicate actual findings | counted once |
| T-SCORE-09 | input order shuffled | identical report |
| T-SCORE-10 | zero denominators | `n/a`, never 100 % |
| T-SCORE-11 | unexpected LOW finding | listed, not counted |
| T-SCORE-12 | metric outside range / recalculation differs | listed with both values |
| T-SCORE-13 | hold-out seed requested without `--holdout` | refused |
