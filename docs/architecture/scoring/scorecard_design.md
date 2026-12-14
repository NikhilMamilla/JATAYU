# Credit-Risk scorecard design note (v1, Tue 1 Dec 2026)
Owner: Rishith. Code: `src/saakshya/kernel/scoring/` (pure, mypy strict, no float). Data: `config/scoring/scorecard_v1.yaml`.
Tests: `tests/scoring/` (T-SCR). Sanity run: spike R4 (`docs/architecture/api/spike_verdicts.md`).
**Every band, point value and cut-off is a SYNTHETIC ASSUMPTION for the PoC** (labelled in the YAML), not a real lender's model,
and is to be reviewed by Nikhil and Saket. The scorecard must be boring, auditable and deterministic.

## 1. Inputs (facts) and sources
Credit Risk runs **before** Policy and Structuring, so it never reads the proposal, the requested EMI or the loan amount.
| Fact | Unit | Source | Notes |
|---|---|---|---|
| `BUREAU_SCORE` | integer | Hansika's `BureauReport` | absent when the bureau reports "no history" |
| `BUREAU_HISTORY_MONTHS` | months | `BureauReport` | drives the thin-file switch |
| `BUREAU_DPD30_12M`, `BUREAU_DPD90_24M` | count | `BureauReport` | delinquent accounts per bucket |
| `BUREAU_UTILISATION_BP` | basis points | `BureauReport` | revolving utilisation |
| `BUREAU_ENQUIRIES_6M` | count | `BureauReport` | |
| `VINTAGE_MONTHS` | months | `LoanApplication` date of commencement, computed by the agent with the clock passed in | |
| `ABB` | paise | Sathwik's Cash-Flow metric (CCR-003/5) | absolute bands; the scorecard cannot use the EMI |
| `BOUNCE_COUNT` | count | Cash-Flow (last 6 months) | |
| `CASH_DEPOSIT_SHARE` | basis points | Cash-Flow | |
| `MONTHS_COVERED` | months | Cash-Flow | thin-file card only |
| `DSCR` | ratio (Decimal, 4 dp) | Cash-Flow, from financial statements | never `DSCR_BANK_PROXY`; debt-free applicants get INCONCLUSIVE `DSCR` = missing (CCR-004 item 8c) |
| `BANK_TO_GST_RATIO` | ratio | Fraud agent (CCR-003/5) | which window when several: open question (CCR-004 item 8b) |
| `FRAUD_CRITICAL_COUNT`, `FRAUD_HIGH_COUNT` | count | open Fraud findings by severity | knock-outs only |
| `KYC_MATCH` | 0/1 | Credit-Risk identity check (rule KYC-01) | knock-out only |
Each fact arrives with its evidence ids; the factor result carries them so the UI and CAM can cite them.

## 2. Factors and bands
Bands are `[from, to)`: lower edge inclusive, upper edge exclusive; the first band starts at `null` (minus infinity) and the last
ends at `null` (plus infinity), so **every value falls in exactly one band**. All integers; ratios are quoted decimals.

