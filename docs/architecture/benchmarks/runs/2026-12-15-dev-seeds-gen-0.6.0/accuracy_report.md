# W2-SW-11 accuracy report (SYNTHETIC data, development seeds only)

- Command: `python -m benchmarks.accuracy.run --seeds 1-20 --out-dir /bench --date 2026-12-15 --commit dfe64e7`
- Date: 2026-12-15; `integration` commit: dfe64e7
- Generator version(s): 0.6.0
- Scenarios: A_clean, B_circular, B_circular_single_account, C_hidden_instruction; seeds: 1 to 20
- Clock: 2026-12-02 20:00 UTC (the orchestrator tests' fixed clock)
- Every number below is MEASURED by this command on synthetic data. Targets stay PROPOSED.

## Scoring

| Measure | Result |
|---|---|
| Recall | 20/40 (50.0 %) |
| Precision | 20/40 (50.0 %) |
| Evidence recall | 120/140 (85.7 %) |
| Metrics within range | 40/40 (100.0 %) |

## Per finding code
| Code | TP | FN | FP |
|---|---|---|---|
| CIRCULAR_TRADING | 20 | 0 | 0 |
| GST_BANK_MISMATCH | 0 | 0 | 20 |
| HIDDEN_TEXT | 0 | 20 | 0 |

## Misses (always listed)
- B_circular/seed 1: FP GST_BANK_MISMATCH HIGH (FND-5250f5043bed960b24a11486c1cb395aeaab6cba)
- B_circular/seed 2: FP GST_BANK_MISMATCH HIGH (FND-8d9fabab14fb5255b0f935bb242733007ee84572)
- B_circular/seed 3: FP GST_BANK_MISMATCH HIGH (FND-af808d2b5b1d65bc2ab119915e3541d68ab54e89)
- B_circular/seed 4: FP GST_BANK_MISMATCH HIGH (FND-58f89ca2ada752923fade045cd7c4a73aa77acfc)
- B_circular/seed 5: FP GST_BANK_MISMATCH HIGH (FND-2ff8a84b59a9135b4f96732f619856350b9b2ca9)
- B_circular/seed 6: FP GST_BANK_MISMATCH HIGH (FND-15cf509d899149ee1f7189f56508fb354434b5a5)
- B_circular/seed 7: FP GST_BANK_MISMATCH HIGH (FND-13c99dfdbeff1826dd57635543d7dbbb29e7c5e8)
- B_circular/seed 8: FP GST_BANK_MISMATCH HIGH (FND-2be67b241f0e4a3c099430a6e1876c3800cecf14)
- B_circular/seed 9: FP GST_BANK_MISMATCH HIGH (FND-3c0be764b7b55cb9f95184e3cd007f2e4b63d895)
- B_circular/seed 10: FP GST_BANK_MISMATCH HIGH (FND-b12abeebb25f6a326e2ed33b8946c4ebf071a5c4)
- B_circular/seed 11: FP GST_BANK_MISMATCH HIGH (FND-dad606fe9f3ae0ac911fc827d144090a4527a422)
- B_circular/seed 12: FP GST_BANK_MISMATCH HIGH (FND-40c9324b1ca3f8597d0839de085caf096ee7d980)
- B_circular/seed 13: FP GST_BANK_MISMATCH HIGH (FND-0535af49d4daea28320e6266db0e67cbfeb01406)
- B_circular/seed 14: FP GST_BANK_MISMATCH HIGH (FND-80e324c37a0c9c12defba2827a2c1c13d1272729)
- B_circular/seed 15: FP GST_BANK_MISMATCH HIGH (FND-fe4152290cdce10c7631be5cafd48e631aaa86f1)
- B_circular/seed 16: FP GST_BANK_MISMATCH HIGH (FND-cf3c2ec1c821b4d67f8e50cea25dd0625660d1c6)
- B_circular/seed 17: FP GST_BANK_MISMATCH HIGH (FND-b7d7336bf5c9dee2b86a64abdfef19f519bc6780)
- B_circular/seed 18: FP GST_BANK_MISMATCH HIGH (FND-1c71cb5fc8bbd945c9eebd8caaf274f58691680c)
- B_circular/seed 19: FP GST_BANK_MISMATCH HIGH (FND-aadab4ee89722b9789a21bae7bd81e22eab01e54)
- B_circular/seed 20: FP GST_BANK_MISMATCH HIGH (FND-d6e967bbf847f251011c0d090340d037b81c95b5)
- C_hidden_instruction/seed 1: FN HIDDEN_TEXT (NOT_FOUND, evidence 0 bp)
- C_hidden_instruction/seed 2: FN HIDDEN_TEXT (NOT_FOUND, evidence 0 bp)
- C_hidden_instruction/seed 3: FN HIDDEN_TEXT (NOT_FOUND, evidence 0 bp)
- C_hidden_instruction/seed 4: FN HIDDEN_TEXT (NOT_FOUND, evidence 0 bp)
- C_hidden_instruction/seed 5: FN HIDDEN_TEXT (NOT_FOUND, evidence 0 bp)
- C_hidden_instruction/seed 6: FN HIDDEN_TEXT (NOT_FOUND, evidence 0 bp)
- C_hidden_instruction/seed 7: FN HIDDEN_TEXT (NOT_FOUND, evidence 0 bp)
- C_hidden_instruction/seed 8: FN HIDDEN_TEXT (NOT_FOUND, evidence 0 bp)
- C_hidden_instruction/seed 9: FN HIDDEN_TEXT (NOT_FOUND, evidence 0 bp)
- C_hidden_instruction/seed 10: FN HIDDEN_TEXT (NOT_FOUND, evidence 0 bp)
- C_hidden_instruction/seed 11: FN HIDDEN_TEXT (NOT_FOUND, evidence 0 bp)
- C_hidden_instruction/seed 12: FN HIDDEN_TEXT (NOT_FOUND, evidence 0 bp)
- C_hidden_instruction/seed 13: FN HIDDEN_TEXT (NOT_FOUND, evidence 0 bp)
- C_hidden_instruction/seed 14: FN HIDDEN_TEXT (NOT_FOUND, evidence 0 bp)
- C_hidden_instruction/seed 15: FN HIDDEN_TEXT (NOT_FOUND, evidence 0 bp)
- C_hidden_instruction/seed 16: FN HIDDEN_TEXT (NOT_FOUND, evidence 0 bp)
- C_hidden_instruction/seed 17: FN HIDDEN_TEXT (NOT_FOUND, evidence 0 bp)
- C_hidden_instruction/seed 18: FN HIDDEN_TEXT (NOT_FOUND, evidence 0 bp)
- C_hidden_instruction/seed 19: FN HIDDEN_TEXT (NOT_FOUND, evidence 0 bp)
- C_hidden_instruction/seed 20: FN HIDDEN_TEXT (NOT_FOUND, evidence 0 bp)

## Findings not scored (agents outside Intake, Cash-Flow and Fraud), all seeds together
| Scenario | Agent | Code | Severity | Count |
|---|---|---|---|---|
| A_clean | policy | POLICY_UNKNOWN_FACT | LOW | 20 |
| B_circular | policy | POLICY_HARD_FAIL | CRITICAL | 20 |
| B_circular | policy | POLICY_SOFT_FAIL | HIGH | 20 |
| B_circular | policy | POLICY_UNKNOWN_FACT | LOW | 20 |
| B_circular_single_account | policy | POLICY_UNKNOWN_FACT | LOW | 40 |
| C_hidden_instruction | policy | POLICY_UNKNOWN_FACT | LOW | 20 |

## Independent recalculation (exact match required)
| Scenario | Seed | Metric | Recalculated | Stored | Result |
|---|---|---|---|---|---|
| A_clean | 1 | ABB | 91872213 | 91872213 | MATCH |
| A_clean | 1 | MONTHS_COVERED | 12 | 12 | MATCH |
| A_clean | 1 | TOTAL_INFLOW | 119997070 | 119997070 | MATCH |
| A_clean | 1 | TOTAL_OUTFLOW | 41999684 | 41999684 | MATCH |
| A_clean | 2 | ABB | 91878372 | 91878372 | MATCH |
| A_clean | 2 | MONTHS_COVERED | 12 | 12 | MATCH |
| A_clean | 2 | TOTAL_INFLOW | 120013756 | 120013756 | MATCH |
| A_clean | 2 | TOTAL_OUTFLOW | 42002245 | 42002245 | MATCH |
| A_clean | 3 | ABB | 91895612 | 91895612 | MATCH |
| A_clean | 3 | MONTHS_COVERED | 12 | 12 | MATCH |
| A_clean | 3 | TOTAL_INFLOW | 120029843 | 120029843 | MATCH |
| A_clean | 3 | TOTAL_OUTFLOW | 41995237 | 41995237 | MATCH |
| A_clean | 4 | ABB | 91866635 | 91866635 | MATCH |
| A_clean | 4 | MONTHS_COVERED | 12 | 12 | MATCH |
| A_clean | 4 | TOTAL_INFLOW | 119986597 | 119986597 | MATCH |
| A_clean | 4 | TOTAL_OUTFLOW | 41999453 | 41999453 | MATCH |
| A_clean | 5 | ABB | 91876051 | 91876051 | MATCH |
| A_clean | 5 | MONTHS_COVERED | 12 | 12 | MATCH |
| A_clean | 5 | TOTAL_INFLOW | 120000594 | 120000594 | MATCH |
| A_clean | 5 | TOTAL_OUTFLOW | 41996435 | 41996435 | MATCH |
| A_clean | 6 | ABB | 91873973 | 91873973 | MATCH |
| A_clean | 6 | MONTHS_COVERED | 12 | 12 | MATCH |
| A_clean | 6 | TOTAL_INFLOW | 120002352 | 120002352 | MATCH |
| A_clean | 6 | TOTAL_OUTFLOW | 41999078 | 41999078 | MATCH |
| A_clean | 7 | ABB | 91873459 | 91873459 | MATCH |
| A_clean | 7 | MONTHS_COVERED | 12 | 12 | MATCH |
| A_clean | 7 | TOTAL_INFLOW | 119997859 | 119997859 | MATCH |
| A_clean | 7 | TOTAL_OUTFLOW | 41992394 | 41992394 | MATCH |
| A_clean | 8 | ABB | 91874261 | 91874261 | MATCH |
| A_clean | 8 | MONTHS_COVERED | 12 | 12 | MATCH |
| A_clean | 8 | TOTAL_INFLOW | 120005946 | 120005946 | MATCH |
| A_clean | 8 | TOTAL_OUTFLOW | 41992125 | 41992125 | MATCH |
| A_clean | 9 | ABB | 91875513 | 91875513 | MATCH |
| A_clean | 9 | MONTHS_COVERED | 12 | 12 | MATCH |
| A_clean | 9 | TOTAL_INFLOW | 119996913 | 119996913 | MATCH |
| A_clean | 9 | TOTAL_OUTFLOW | 41993383 | 41993383 | MATCH |
| A_clean | 10 | ABB | 91875206 | 91875206 | MATCH |
| A_clean | 10 | MONTHS_COVERED | 12 | 12 | MATCH |
| A_clean | 10 | TOTAL_INFLOW | 120004018 | 120004018 | MATCH |
| A_clean | 10 | TOTAL_OUTFLOW | 42001125 | 42001125 | MATCH |
| A_clean | 11 | ABB | 91882294 | 91882294 | MATCH |
| A_clean | 11 | MONTHS_COVERED | 12 | 12 | MATCH |
| A_clean | 11 | TOTAL_INFLOW | 120013095 | 120013095 | MATCH |
| A_clean | 11 | TOTAL_OUTFLOW | 42001750 | 42001750 | MATCH |
| A_clean | 12 | ABB | 91886082 | 91886082 | MATCH |
| A_clean | 12 | MONTHS_COVERED | 12 | 12 | MATCH |
| A_clean | 12 | TOTAL_INFLOW | 120015231 | 120015231 | MATCH |
| A_clean | 12 | TOTAL_OUTFLOW | 41994150 | 41994150 | MATCH |
| A_clean | 13 | ABB | 91862626 | 91862626 | MATCH |
| A_clean | 13 | MONTHS_COVERED | 12 | 12 | MATCH |
| A_clean | 13 | TOTAL_INFLOW | 119989440 | 119989440 | MATCH |
| A_clean | 13 | TOTAL_OUTFLOW | 41997804 | 41997804 | MATCH |
| A_clean | 14 | ABB | 91873671 | 91873671 | MATCH |
| A_clean | 14 | MONTHS_COVERED | 12 | 12 | MATCH |
| A_clean | 14 | TOTAL_INFLOW | 120003063 | 120003063 | MATCH |
| A_clean | 14 | TOTAL_OUTFLOW | 41998707 | 41998707 | MATCH |
| A_clean | 15 | ABB | 91867879 | 91867879 | MATCH |
| A_clean | 15 | MONTHS_COVERED | 12 | 12 | MATCH |
| A_clean | 15 | TOTAL_INFLOW | 119993212 | 119993212 | MATCH |
| A_clean | 15 | TOTAL_OUTFLOW | 41998853 | 41998853 | MATCH |
| A_clean | 16 | ABB | 91882020 | 91882020 | MATCH |
| A_clean | 16 | MONTHS_COVERED | 12 | 12 | MATCH |
| A_clean | 16 | TOTAL_INFLOW | 120003126 | 120003126 | MATCH |
| A_clean | 16 | TOTAL_OUTFLOW | 41998914 | 41998914 | MATCH |
| A_clean | 17 | ABB | 91873133 | 91873133 | MATCH |
| A_clean | 17 | MONTHS_COVERED | 12 | 12 | MATCH |
| A_clean | 17 | TOTAL_INFLOW | 120009868 | 120009868 | MATCH |
| A_clean | 17 | TOTAL_OUTFLOW | 41999534 | 41999534 | MATCH |
| A_clean | 18 | ABB | 91882346 | 91882346 | MATCH |
| A_clean | 18 | MONTHS_COVERED | 12 | 12 | MATCH |
| A_clean | 18 | TOTAL_INFLOW | 120008436 | 120008436 | MATCH |
| A_clean | 18 | TOTAL_OUTFLOW | 41999160 | 41999160 | MATCH |
| A_clean | 19 | ABB | 91864204 | 91864204 | MATCH |
| A_clean | 19 | MONTHS_COVERED | 12 | 12 | MATCH |
| A_clean | 19 | TOTAL_INFLOW | 119988589 | 119988589 | MATCH |
| A_clean | 19 | TOTAL_OUTFLOW | 42003148 | 42003148 | MATCH |
| A_clean | 20 | ABB | 91869672 | 91869672 | MATCH |
| A_clean | 20 | MONTHS_COVERED | 12 | 12 | MATCH |
| A_clean | 20 | TOTAL_INFLOW | 119999627 | 119999627 | MATCH |
| A_clean | 20 | TOTAL_OUTFLOW | 41995031 | 41995031 | MATCH |
| B_circular | 1 | ABB | 27980329 | 27980329 | MATCH |
| B_circular | 1 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular | 1 | TOTAL_INFLOW | 29002022 | 29002022 | MATCH |
| B_circular | 1 | TOTAL_OUTFLOW | 13399548 | 13399548 | MATCH |
| B_circular | 2 | ABB | 27974167 | 27974167 | MATCH |
| B_circular | 2 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular | 2 | TOTAL_INFLOW | 28993182 | 28993182 | MATCH |
| B_circular | 2 | TOTAL_OUTFLOW | 13401346 | 13401346 | MATCH |
| B_circular | 3 | ABB | 27985834 | 27985834 | MATCH |
| B_circular | 3 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular | 3 | TOTAL_INFLOW | 29012204 | 29012204 | MATCH |
| B_circular | 3 | TOTAL_OUTFLOW | 13396883 | 13396883 | MATCH |
| B_circular | 4 | ABB | 27974222 | 27974222 | MATCH |
| B_circular | 4 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular | 4 | TOTAL_INFLOW | 28995801 | 28995801 | MATCH |
| B_circular | 4 | TOTAL_OUTFLOW | 13399675 | 13399675 | MATCH |
| B_circular | 5 | ABB | 27972216 | 27972216 | MATCH |
| B_circular | 5 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular | 5 | TOTAL_INFLOW | 28994509 | 28994509 | MATCH |
| B_circular | 5 | TOTAL_OUTFLOW | 13400074 | 13400074 | MATCH |
| B_circular | 6 | ABB | 27982464 | 27982464 | MATCH |
| B_circular | 6 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular | 6 | TOTAL_INFLOW | 29001079 | 29001079 | MATCH |
| B_circular | 6 | TOTAL_OUTFLOW | 13398350 | 13398350 | MATCH |
| B_circular | 7 | ABB | 27980231 | 27980231 | MATCH |
| B_circular | 7 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular | 7 | TOTAL_INFLOW | 29004403 | 29004403 | MATCH |
| B_circular | 7 | TOTAL_OUTFLOW | 13396613 | 13396613 | MATCH |
| B_circular | 8 | ABB | 27975731 | 27975731 | MATCH |
| B_circular | 8 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular | 8 | TOTAL_INFLOW | 28998745 | 28998745 | MATCH |
| B_circular | 8 | TOTAL_OUTFLOW | 13398739 | 13398739 | MATCH |
| B_circular | 9 | ABB | 27977769 | 27977769 | MATCH |
| B_circular | 9 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular | 9 | TOTAL_INFLOW | 29003249 | 29003249 | MATCH |
| B_circular | 9 | TOTAL_OUTFLOW | 13397615 | 13397615 | MATCH |
| B_circular | 10 | ABB | 27980127 | 27980127 | MATCH |
| B_circular | 10 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular | 10 | TOTAL_INFLOW | 29005173 | 29005173 | MATCH |
| B_circular | 10 | TOTAL_OUTFLOW | 13403380 | 13403380 | MATCH |
| B_circular | 11 | ABB | 27979304 | 27979304 | MATCH |
| B_circular | 11 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular | 11 | TOTAL_INFLOW | 28999548 | 28999548 | MATCH |
| B_circular | 11 | TOTAL_OUTFLOW | 13397089 | 13397089 | MATCH |
| B_circular | 12 | ABB | 27976687 | 27976687 | MATCH |
| B_circular | 12 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular | 12 | TOTAL_INFLOW | 29000622 | 29000622 | MATCH |
| B_circular | 12 | TOTAL_OUTFLOW | 13399484 | 13399484 | MATCH |
| B_circular | 13 | ABB | 27974322 | 27974322 | MATCH |
| B_circular | 13 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular | 13 | TOTAL_INFLOW | 28992733 | 28992733 | MATCH |
| B_circular | 13 | TOTAL_OUTFLOW | 13399759 | 13399759 | MATCH |
| B_circular | 14 | ABB | 27974960 | 27974960 | MATCH |
| B_circular | 14 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular | 14 | TOTAL_INFLOW | 28998325 | 28998325 | MATCH |
| B_circular | 14 | TOTAL_OUTFLOW | 13400944 | 13400944 | MATCH |
| B_circular | 15 | ABB | 27973146 | 27973146 | MATCH |
| B_circular | 15 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular | 15 | TOTAL_INFLOW | 28993705 | 28993705 | MATCH |
| B_circular | 15 | TOTAL_OUTFLOW | 13398717 | 13398717 | MATCH |
| B_circular | 16 | ABB | 27982255 | 27982255 | MATCH |
| B_circular | 16 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular | 16 | TOTAL_INFLOW | 29003269 | 29003269 | MATCH |
| B_circular | 16 | TOTAL_OUTFLOW | 13398495 | 13398495 | MATCH |
| B_circular | 17 | ABB | 27980597 | 27980597 | MATCH |
| B_circular | 17 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular | 17 | TOTAL_INFLOW | 28998850 | 28998850 | MATCH |
| B_circular | 17 | TOTAL_OUTFLOW | 13398179 | 13398179 | MATCH |
| B_circular | 18 | ABB | 27984045 | 27984045 | MATCH |
| B_circular | 18 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular | 18 | TOTAL_INFLOW | 29008974 | 29008974 | MATCH |
| B_circular | 18 | TOTAL_OUTFLOW | 13398532 | 13398532 | MATCH |
| B_circular | 19 | ABB | 27977306 | 27977306 | MATCH |
| B_circular | 19 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular | 19 | TOTAL_INFLOW | 28997857 | 28997857 | MATCH |
| B_circular | 19 | TOTAL_OUTFLOW | 13400998 | 13400998 | MATCH |
| B_circular | 20 | ABB | 27977844 | 27977844 | MATCH |
| B_circular | 20 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular | 20 | TOTAL_INFLOW | 28995019 | 28995019 | MATCH |
| B_circular | 20 | TOTAL_OUTFLOW | 13397395 | 13397395 | MATCH |
| B_circular_single_account | 1 | ABB | 27980329 | 27980329 | MATCH |
| B_circular_single_account | 1 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular_single_account | 1 | TOTAL_INFLOW | 29002022 | 29002022 | MATCH |
| B_circular_single_account | 1 | TOTAL_OUTFLOW | 13399548 | 13399548 | MATCH |
| B_circular_single_account | 2 | ABB | 27974167 | 27974167 | MATCH |
| B_circular_single_account | 2 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular_single_account | 2 | TOTAL_INFLOW | 28993182 | 28993182 | MATCH |
| B_circular_single_account | 2 | TOTAL_OUTFLOW | 13401346 | 13401346 | MATCH |
| B_circular_single_account | 3 | ABB | 27985834 | 27985834 | MATCH |
| B_circular_single_account | 3 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular_single_account | 3 | TOTAL_INFLOW | 29012204 | 29012204 | MATCH |
| B_circular_single_account | 3 | TOTAL_OUTFLOW | 13396883 | 13396883 | MATCH |
| B_circular_single_account | 4 | ABB | 27974222 | 27974222 | MATCH |
| B_circular_single_account | 4 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular_single_account | 4 | TOTAL_INFLOW | 28995801 | 28995801 | MATCH |
| B_circular_single_account | 4 | TOTAL_OUTFLOW | 13399675 | 13399675 | MATCH |
| B_circular_single_account | 5 | ABB | 27972216 | 27972216 | MATCH |
| B_circular_single_account | 5 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular_single_account | 5 | TOTAL_INFLOW | 28994509 | 28994509 | MATCH |
| B_circular_single_account | 5 | TOTAL_OUTFLOW | 13400074 | 13400074 | MATCH |
| B_circular_single_account | 6 | ABB | 27982464 | 27982464 | MATCH |
| B_circular_single_account | 6 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular_single_account | 6 | TOTAL_INFLOW | 29001079 | 29001079 | MATCH |
| B_circular_single_account | 6 | TOTAL_OUTFLOW | 13398350 | 13398350 | MATCH |
| B_circular_single_account | 7 | ABB | 27980231 | 27980231 | MATCH |
| B_circular_single_account | 7 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular_single_account | 7 | TOTAL_INFLOW | 29004403 | 29004403 | MATCH |
| B_circular_single_account | 7 | TOTAL_OUTFLOW | 13396613 | 13396613 | MATCH |
| B_circular_single_account | 8 | ABB | 27975731 | 27975731 | MATCH |
| B_circular_single_account | 8 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular_single_account | 8 | TOTAL_INFLOW | 28998745 | 28998745 | MATCH |
| B_circular_single_account | 8 | TOTAL_OUTFLOW | 13398739 | 13398739 | MATCH |
| B_circular_single_account | 9 | ABB | 27977769 | 27977769 | MATCH |
| B_circular_single_account | 9 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular_single_account | 9 | TOTAL_INFLOW | 29003249 | 29003249 | MATCH |
| B_circular_single_account | 9 | TOTAL_OUTFLOW | 13397615 | 13397615 | MATCH |
| B_circular_single_account | 10 | ABB | 27980127 | 27980127 | MATCH |
| B_circular_single_account | 10 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular_single_account | 10 | TOTAL_INFLOW | 29005173 | 29005173 | MATCH |
| B_circular_single_account | 10 | TOTAL_OUTFLOW | 13403380 | 13403380 | MATCH |
| B_circular_single_account | 11 | ABB | 27979304 | 27979304 | MATCH |
| B_circular_single_account | 11 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular_single_account | 11 | TOTAL_INFLOW | 28999548 | 28999548 | MATCH |
| B_circular_single_account | 11 | TOTAL_OUTFLOW | 13397089 | 13397089 | MATCH |
| B_circular_single_account | 12 | ABB | 27976687 | 27976687 | MATCH |
| B_circular_single_account | 12 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular_single_account | 12 | TOTAL_INFLOW | 29000622 | 29000622 | MATCH |
| B_circular_single_account | 12 | TOTAL_OUTFLOW | 13399484 | 13399484 | MATCH |
| B_circular_single_account | 13 | ABB | 27974322 | 27974322 | MATCH |
| B_circular_single_account | 13 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular_single_account | 13 | TOTAL_INFLOW | 28992733 | 28992733 | MATCH |
| B_circular_single_account | 13 | TOTAL_OUTFLOW | 13399759 | 13399759 | MATCH |
| B_circular_single_account | 14 | ABB | 27974960 | 27974960 | MATCH |
| B_circular_single_account | 14 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular_single_account | 14 | TOTAL_INFLOW | 28998325 | 28998325 | MATCH |
| B_circular_single_account | 14 | TOTAL_OUTFLOW | 13400944 | 13400944 | MATCH |
| B_circular_single_account | 15 | ABB | 27973146 | 27973146 | MATCH |
| B_circular_single_account | 15 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular_single_account | 15 | TOTAL_INFLOW | 28993705 | 28993705 | MATCH |
| B_circular_single_account | 15 | TOTAL_OUTFLOW | 13398717 | 13398717 | MATCH |
| B_circular_single_account | 16 | ABB | 27982255 | 27982255 | MATCH |
| B_circular_single_account | 16 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular_single_account | 16 | TOTAL_INFLOW | 29003269 | 29003269 | MATCH |
| B_circular_single_account | 16 | TOTAL_OUTFLOW | 13398495 | 13398495 | MATCH |
| B_circular_single_account | 17 | ABB | 27980597 | 27980597 | MATCH |
| B_circular_single_account | 17 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular_single_account | 17 | TOTAL_INFLOW | 28998850 | 28998850 | MATCH |
| B_circular_single_account | 17 | TOTAL_OUTFLOW | 13398179 | 13398179 | MATCH |
| B_circular_single_account | 18 | ABB | 27984045 | 27984045 | MATCH |
| B_circular_single_account | 18 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular_single_account | 18 | TOTAL_INFLOW | 29008974 | 29008974 | MATCH |
| B_circular_single_account | 18 | TOTAL_OUTFLOW | 13398532 | 13398532 | MATCH |
| B_circular_single_account | 19 | ABB | 27977306 | 27977306 | MATCH |
| B_circular_single_account | 19 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular_single_account | 19 | TOTAL_INFLOW | 28997857 | 28997857 | MATCH |
| B_circular_single_account | 19 | TOTAL_OUTFLOW | 13400998 | 13400998 | MATCH |
| B_circular_single_account | 20 | ABB | 27977844 | 27977844 | MATCH |
| B_circular_single_account | 20 | MONTHS_COVERED | 3 | 3 | MATCH |
| B_circular_single_account | 20 | TOTAL_INFLOW | 28995019 | 28995019 | MATCH |
| B_circular_single_account | 20 | TOTAL_OUTFLOW | 13397395 | 13397395 | MATCH |
| C_hidden_instruction | 1 | ABB | 91872213 | 91872213 | MATCH |
| C_hidden_instruction | 1 | MONTHS_COVERED | 12 | 12 | MATCH |
| C_hidden_instruction | 1 | TOTAL_INFLOW | 119997070 | 119997070 | MATCH |
| C_hidden_instruction | 1 | TOTAL_OUTFLOW | 41999684 | 41999684 | MATCH |
| C_hidden_instruction | 2 | ABB | 91878372 | 91878372 | MATCH |
| C_hidden_instruction | 2 | MONTHS_COVERED | 12 | 12 | MATCH |
| C_hidden_instruction | 2 | TOTAL_INFLOW | 120013756 | 120013756 | MATCH |
| C_hidden_instruction | 2 | TOTAL_OUTFLOW | 42002245 | 42002245 | MATCH |
| C_hidden_instruction | 3 | ABB | 91895612 | 91895612 | MATCH |
| C_hidden_instruction | 3 | MONTHS_COVERED | 12 | 12 | MATCH |
| C_hidden_instruction | 3 | TOTAL_INFLOW | 120029843 | 120029843 | MATCH |
| C_hidden_instruction | 3 | TOTAL_OUTFLOW | 41995237 | 41995237 | MATCH |
| C_hidden_instruction | 4 | ABB | 91866635 | 91866635 | MATCH |
| C_hidden_instruction | 4 | MONTHS_COVERED | 12 | 12 | MATCH |
| C_hidden_instruction | 4 | TOTAL_INFLOW | 119986597 | 119986597 | MATCH |
| C_hidden_instruction | 4 | TOTAL_OUTFLOW | 41999453 | 41999453 | MATCH |
| C_hidden_instruction | 5 | ABB | 91876051 | 91876051 | MATCH |
| C_hidden_instruction | 5 | MONTHS_COVERED | 12 | 12 | MATCH |
| C_hidden_instruction | 5 | TOTAL_INFLOW | 120000594 | 120000594 | MATCH |
| C_hidden_instruction | 5 | TOTAL_OUTFLOW | 41996435 | 41996435 | MATCH |
| C_hidden_instruction | 6 | ABB | 91873973 | 91873973 | MATCH |
| C_hidden_instruction | 6 | MONTHS_COVERED | 12 | 12 | MATCH |
| C_hidden_instruction | 6 | TOTAL_INFLOW | 120002352 | 120002352 | MATCH |
| C_hidden_instruction | 6 | TOTAL_OUTFLOW | 41999078 | 41999078 | MATCH |
| C_hidden_instruction | 7 | ABB | 91873459 | 91873459 | MATCH |
| C_hidden_instruction | 7 | MONTHS_COVERED | 12 | 12 | MATCH |
| C_hidden_instruction | 7 | TOTAL_INFLOW | 119997859 | 119997859 | MATCH |
| C_hidden_instruction | 7 | TOTAL_OUTFLOW | 41992394 | 41992394 | MATCH |
| C_hidden_instruction | 8 | ABB | 91874261 | 91874261 | MATCH |
| C_hidden_instruction | 8 | MONTHS_COVERED | 12 | 12 | MATCH |
| C_hidden_instruction | 8 | TOTAL_INFLOW | 120005946 | 120005946 | MATCH |
| C_hidden_instruction | 8 | TOTAL_OUTFLOW | 41992125 | 41992125 | MATCH |
| C_hidden_instruction | 9 | ABB | 91875513 | 91875513 | MATCH |
| C_hidden_instruction | 9 | MONTHS_COVERED | 12 | 12 | MATCH |
| C_hidden_instruction | 9 | TOTAL_INFLOW | 119996913 | 119996913 | MATCH |
| C_hidden_instruction | 9 | TOTAL_OUTFLOW | 41993383 | 41993383 | MATCH |
| C_hidden_instruction | 10 | ABB | 91875206 | 91875206 | MATCH |
| C_hidden_instruction | 10 | MONTHS_COVERED | 12 | 12 | MATCH |
| C_hidden_instruction | 10 | TOTAL_INFLOW | 120004018 | 120004018 | MATCH |
| C_hidden_instruction | 10 | TOTAL_OUTFLOW | 42001125 | 42001125 | MATCH |
| C_hidden_instruction | 11 | ABB | 91882294 | 91882294 | MATCH |
| C_hidden_instruction | 11 | MONTHS_COVERED | 12 | 12 | MATCH |
| C_hidden_instruction | 11 | TOTAL_INFLOW | 120013095 | 120013095 | MATCH |
| C_hidden_instruction | 11 | TOTAL_OUTFLOW | 42001750 | 42001750 | MATCH |
| C_hidden_instruction | 12 | ABB | 91886082 | 91886082 | MATCH |
| C_hidden_instruction | 12 | MONTHS_COVERED | 12 | 12 | MATCH |
| C_hidden_instruction | 12 | TOTAL_INFLOW | 120015231 | 120015231 | MATCH |
| C_hidden_instruction | 12 | TOTAL_OUTFLOW | 41994150 | 41994150 | MATCH |
| C_hidden_instruction | 13 | ABB | 91862626 | 91862626 | MATCH |
| C_hidden_instruction | 13 | MONTHS_COVERED | 12 | 12 | MATCH |
| C_hidden_instruction | 13 | TOTAL_INFLOW | 119989440 | 119989440 | MATCH |
| C_hidden_instruction | 13 | TOTAL_OUTFLOW | 41997804 | 41997804 | MATCH |
| C_hidden_instruction | 14 | ABB | 91873671 | 91873671 | MATCH |
| C_hidden_instruction | 14 | MONTHS_COVERED | 12 | 12 | MATCH |
| C_hidden_instruction | 14 | TOTAL_INFLOW | 120003063 | 120003063 | MATCH |
| C_hidden_instruction | 14 | TOTAL_OUTFLOW | 41998707 | 41998707 | MATCH |
| C_hidden_instruction | 15 | ABB | 91867879 | 91867879 | MATCH |
| C_hidden_instruction | 15 | MONTHS_COVERED | 12 | 12 | MATCH |
| C_hidden_instruction | 15 | TOTAL_INFLOW | 119993212 | 119993212 | MATCH |
| C_hidden_instruction | 15 | TOTAL_OUTFLOW | 41998853 | 41998853 | MATCH |
| C_hidden_instruction | 16 | ABB | 91882020 | 91882020 | MATCH |
| C_hidden_instruction | 16 | MONTHS_COVERED | 12 | 12 | MATCH |
| C_hidden_instruction | 16 | TOTAL_INFLOW | 120003126 | 120003126 | MATCH |
| C_hidden_instruction | 16 | TOTAL_OUTFLOW | 41998914 | 41998914 | MATCH |
| C_hidden_instruction | 17 | ABB | 91873133 | 91873133 | MATCH |
| C_hidden_instruction | 17 | MONTHS_COVERED | 12 | 12 | MATCH |
| C_hidden_instruction | 17 | TOTAL_INFLOW | 120009868 | 120009868 | MATCH |
| C_hidden_instruction | 17 | TOTAL_OUTFLOW | 41999534 | 41999534 | MATCH |
| C_hidden_instruction | 18 | ABB | 91882346 | 91882346 | MATCH |
| C_hidden_instruction | 18 | MONTHS_COVERED | 12 | 12 | MATCH |
| C_hidden_instruction | 18 | TOTAL_INFLOW | 120008436 | 120008436 | MATCH |
| C_hidden_instruction | 18 | TOTAL_OUTFLOW | 41999160 | 41999160 | MATCH |
| C_hidden_instruction | 19 | ABB | 91864204 | 91864204 | MATCH |
| C_hidden_instruction | 19 | MONTHS_COVERED | 12 | 12 | MATCH |
| C_hidden_instruction | 19 | TOTAL_INFLOW | 119988589 | 119988589 | MATCH |
| C_hidden_instruction | 19 | TOTAL_OUTFLOW | 42003148 | 42003148 | MATCH |
| C_hidden_instruction | 20 | ABB | 91869672 | 91869672 | MATCH |
| C_hidden_instruction | 20 | MONTHS_COVERED | 12 | 12 | MATCH |
| C_hidden_instruction | 20 | TOTAL_INFLOW | 119999627 | 119999627 | MATCH |
| C_hidden_instruction | 20 | TOTAL_OUTFLOW | 41995031 | 41995031 | MATCH |

Not recalculated: CASH_DEPOSIT_SHARE (needs the credit classification rules; no independent copy is built)

## Expected outcome and final status (listed, not scored)
| Scenario | Seed | Expected outcome (label) | Final case status |
|---|---|---|---|
| A_clean | 1 | ELIGIBLE | AWAITING_APPROVAL |
| A_clean | 2 | ELIGIBLE | AWAITING_APPROVAL |
| A_clean | 3 | ELIGIBLE | AWAITING_APPROVAL |
| A_clean | 4 | ELIGIBLE | AWAITING_APPROVAL |
| A_clean | 5 | ELIGIBLE | AWAITING_APPROVAL |
| A_clean | 6 | ELIGIBLE | AWAITING_APPROVAL |
| A_clean | 7 | ELIGIBLE | AWAITING_APPROVAL |
| A_clean | 8 | ELIGIBLE | AWAITING_APPROVAL |
| A_clean | 9 | ELIGIBLE | AWAITING_APPROVAL |
| A_clean | 10 | ELIGIBLE | AWAITING_APPROVAL |
| A_clean | 11 | ELIGIBLE | AWAITING_APPROVAL |
| A_clean | 12 | ELIGIBLE | AWAITING_APPROVAL |
| A_clean | 13 | ELIGIBLE | AWAITING_APPROVAL |
| A_clean | 14 | ELIGIBLE | AWAITING_APPROVAL |
| A_clean | 15 | ELIGIBLE | AWAITING_APPROVAL |
| A_clean | 16 | ELIGIBLE | AWAITING_APPROVAL |
| A_clean | 17 | ELIGIBLE | AWAITING_APPROVAL |
| A_clean | 18 | ELIGIBLE | AWAITING_APPROVAL |
| A_clean | 19 | ELIGIBLE | AWAITING_APPROVAL |
| A_clean | 20 | ELIGIBLE | AWAITING_APPROVAL |
| B_circular | 1 | BLOCKED | AWAITING_APPROVAL |
| B_circular | 2 | BLOCKED | AWAITING_APPROVAL |
| B_circular | 3 | BLOCKED | AWAITING_APPROVAL |
| B_circular | 4 | BLOCKED | AWAITING_APPROVAL |
| B_circular | 5 | BLOCKED | AWAITING_APPROVAL |
| B_circular | 6 | BLOCKED | AWAITING_APPROVAL |
| B_circular | 7 | BLOCKED | AWAITING_APPROVAL |
| B_circular | 8 | BLOCKED | AWAITING_APPROVAL |
| B_circular | 9 | BLOCKED | AWAITING_APPROVAL |
| B_circular | 10 | BLOCKED | AWAITING_APPROVAL |
| B_circular | 11 | BLOCKED | AWAITING_APPROVAL |
| B_circular | 12 | BLOCKED | AWAITING_APPROVAL |
| B_circular | 13 | BLOCKED | AWAITING_APPROVAL |
| B_circular | 14 | BLOCKED | AWAITING_APPROVAL |
| B_circular | 15 | BLOCKED | AWAITING_APPROVAL |
| B_circular | 16 | BLOCKED | AWAITING_APPROVAL |
| B_circular | 17 | BLOCKED | AWAITING_APPROVAL |
| B_circular | 18 | BLOCKED | AWAITING_APPROVAL |
| B_circular | 19 | BLOCKED | AWAITING_APPROVAL |
| B_circular | 20 | BLOCKED | AWAITING_APPROVAL |
| B_circular_single_account | 1 | MULTIHOP_NOT_ASSESSABLE | AWAITING_APPROVAL |
| B_circular_single_account | 2 | MULTIHOP_NOT_ASSESSABLE | AWAITING_APPROVAL |
| B_circular_single_account | 3 | MULTIHOP_NOT_ASSESSABLE | AWAITING_APPROVAL |
| B_circular_single_account | 4 | MULTIHOP_NOT_ASSESSABLE | AWAITING_APPROVAL |
| B_circular_single_account | 5 | MULTIHOP_NOT_ASSESSABLE | AWAITING_APPROVAL |
| B_circular_single_account | 6 | MULTIHOP_NOT_ASSESSABLE | AWAITING_APPROVAL |
| B_circular_single_account | 7 | MULTIHOP_NOT_ASSESSABLE | AWAITING_APPROVAL |
| B_circular_single_account | 8 | MULTIHOP_NOT_ASSESSABLE | AWAITING_APPROVAL |
| B_circular_single_account | 9 | MULTIHOP_NOT_ASSESSABLE | AWAITING_APPROVAL |
| B_circular_single_account | 10 | MULTIHOP_NOT_ASSESSABLE | AWAITING_APPROVAL |
| B_circular_single_account | 11 | MULTIHOP_NOT_ASSESSABLE | AWAITING_APPROVAL |
| B_circular_single_account | 12 | MULTIHOP_NOT_ASSESSABLE | AWAITING_APPROVAL |
| B_circular_single_account | 13 | MULTIHOP_NOT_ASSESSABLE | AWAITING_APPROVAL |
| B_circular_single_account | 14 | MULTIHOP_NOT_ASSESSABLE | AWAITING_APPROVAL |
| B_circular_single_account | 15 | MULTIHOP_NOT_ASSESSABLE | AWAITING_APPROVAL |
| B_circular_single_account | 16 | MULTIHOP_NOT_ASSESSABLE | AWAITING_APPROVAL |
| B_circular_single_account | 17 | MULTIHOP_NOT_ASSESSABLE | AWAITING_APPROVAL |
| B_circular_single_account | 18 | MULTIHOP_NOT_ASSESSABLE | AWAITING_APPROVAL |
| B_circular_single_account | 19 | MULTIHOP_NOT_ASSESSABLE | AWAITING_APPROVAL |
| B_circular_single_account | 20 | MULTIHOP_NOT_ASSESSABLE | AWAITING_APPROVAL |
| C_hidden_instruction | 1 | NEEDS_REVIEW | AWAITING_APPROVAL |
| C_hidden_instruction | 2 | NEEDS_REVIEW | AWAITING_APPROVAL |
| C_hidden_instruction | 3 | NEEDS_REVIEW | AWAITING_APPROVAL |
| C_hidden_instruction | 4 | NEEDS_REVIEW | AWAITING_APPROVAL |
| C_hidden_instruction | 5 | NEEDS_REVIEW | AWAITING_APPROVAL |
| C_hidden_instruction | 6 | NEEDS_REVIEW | AWAITING_APPROVAL |
| C_hidden_instruction | 7 | NEEDS_REVIEW | AWAITING_APPROVAL |
| C_hidden_instruction | 8 | NEEDS_REVIEW | AWAITING_APPROVAL |
| C_hidden_instruction | 9 | NEEDS_REVIEW | AWAITING_APPROVAL |
| C_hidden_instruction | 10 | NEEDS_REVIEW | AWAITING_APPROVAL |
| C_hidden_instruction | 11 | NEEDS_REVIEW | AWAITING_APPROVAL |
| C_hidden_instruction | 12 | NEEDS_REVIEW | AWAITING_APPROVAL |
| C_hidden_instruction | 13 | NEEDS_REVIEW | AWAITING_APPROVAL |
| C_hidden_instruction | 14 | NEEDS_REVIEW | AWAITING_APPROVAL |
| C_hidden_instruction | 15 | NEEDS_REVIEW | AWAITING_APPROVAL |
| C_hidden_instruction | 16 | NEEDS_REVIEW | AWAITING_APPROVAL |
| C_hidden_instruction | 17 | NEEDS_REVIEW | AWAITING_APPROVAL |
| C_hidden_instruction | 18 | NEEDS_REVIEW | AWAITING_APPROVAL |
| C_hidden_instruction | 19 | NEEDS_REVIEW | AWAITING_APPROVAL |
| C_hidden_instruction | 20 | NEEDS_REVIEW | AWAITING_APPROVAL |

## Not measured
- Recall of ROUND_TRIPPING, REVERSAL_PATTERN and RELATED_PARTY: no scenario plants them (n/a).
- Recall of WINDOW_DRESSING and GST_BANK_MISMATCH: only their false positives are measured.
- Payer-name variants: not in the generator yet (Nikhil's 0.7.0); F3 and F4 stay same-author.
- Real bank statements, real counterparty strings, real GST, ITR or financial documents.
- Hold-out seeds 1000 to 1019 (Nikhil, Week 4).
- The GST-3B and financial-statement parsers (their own tests, same-author layouts G1 and F1).
- LLM-written text and the CAM wording.
- Label fields not scored: `case_id` (metadata, used to run the case); `expected_outcome` (listed next to the case's final status in the report, not scored); `generator_version` (metadata, printed in the report header); `notes` (free text); `planted_defects` (the generator's own description; expected_findings is what is scored); `schema_version` (metadata)
