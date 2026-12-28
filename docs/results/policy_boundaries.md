# Policy rules at their edges

Made by `tests/policy/test_boundaries.py` from `config/policy/lending_policy_v1.yaml` (15 rules). The table is checked by a test, so it cannot be out of date. Run `python -m tests.policy.test_boundaries` to write it again.

How to read it: a limit written LTE or GTE passes at the limit itself. Ratios are exact decimals: 1.2499999 and even a hair under 1.25 are below 1.25, nothing is rounded. A HARD rule that fails or cannot be judged stops approval. A SOFT rule never does.

| Rule | Kind | Fact | The rule says | Case | Value | Result | Stops approval |
|---|---|---|---|---|---|---|---|
| POL-AMT-001 | HARD | PROPOSED_AMOUNT | LTE 500000000 | just below | 499999999 | PASS | no |
| POL-AMT-001 | HARD | PROPOSED_AMOUNT | LTE 500000000 | at the limit | 500000000 | PASS | no |
| POL-AMT-001 | HARD | PROPOSED_AMOUNT | LTE 500000000 | just above | 500000001 | FAIL | yes |
| POL-AMT-001 | HARD | PROPOSED_AMOUNT | LTE 500000000 | missing | no value | UNKNOWN | yes |
| POL-AMT-001 | HARD | PROPOSED_AMOUNT | LTE 500000000 | wrong type (every one tried gives the same) | true | UNKNOWN | yes |
| POL-BNC-001 | HARD | BOUNCE_COUNT | LTE 3 | just below | 2 | PASS | no |
| POL-BNC-001 | HARD | BOUNCE_COUNT | LTE 3 | at the limit | 3 | PASS | no |
| POL-BNC-001 | HARD | BOUNCE_COUNT | LTE 3 | just above | 4 | FAIL | yes |
| POL-BNC-001 | HARD | BOUNCE_COUNT | LTE 3 | missing | no value | UNKNOWN | yes |
| POL-BNC-001 | HARD | BOUNCE_COUNT | LTE 3 | wrong type (every one tried gives the same) | true | UNKNOWN | yes |
| POL-BUR-001 | SOFT | BUREAU_SCORE | GTE 650 | just below | 649 | FAIL | no |
| POL-BUR-001 | SOFT | BUREAU_SCORE | GTE 650 | at the limit | 650 | PASS | no |
| POL-BUR-001 | SOFT | BUREAU_SCORE | GTE 650 | just above | 651 | PASS | no |
| POL-BUR-001 | SOFT | BUREAU_SCORE | GTE 650 | missing | no value | UNKNOWN | no |
| POL-BUR-001 | SOFT | BUREAU_SCORE | GTE 650 | wrong type (every one tried gives the same) | true | UNKNOWN | no |
| POL-BUR-002 | SOFT | BUREAU_AGE_DAYS | LTE 90 | just below | 89 | PASS | no |
| POL-BUR-002 | SOFT | BUREAU_AGE_DAYS | LTE 90 | at the limit | 90 | PASS | no |
| POL-BUR-002 | SOFT | BUREAU_AGE_DAYS | LTE 90 | just above | 91 | FAIL | no |
| POL-BUR-002 | SOFT | BUREAU_AGE_DAYS | LTE 90 | missing | no value | UNKNOWN | no |
| POL-BUR-002 | SOFT | BUREAU_AGE_DAYS | LTE 90 | wrong type (every one tried gives the same) | true | UNKNOWN | no |
| POL-CON-001 | SOFT | INFLOW_CONCENTRATION | LTE 0.5 | just below | 0.4999999 | PASS | no |
| POL-CON-001 | SOFT | INFLOW_CONCENTRATION | LTE 0.5 | at the limit | 0.5 | PASS | no |
| POL-CON-001 | SOFT | INFLOW_CONCENTRATION | LTE 0.5 | just above | 0.5000001 | FAIL | no |
| POL-CON-001 | SOFT | INFLOW_CONCENTRATION | LTE 0.5 | a hair below | 0.499999999999999999999999999999 | PASS | no |
| POL-CON-001 | SOFT | INFLOW_CONCENTRATION | LTE 0.5 | a hair above | 0.500000000000000000000000000001 | FAIL | no |
| POL-CON-001 | SOFT | INFLOW_CONCENTRATION | LTE 0.5 | written with trailing zeros | 0.50000 | PASS | no |
| POL-CON-001 | SOFT | INFLOW_CONCENTRATION | LTE 0.5 | missing | no value | UNKNOWN | no |
| POL-CON-001 | SOFT | INFLOW_CONCENTRATION | LTE 0.5 | wrong type (every one tried gives the same) | 0.5 | UNKNOWN | no |
| POL-CSH-001 | SOFT | CASH_DEPOSIT_SHARE | LTE 0.4 | just below | 0.3999999 | PASS | no |
| POL-CSH-001 | SOFT | CASH_DEPOSIT_SHARE | LTE 0.4 | at the limit | 0.4 | PASS | no |
| POL-CSH-001 | SOFT | CASH_DEPOSIT_SHARE | LTE 0.4 | just above | 0.4000001 | FAIL | no |
| POL-CSH-001 | SOFT | CASH_DEPOSIT_SHARE | LTE 0.4 | a hair below | 0.399999999999999999999999999999 | PASS | no |
| POL-CSH-001 | SOFT | CASH_DEPOSIT_SHARE | LTE 0.4 | a hair above | 0.400000000000000000000000000001 | FAIL | no |
| POL-CSH-001 | SOFT | CASH_DEPOSIT_SHARE | LTE 0.4 | written with trailing zeros | 0.40000 | PASS | no |
| POL-CSH-001 | SOFT | CASH_DEPOSIT_SHARE | LTE 0.4 | missing | no value | UNKNOWN | no |
| POL-CSH-001 | SOFT | CASH_DEPOSIT_SHARE | LTE 0.4 | wrong type (every one tried gives the same) | 0.5 | UNKNOWN | no |
| POL-DSCR-001 | HARD | DSCR_PROFORMA | GTE 1.25 | just below | 1.2499999 | FAIL | yes |
| POL-DSCR-001 | HARD | DSCR_PROFORMA | GTE 1.25 | at the limit | 1.25 | PASS | no |
| POL-DSCR-001 | HARD | DSCR_PROFORMA | GTE 1.25 | just above | 1.2500001 | PASS | no |
| POL-DSCR-001 | HARD | DSCR_PROFORMA | GTE 1.25 | a hair below | 1.249999999999999999999999999999 | FAIL | yes |
| POL-DSCR-001 | HARD | DSCR_PROFORMA | GTE 1.25 | a hair above | 1.250000000000000000000000000001 | PASS | no |
| POL-DSCR-001 | HARD | DSCR_PROFORMA | GTE 1.25 | written with trailing zeros | 1.25000 | PASS | no |
| POL-DSCR-001 | HARD | DSCR_PROFORMA | GTE 1.25 | missing | no value | UNKNOWN | yes |
| POL-DSCR-001 | HARD | DSCR_PROFORMA | GTE 1.25 | wrong type (every one tried gives the same) | 0.5 | UNKNOWN | yes |
| POL-FRD-001 | HARD | FRAUD_CRITICAL_COUNT | EQ 0 | at the limit | 0 | PASS | no |
| POL-FRD-001 | HARD | FRAUD_CRITICAL_COUNT | EQ 0 | just above | 1 | FAIL | yes |
| POL-FRD-001 | HARD | FRAUD_CRITICAL_COUNT | EQ 0 | missing | no value | UNKNOWN | yes |
| POL-FRD-001 | HARD | FRAUD_CRITICAL_COUNT | EQ 0 | wrong type (every one tried gives the same) | true | UNKNOWN | yes |
| POL-KYC-001 | HARD | KYC_MATCH | IS_TRUE | true | true | PASS | no |
| POL-KYC-001 | HARD | KYC_MATCH | IS_TRUE | false | false | FAIL | yes |
| POL-KYC-001 | HARD | KYC_MATCH | IS_TRUE | missing | no value | UNKNOWN | yes |
| POL-KYC-001 | HARD | KYC_MATCH | IS_TRUE | wrong type (every one tried gives the same) | 1 | UNKNOWN | yes |
| POL-REC-001 | SOFT | GST_BANK_MISMATCH_MEDIUM_PLUS | IS_FALSE | true | true | FAIL | no |
| POL-REC-001 | SOFT | GST_BANK_MISMATCH_MEDIUM_PLUS | IS_FALSE | false | false | PASS | no |
| POL-REC-001 | SOFT | GST_BANK_MISMATCH_MEDIUM_PLUS | IS_FALSE | missing | no value | UNKNOWN | no |
| POL-REC-001 | SOFT | GST_BANK_MISMATCH_MEDIUM_PLUS | IS_FALSE | wrong type (every one tried gives the same) | 1 | UNKNOWN | no |
| POL-RSK-001 | HARD | RISK_GRADE_AVAILABLE | IS_TRUE | true | true | PASS | no |
| POL-RSK-001 | HARD | RISK_GRADE_AVAILABLE | IS_TRUE | false | false | FAIL | yes |
| POL-RSK-001 | HARD | RISK_GRADE_AVAILABLE | IS_TRUE | missing | no value | UNKNOWN | yes |
| POL-RSK-001 | HARD | RISK_GRADE_AVAILABLE | IS_TRUE | wrong type (every one tried gives the same) | 1 | UNKNOWN | yes |
| POL-SEC-001 | HARD | SECTOR_CODE | NOT_IN [ARMS, CRYPTO, GAMBLING, SPECULATIVE_TRADING] | listed | 'ARMS' | FAIL | yes |
| POL-SEC-001 | HARD | SECTOR_CODE | NOT_IN [ARMS, CRYPTO, GAMBLING, SPECULATIVE_TRADING] | not listed | 'NOT_ON_THE_LIST' | PASS | no |
| POL-SEC-001 | HARD | SECTOR_CODE | NOT_IN [ARMS, CRYPTO, GAMBLING, SPECULATIVE_TRADING] | missing | no value | UNKNOWN | yes |
| POL-SEC-001 | HARD | SECTOR_CODE | NOT_IN [ARMS, CRYPTO, GAMBLING, SPECULATIVE_TRADING] | wrong type (every one tried gives the same) | 'arms' | UNKNOWN | yes |
| POL-TEN-001 | HARD | PROPOSED_TENURE_MONTHS | LTE 60 | just below | 59 | PASS | no |
| POL-TEN-001 | HARD | PROPOSED_TENURE_MONTHS | LTE 60 | at the limit | 60 | PASS | no |
| POL-TEN-001 | HARD | PROPOSED_TENURE_MONTHS | LTE 60 | just above | 61 | FAIL | yes |
| POL-TEN-001 | HARD | PROPOSED_TENURE_MONTHS | LTE 60 | missing | no value | UNKNOWN | yes |
| POL-TEN-001 | HARD | PROPOSED_TENURE_MONTHS | LTE 60 | wrong type (every one tried gives the same) | true | UNKNOWN | yes |
| POL-UDY-001 | HARD | UDYAM_VALID | IS_TRUE | true | true | PASS | no |
| POL-UDY-001 | HARD | UDYAM_VALID | IS_TRUE | false | false | FAIL | yes |
| POL-UDY-001 | HARD | UDYAM_VALID | IS_TRUE | missing | no value | UNKNOWN | yes |
| POL-UDY-001 | HARD | UDYAM_VALID | IS_TRUE | wrong type (every one tried gives the same) | 1 | UNKNOWN | yes |
| POL-VIN-001 | HARD | BUSINESS_AGE_MONTHS | GTE 24 | just below | 23 | FAIL | yes |
| POL-VIN-001 | HARD | BUSINESS_AGE_MONTHS | GTE 24 | at the limit | 24 | PASS | no |
| POL-VIN-001 | HARD | BUSINESS_AGE_MONTHS | GTE 24 | just above | 25 | PASS | no |
| POL-VIN-001 | HARD | BUSINESS_AGE_MONTHS | GTE 24 | missing | no value | UNKNOWN | yes |
| POL-VIN-001 | HARD | BUSINESS_AGE_MONTHS | GTE 24 | wrong type (every one tried gives the same) | true | UNKNOWN | yes |
