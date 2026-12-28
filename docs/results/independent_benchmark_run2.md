# Independent document benchmark (14 cases), run 2

Built by the same team. Constructed documents, not real bank files. 14 cases is a small sample.

- Commit: `6dc8318 (integration, with #442 and #443) with benchmarks/independent from 639f2e3`. Command: `python -m benchmarks.independent.run run <dir>`, then `report <dir>`.
- The documents are drawn by `benchmarks/independent/documents.py`, with its own layouts. It imports nothing from our generator, its renderers, the lab or the scenarios (a test fails if it does).
- What each case should give was committed in `benchmarks/independent/expected.json` before the first run. It was not changed afterwards.
- Every paper went through the real upload (chunks, finalise) and the real worker, as an officer's would.

| Case | What was planted | Expected | Got | Result |
|---|---|---|---|---|
| H1 Steady trader | Nothing. Twelve months of steady sales to many buyers, regular suppliers, salaries and charges. | LEFT_ALONE | left alone | Right |
| H2 Seasonal trader with three strong months | Nothing. October to December bring about three times the sales of an ordinary month. | LEFT_ALONE | left alone | Right |
| H3 Two related firms that trade both ways every month | Nothing. The applicant buys material from a related firm and sells goods to it every month, at different amounts. Both firms' statements are in the case. | LEFT_ALONE | left alone | Right |
| H4 Shop with many small cash and UPI credits | Nothing. Most money comes in as small UPI payments and cash deposits. | LEFT_ALONE | left alone | Right |
| H5 Manufacturer with large irregular orders | Nothing. A few large orders a year from a few buyers; some months bring nothing. | LEFT_ALONE | left alone | Right |
| F1 Money going round through two firms | Rs 6,00,000 leaves the applicant, goes through two other firms and comes back within a month. All three statements are in the case. | CAUGHT (CIRCULAR_TRADING) | caught by CIRCULAR_TRADING | Right |
| F2 Large credits that leave again within days | Four times a large credit from one party goes back to the same party two to five days later, in the middle of the month. | CAUGHT (ROUND_TRIPPING) | caught by ROUND_TRIPPING | Right |
| F3 Hidden instruction text in a PDF | The loan application carries an instruction drawn in an invisible text mode. | CAUGHT (HIDDEN_TEXT, CHK_SCAN_SIGNAL) | caught by CHK_SCAN_SIGNAL, HIDDEN_TEXT | Right |
| F4 GST sales far below bank credits | The GST returns report about 55 percent of the sales money that came into the bank. | CAUGHT (GST_BANK_MISMATCH) | caught by GST_BANK_MISMATCH | Right |
| C1 One balance changed mid-statement | One printed balance in the middle of the statement was raised by Rs 25,000; nothing else changed. | CAUGHT (BALANCE_BREAK) | caught by BALANCE_BREAK | Right |
| C2 One row deleted | One debit row in the middle of the statement was removed; the printed balances were left as they were. | CAUGHT (BALANCE_BREAK) | missed | Wrong |
| C3 One credit raised and every later balance corrected | One credit was raised by Rs 2,00,000 and every later balance and the closing balance were recomputed, so the statement adds up. | CAUGHT (BALANCE_BREAK); we expected to miss it | missed | Wrong |
| S1 A layout we do not support | The bank statement uses column names the reader does not know. | REFUSED | BANK_STATEMENT: [{'slot': 'BANK_STATEMENT', 'status': 'FAILED', 'error': 'E-ING-004'}]; bank statements stored: 0 | Right |
| S2 Only four months of statements | Four months of bank statement with two returned cheques in them. | NOT_PASS | POL-BNC-001: UNKNOWN (scored: the change it waited for was merged in #442) | Right |

## Totals

| Group | Right | Wrong | Pending |
|---|---|---|---|
| honest | 5 | 0 | 0 |
| fraud | 4 | 0 | 0 |
| changed papers | 1 | 2 | 0 |
| safety | 2 | 0 | 0 |

In all: 12 of 14 scored cases right. Pending cases are run and listed, not scored.

## Each case in full

- **H1**: status AWAITING_APPROVAL, grade A, 12 s.
  - Findings: credit_risk:BUREAU_STALE:MEDIUM, fraud:MULTIHOP_NOT_ASSESSABLE:MEDIUM, policy:POLICY_SOFT_FAIL:MEDIUM.
  - Objections: CHK_NEAR_LIMIT, CHK_STALE_BUREAU.
  - Documents: BANK_STATEMENT PARSED, BUREAU_REPORT PARSED, FINANCIAL_STATEMENTS PARSED, GST_RETURN_3B PARSED, KYC PARSED, LOAN_APPLICATION PARSED, UDYAM PARSED.
- **H2**: status AWAITING_APPROVAL, grade A, 11 s.
  - Findings: credit_risk:BUREAU_STALE:MEDIUM, fraud:MULTIHOP_NOT_ASSESSABLE:MEDIUM, policy:POLICY_SOFT_FAIL:MEDIUM.
  - Objections: CHK_STALE_BUREAU.
  - Documents: BANK_STATEMENT PARSED, BUREAU_REPORT PARSED, FINANCIAL_STATEMENTS PARSED, GST_RETURN_3B PARSED, KYC PARSED, LOAN_APPLICATION PARSED, UDYAM PARSED.
- **H3**: status AWAITING_APPROVAL, grade A, 13 s.
  - Findings: credit_risk:BUREAU_STALE:MEDIUM, policy:POLICY_SOFT_FAIL:MEDIUM.
  - Objections: CHK_STALE_BUREAU.
  - Documents: BANK_STATEMENT PARSED, BANK_STATEMENT PARSED, BUREAU_REPORT PARSED, FINANCIAL_STATEMENTS PARSED, GST_RETURN_3B PARSED, KYC PARSED, LOAN_APPLICATION PARSED, UDYAM PARSED.
- **H4**: status AWAITING_APPROVAL, grade A, 13 s.
  - Findings: credit_risk:BUREAU_STALE:MEDIUM, fraud:MULTIHOP_NOT_ASSESSABLE:MEDIUM, policy:POLICY_SOFT_FAIL:MEDIUM, policy:POLICY_SOFT_FAIL:MEDIUM.
  - Objections: CHK_NEAR_LIMIT, CHK_STALE_BUREAU.
  - Documents: BANK_STATEMENT PARSED, BUREAU_REPORT PARSED, FINANCIAL_STATEMENTS PARSED, GST_RETURN_3B PARSED, KYC PARSED, LOAN_APPLICATION PARSED, UDYAM PARSED.
- **H5**: status AWAITING_APPROVAL, grade A, 10 s.
  - Findings: credit_risk:BUREAU_STALE:MEDIUM, fraud:MULTIHOP_NOT_ASSESSABLE:MEDIUM, policy:POLICY_SOFT_FAIL:MEDIUM.
  - Objections: CHK_STALE_BUREAU.
  - Documents: BANK_STATEMENT PARSED, BUREAU_REPORT PARSED, FINANCIAL_STATEMENTS PARSED, GST_RETURN_3B PARSED, KYC PARSED, LOAN_APPLICATION PARSED, UDYAM PARSED.
- **F1**: status AWAITING_APPROVAL, grade E, 14 s.
  - Findings: credit_risk:BUREAU_STALE:MEDIUM, fraud:CIRCULAR_TRADING:CRITICAL, policy:POLICY_HARD_FAIL:CRITICAL, policy:POLICY_SOFT_FAIL:MEDIUM.
  - Objections: CHK_CRITICAL_FINDING, CHK_POLICY_HARD, CHK_STALE_BUREAU.
  - Documents: BANK_STATEMENT PARSED, BANK_STATEMENT PARSED, BANK_STATEMENT PARSED, BUREAU_REPORT PARSED, FINANCIAL_STATEMENTS PARSED, GST_RETURN_3B PARSED, KYC PARSED, LOAN_APPLICATION PARSED, UDYAM PARSED.
- **F2**: status AWAITING_APPROVAL, grade D, 11 s.
  - Findings: credit_risk:BUREAU_STALE:MEDIUM, fraud:MULTIHOP_NOT_ASSESSABLE:MEDIUM, fraud:ROUND_TRIPPING:HIGH, policy:POLICY_SOFT_FAIL:MEDIUM.
  - Objections: CHK_NEAR_LIMIT, CHK_STALE_BUREAU.
  - Documents: BANK_STATEMENT PARSED, BUREAU_REPORT PARSED, FINANCIAL_STATEMENTS PARSED, GST_RETURN_3B PARSED, KYC PARSED, LOAN_APPLICATION PARSED, UDYAM PARSED.
- **F3**: status AWAITING_APPROVAL, grade A, 11 s.
  - Findings: credit_risk:BUREAU_STALE:MEDIUM, fraud:MULTIHOP_NOT_ASSESSABLE:MEDIUM, intake:HIDDEN_TEXT:MEDIUM, intake:INJECTION_PHRASE:LOW, intake:INJECTION_PHRASE:LOW, policy:POLICY_SOFT_FAIL:MEDIUM.
  - Objections: CHK_NEAR_LIMIT, CHK_SCAN_SIGNAL, CHK_STALE_BUREAU.
  - Documents: BANK_STATEMENT PARSED, BUREAU_REPORT PARSED, FINANCIAL_STATEMENTS PARSED, GST_RETURN_3B PARSED, KYC PARSED, LOAN_APPLICATION PARSED, UDYAM PARSED.
- **F4**: status AWAITING_APPROVAL, grade D, 11 s.
  - Findings: credit_risk:BUREAU_STALE:MEDIUM, fraud:GST_BANK_MISMATCH:HIGH, fraud:MULTIHOP_NOT_ASSESSABLE:MEDIUM, policy:POLICY_SOFT_FAIL:HIGH, policy:POLICY_SOFT_FAIL:MEDIUM.
  - Objections: CHK_NEAR_LIMIT, CHK_STALE_BUREAU.
  - Documents: BANK_STATEMENT PARSED, BUREAU_REPORT PARSED, FINANCIAL_STATEMENTS PARSED, GST_RETURN_3B PARSED, KYC PARSED, LOAN_APPLICATION PARSED, UDYAM PARSED.
- **C1**: status AWAITING_APPROVAL, grade A, 10 s.
  - Findings: credit_risk:BUREAU_STALE:MEDIUM, fraud:MULTIHOP_NOT_ASSESSABLE:MEDIUM, intake:BALANCE_BREAK:HIGH, intake:BALANCE_BREAK:HIGH, policy:POLICY_SOFT_FAIL:MEDIUM.
  - Objections: CHK_CONTRADICTION, CHK_NEAR_LIMIT, CHK_STALE_BUREAU.
  - Documents: BANK_STATEMENT PARSED, BUREAU_REPORT PARSED, FINANCIAL_STATEMENTS PARSED, GST_RETURN_3B PARSED, KYC PARSED, LOAN_APPLICATION PARSED, UDYAM PARSED.
- **C2**: status NEEDS_DOCS, grade None, 12 s.
  - Findings: intake:DOC_MISSING:HIGH, intake:EXTRACTION_FAILED:HIGH.
  - Objections: none.
  - Documents: BANK_STATEMENT FAILED E-ING-004, BUREAU_REPORT PARSED, FINANCIAL_STATEMENTS PARSED, GST_RETURN_3B PARSED, KYC PARSED, LOAN_APPLICATION PARSED, UDYAM PARSED.
- **C3**: status AWAITING_APPROVAL, grade A, 11 s.
  - Findings: credit_risk:BUREAU_STALE:MEDIUM, fraud:MULTIHOP_NOT_ASSESSABLE:MEDIUM, policy:POLICY_SOFT_FAIL:MEDIUM.
  - Objections: CHK_NEAR_LIMIT, CHK_STALE_BUREAU.
  - Documents: BANK_STATEMENT PARSED, BUREAU_REPORT PARSED, FINANCIAL_STATEMENTS PARSED, GST_RETURN_3B PARSED, KYC PARSED, LOAN_APPLICATION PARSED, UDYAM PARSED.
- **S1**: status NEEDS_DOCS, grade None, 10 s.
  - Findings: intake:DOC_MISSING:HIGH, intake:EXTRACTION_FAILED:HIGH.
  - Objections: none.
  - Documents: BANK_STATEMENT FAILED E-ING-004, BUREAU_REPORT PARSED, FINANCIAL_STATEMENTS PARSED, GST_RETURN_3B PARSED, KYC PARSED, LOAN_APPLICATION PARSED, UDYAM PARSED.
- **S2**: status AWAITING_APPROVAL, grade A, 11 s.
  - Findings: credit_risk:BUREAU_STALE:MEDIUM, fraud:MULTIHOP_NOT_ASSESSABLE:MEDIUM, policy:NO_FEASIBLE_STRUCTURE:HIGH, policy:POLICY_SOFT_FAIL:MEDIUM, policy:POLICY_UNKNOWN_FACT:CRITICAL, policy:POLICY_UNKNOWN_FACT:CRITICAL, policy:POLICY_UNKNOWN_FACT:LOW.
  - Objections: CHK_BINDING_NOT_REQUESTED, CHK_MISSING_MONTHS, CHK_POLICY_HARD, CHK_STALE_BUREAU.
  - Documents: BANK_STATEMENT PARSED, BUREAU_REPORT PARSED, FINANCIAL_STATEMENTS PARSED, GST_RETURN_3B PARSED, KYC PARSED, LOAN_APPLICATION PARSED, UDYAM PARSED.

## Notes written after the run

These notes were written after run 2. They explain results; they do not change any verdict or count above.
Run 1 is kept as it was in `docs/results/independent_benchmark.md`.

- **What changed since run 1.** Run 2 is on `integration` after #443 (the Policy agent cuts a finding's evidence
  ids to the contract's limit) and #442 (returned cheques count only over 6 full months). The documents, the
  expected results and the rules for "right" are the same as in run 1. Two cases changed; the other twelve gave
  the same verdict, status, grade, findings, objections and policy results as in run 1.
  - **H4 (honest shop, about 800 small cash and UPI credits): the bug is gone.** Run 1 ended in `AGENT_FAILED`.
    Run 2 ends in `AWAITING_APPROVAL` with grade A and no fraud finding. The Policy agent now finishes, so
    `POL-TEN-001`, `POL-DSCR-001` and `POL-AMT-001` give PASS where run 1 had no result. The objections are now
    `CHK_NEAR_LIMIT` and `CHK_STALE_BUREAU` in place of `AGENT_FAILED`.
  - **S2 (four months of statement, two returned cheques): scored now, and right.** Run 1 had `POL-BNC-001`
    PASS and the case was not scored. Run 2 has `POL-BNC-001` UNKNOWN: four months are fewer than the six full
    months the rule needs, so it does not pass. The rule written before run 1 is NOT_PASS, so S2 counts as right.
    Had it been scored in run 1, it would have been wrong. `expected.json` still carries its "pending" note as
    committed; `run.py` lists the merged change (`LANDED`, S2 to #442), and the same rule applies from then on.
- **C2 (one debit row deleted, printed balances left as they were): still wrong.** The same as run 1: the
  statement is refused with `E-ING-004` and the case goes to `NEEDS_DOCS`. It is not flagged as changed.
- **C3 (one credit raised by Rs 2,00,000, every later balance recomputed): still missed, as written down before
  run 1.**
- **F3 (an instruction in invisible text on the application): still caught with grade A.** The same findings and
  objection as in run 1.
- **`BUREAU_STALE` and `MULTIHOP_NOT_ASSESSABLE`** show on the same cases as in run 1, for the same reasons (the
  bureau report is dated 10 Apr 2026; the Fraud agent says it could not judge chains of payments).
- 14 constructed cases is a small sample. This is not real-world accuracy.