### Standard card (100 points)
| Factor | Fact | Max | Bands -> points | Why |
|---|---|---|---|---|
| BUREAU_SCORE_F | BUREAU_SCORE | 20 | <600: 0 · 600-649: 5 · 650-699: 10 · 700-749: 15 · >=750: 20 | summary of repayment behaviour |
| DPD30_12M_F | BUREAU_DPD30_12M | 15 | 0: 15 · 1: 8 · 2-3: 3 · >=4: 0 | recent delinquency, strongest short-term signal |
| DPD90_24M_F | BUREAU_DPD90_24M | 10 | 0: 10 · >=1: 0 | any serious past default |
| UTILISATION_F | BUREAU_UTILISATION_BP | 5 | <30%: 5 · 30-59%: 3 · 60-89%: 1 · >=90%: 0 | liquidity stress |
| ENQUIRIES_F | BUREAU_ENQUIRIES_6M | 5 | 0-2: 5 · 3-5: 3 · >=6: 0 | credit hunger |
| VINTAGE_F | VINTAGE_MONTHS | 10 | <12: 0 · 12-35: 4 · 36-59: 7 · >=60: 10 | survival |
| ABB_F | ABB | 10 | <₹1 L: 0 · ₹1-5 L: 4 · ₹5-20 L: 7 · >=₹20 L: 10 | cash cushion |
| BOUNCE_F | BOUNCE_COUNT | 10 | 0: 10 · 1-2: 5 · 3-5: 2 · >=6: 0 | payment discipline |
| CASH_SHARE_F | CASH_DEPOSIT_SHARE | 5 | <20%: 5 · 20-39%: 3 · 40-59%: 1 · >=60%: 0 | verifiability |
| DSCR_F | DSCR | 5 | <1.00: 0 · 1.00-1.24: 2 · 1.25-1.49: 4 · >=1.50: 5 | debt service capacity |
| BANK_GST_F | BANK_TO_GST_RATIO | 5 | <0.70: 0 · 0.70-0.84: 3 · 0.85-1.14: 5 · 1.15-1.29: 3 · >=1.30: 0 | consistency (banded: both directions are bad) |
Bureau behaviour carries 55 points and cash-flow quality 30, as the brief requires ("highest-weight factors are bureau behaviour
and cash-flow quality"). Policy limits (e.g. minimum DSCR) are **not** in the scorecard; they belong to Saket's policy file.

### Thin-file card (100 points, best grade B)
VINTAGE 20 · ABB 20 · BOUNCE 20 · CASH_SHARE 10 · MONTHS_COVERED 10 · DSCR 10 · BANK_GST 10 (same band edges, points rescaled;
see the YAML). With no bureau data, cash-flow quality and survival carry the weight.

## 3. Grade cut-offs
| Grade | Points | Reason |
|---|---|---|
| A | 80-100 | strong on nearly every factor; at most one weak area |
| B | 65-79 | sound with one or two weaknesses |
| C | 50-64 | average; needs the policy and structuring checks to decide |
| D | 35-49 | weak; pricing and limits should reflect it |
| E | 0-34 | very weak or knocked out |
Validated: listed A..E once each, strictly descending, last starts at 0 (every score has a grade). Grade -> rate is Saket's pricing table.

## 4. Knock-outs and caps (proposals for Nikhil/Saket review)
| Code | Condition | Cap | If the fact is missing |
|---|---|---|---|
| CAP_KYC_MISMATCH | `KYC_MATCH == 0` (rule KYC-01) | E | INCONCLUSIVE (identity must be known) |
| CAP_CRITICAL_FRAUD | `FRAUD_CRITICAL_COUNT >= 1` | E | INCONCLUSIVE (fraud check must have run) |
| CAP_HIGH_FRAUD | `FRAUD_HIGH_COUNT >= 1` | D | INCONCLUSIVE |
| CAP_THIN_FILE | thin-file card used | B | n/a |
The final grade is the worst of the points grade and every triggered cap; each applied cap is listed in the result.
A knock-out never improves a grade (property test T-SCR-72). The scorecard does not override policy: a capped grade is still
subject to every policy rule.

## 5. Thin-file path
Thin-file card when `BUREAU_HISTORY_MONTHS` is missing (no bureau report or "no history") or below `thin_file_min_history_months`
(6, in the YAML). The result has `thin_file = true`; the Credit-Risk agent raises `BUREAU_MISSING_THIN_FILE` (INFO) and the CAM
states the limitation. Best reachable grade B.

## 6. Missing-data policy
A missing fact scores 0 points for its factor, is listed with status MISSING, and is **never imputed**. If the factors with data
carry less than `min_scored_weight_pct` (80 since scorecard 1.1.0, decision W2-RS-08; 70 in 1.0.0) of the card's points, the result is `INCONCLUSIVE` with reason `INSUFFICIENT_DATA`:
no grade, no caps. Missing data therefore only ever lowers a score or withholds a grade; it can never raise one.

## 7. Explainability output (`ScoreResult`, local until contracts v1.0 `RiskAssessment`)
Per factor: factor id, fact, status OK/MISSING, observed value as text, band label, points, max points, evidence ids. Overall:
card, thin_file, raw grade (points only), final grade, points, max points, scored-weight %, caps with their trigger fact,
inconclusive reason, scorecard id/version/hash. A thin adapter maps this to `RiskAssessment` (CCR-004 item 1) after the freeze.

## 8. Versioning and hash
`scorecard_id` + `version` (semver) + `scorecard_hash` = sha256 of the canonical JSON of the **validated** model (sorted keys, no
spaces, Decimals as the strings written). Comments, whitespace and key order do not change it; any number does (T-SCR-11/12).
Every assessment carries the hash; the case pins it (D14). `min_scored_weight_pct` and the thin-file threshold live **in the
scorecard** (not in `config/app.yaml` as CCR-004 item 7 first proposed) because they change grades and must be hash-pinned.

## 9. Validation rules (loader raises `ScorecardInvalid`; an invalid file means the worker refuses to run)
Text: at most 64 KB, not empty, valid UTF-8, top level a mapping. YAML: `SafeLoader` subclass, **duplicate keys refused**,
**floating-point scalars refused** (write `"1.25"`), dates refused, Python/custom tags refused. Schema: unknown keys refused at every
level (`extra="forbid"`); `synthetic: true` required; semver version; every fact code known; factor ids unique; one factor per fact;
2-12 bands per factor; first band open below, last open above, contiguous (no gap, no overlap), `from < to`; points within
`max_points` and some band reaches it; `higher_is_better`/`lower_is_better` factors monotonic; each card totals exactly 100; at most
30 factors per card; standard card can reach A; grades A..E once, strictly descending, ending at 0; knock-out codes unique and
facts known; numbers are integers or plain decimal strings (no exponent) with at most 4 decimal places; booleans are not numbers.

## 10. Failure and edge table
| # | Case | Behaviour | Test |
|---|---|---|---|
| 1 | Value exactly on a band edge | belongs to the upper band (`from` inclusive) | T-SCR-41 |
| 2 | Value one below an edge | lower band | T-SCR-41 |
| 3 | Negative or absurd value (e.g. ABB < 0) | lowest band, never an error | T-SCR-41, T-SCR-74 |
| 4 | Decimal ratio at 4 dp just below an edge (0.9999) | lower band | T-SCR-41 |
| 5 | Missing fact | 0 points, MISSING, listed | T-SCR-42 |
| 6 | Missing weight > 20 % (1.1.0; was > 30 % in 1.0.0) | INCONCLUSIVE, no caps | T-SCR-43, T-SCR-44b, R4 P12 |
| 7 | Missing weight exactly 20 % (1.1.0; was 30 % in 1.0.0) | graded (threshold inclusive) | T-SCR-44 |
| 8 | No bureau / no history | thin-file card | T-SCR-45 |
| 9 | Bureau history exactly at threshold | standard card | T-SCR-46 |
| 10 | Thin-file applicant with perfect points | B (CAP_THIN_FILE) | T-SCR-47 |
| 11 | KYC mismatch on a strong applicant | E | T-SCR-48 |
| 12 | Critical fraud on a strong applicant | E | T-SCR-48, T-SCR-72 |
| 13 | High fraud | D | T-SCR-48 |
| 14 | Several caps | worst wins, all listed | T-SCR-49 |
| 15 | Knock-out fact missing | INCONCLUSIVE with the fact named | T-SCR-50 |
| 16 | Points exactly on a grade cut-off | that grade (80 = A, 79 = B ...) | T-SCR-51 |
| 17 | Same input twice | identical result | T-SCR-52, T-SCR-74 |
| 18 | Unknown fact codes passed in | ignored | T-SCR-53 |
| 19 | Boolean, string, NaN, Infinity or binary floating-point fact value | `TypeError` (programming error) | T-SCR-54/55 |
| 20 | YAML float / duplicate key / tag / date | refused with line and column | T-SCR-02..05, T-SCR-17 |
| 21 | Gap, overlap, closed outer band, `from >= to` | refused | T-SCR-18 |
| 22 | Points above max, max unreachable, non-monotonic | refused | T-SCR-18 |
| 23 | Card total not 100, same fact twice, duplicate ids | refused | T-SCR-18 |
| 24 | Grades unordered, not ending at 0, missing grade | refused | T-SCR-18 |
| 25 | Empty, oversized, non-UTF-8 or non-mapping text | refused | T-SCR-14..16 |
| 26 | `synthetic: false` | refused (PoC rule) | T-SCR-18 |
| 27 | Edited comment only | same hash | T-SCR-11 |
| 28 | Any threshold edited | new hash | T-SCR-12 |
| 29 | Decimal written with an exponent ("1.25e0") | refused | T-SCR-18 |

## 11. Property tests (hypothesis, `tests/scoring/test_properties.py`)
More bureau delinquency never raises the score (T-SCR-70); more bounces never raise the score on either card (T-SCR-71); adding a
critical fraud finding never improves the grade (T-SCR-72); the grade is monotonic in points (T-SCR-73); random facts never raise
and give the same answer twice (T-SCR-74).

## 12. Open questions (for Nikhil and Saket)
1. **DECIDED 6 Dec 2026 (W2-RS-08, DECISIONS_LOG entry 47 item n): 80 %, scorecard 1.1.0.** Was: is 70 % the right
   `min_scored_weight_pct`? R4 profile P12 (bureau score, DSCR and GST ratio all missing) was graded C at exactly 70 %; on 1.1.0
   it is INCONCLUSIVE (rerun in `docs/architecture/api/spike_verdicts.md`).
2. Knock-out caps (E for KYC mismatch / critical fraud, D for high fraud): accepted as caps, or should Policy block instead?
3. Absolute ABB bands assume small MSMEs; once Structuring's EMI exists, a scale-free ratio may be better (but Credit Risk runs first).
4. Which `BANK_TO_GST_RATIO` window to read when several exist (CCR-004 item 8b).
5. R4 extension (P14): bank credits 1.35x GST turnover still grade A (the ratio factor is only 5 points). Either Sathwik's
   `GST_BANK_MISMATCH` above tolerance is at least HIGH (then CAP_HIGH_FRAUD applies), or the factor needs more weight.
