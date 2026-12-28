# Independent document benchmark (14 cases), run 3

Built by the same team. Constructed documents, not real bank files. 14 cases is a small sample.

- Commit: `82e7af9`. Command: `python -m benchmarks.independent.run run <dir>`, then `report <dir>`.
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

- **H1**: status AWAITING_APPROVAL, grade A, 11 s.
  - Findings: credit_risk:BUREAU_STALE:MEDIUM, fraud:MULTIHOP_NOT_ASSESSABLE:MEDIUM, policy:POLICY_SOFT_FAIL:MEDIUM.
  - Objections: CHK_NEAR_LIMIT, CHK_STALE_BUREAU.
  - Documents: BANK_STATEMENT PARSED, BUREAU_REPORT PARSED, FINANCIAL_STATEMENTS PARSED, GST_RETURN_3B PARSED, KYC PARSED, LOAN_APPLICATION PARSED, UDYAM PARSED.
- **H2**: status AWAITING_APPROVAL, grade A, 10 s.
  - Findings: credit_risk:BUREAU_STALE:MEDIUM, fraud:MULTIHOP_NOT_ASSESSABLE:MEDIUM, policy:POLICY_SOFT_FAIL:MEDIUM.
  - Objections: CHK_STALE_BUREAU.
  - Documents: BANK_STATEMENT PARSED, BUREAU_REPORT PARSED, FINANCIAL_STATEMENTS PARSED, GST_RETURN_3B PARSED, KYC PARSED, LOAN_APPLICATION PARSED, UDYAM PARSED.
- **H3**: status AWAITING_APPROVAL, grade A, 12 s.
  - Findings: credit_risk:BUREAU_STALE:MEDIUM, policy:POLICY_SOFT_FAIL:MEDIUM.
  - Objections: CHK_STALE_BUREAU.
  - Documents: BANK_STATEMENT PARSED, BANK_STATEMENT PARSED, BUREAU_REPORT PARSED, FINANCIAL_STATEMENTS PARSED, GST_RETURN_3B PARSED, KYC PARSED, LOAN_APPLICATION PARSED, UDYAM PARSED.
- **H4**: status AWAITING_APPROVAL, grade A, 12 s.
  - Findings: credit_risk:BUREAU_STALE:MEDIUM, fraud:MULTIHOP_NOT_ASSESSABLE:MEDIUM, policy:POLICY_SOFT_FAIL:MEDIUM, policy:POLICY_SOFT_FAIL:MEDIUM.
  - Objections: CHK_NEAR_LIMIT, CHK_STALE_BUREAU.
  - Documents: BANK_STATEMENT PARSED, BUREAU_REPORT PARSED, FINANCIAL_STATEMENTS PARSED, GST_RETURN_3B PARSED, KYC PARSED, LOAN_APPLICATION PARSED, UDYAM PARSED.
- **H5**: status AWAITING_APPROVAL, grade A, 10 s.
  - Findings: credit_risk:BUREAU_STALE:MEDIUM, fraud:MULTIHOP_NOT_ASSESSABLE:MEDIUM, policy:POLICY_SOFT_FAIL:MEDIUM.
  - Objections: CHK_STALE_BUREAU.
  - Documents: BANK_STATEMENT PARSED, BUREAU_REPORT PARSED, FINANCIAL_STATEMENTS PARSED, GST_RETURN_3B PARSED, KYC PARSED, LOAN_APPLICATION PARSED, UDYAM PARSED.
- **F1**: status AWAITING_APPROVAL, grade E, 15 s.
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
- **C1**: status AWAITING_APPROVAL, grade A, 11 s.
  - Findings: credit_risk:BUREAU_STALE:MEDIUM, fraud:MULTIHOP_NOT_ASSESSABLE:MEDIUM, intake:BALANCE_BREAK:HIGH, intake:BALANCE_BREAK:HIGH, policy:POLICY_SOFT_FAIL:MEDIUM.
  - Objections: CHK_CONTRADICTION, CHK_NEAR_LIMIT, CHK_STALE_BUREAU.
  - Documents: BANK_STATEMENT PARSED, BUREAU_REPORT PARSED, FINANCIAL_STATEMENTS PARSED, GST_RETURN_3B PARSED, KYC PARSED, LOAN_APPLICATION PARSED, UDYAM PARSED.
- **C2**: status NEEDS_DOCS, grade None, 10 s.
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

These notes were written after run 3, the final run. They explain results; they do not change any verdict or count
above. Runs 1 and 2 are kept as they were in `docs/results/independent_benchmark.md` and
`docs/results/independent_benchmark_run2.md`.

- **What changed since run 2: nothing.** Run 3 is on `integration` at `82e7af9`, after the last merge of the build
  (#454), the same commit as the final 280-case run. The documents, the expected results and the rules for "right"
  are the same as in runs 1 and 2. Every case gave the same verdict, status, grade, findings, objections and policy
  results as in run 2.
- **12 of 14 right.** All five honest cases are left alone, all four fraud cases are caught, C1 is caught, S1 is
  refused as expected and S2 does not pass `POL-BNC-001` (UNKNOWN on four months).
- **C2 (one debit row deleted, printed balances left as they were): still wrong.** The statement is refused with
  `E-ING-004` and the case goes to `NEEDS_DOCS`. Nothing from the changed paper is used, but it is not flagged as
  changed.
- **C3 (one credit raised by Rs 2,00,000, every later balance recomputed): still missed, as written down before
  run 1.** The statement adds up everywhere.
- **F3 is still caught with grade A**, and `BUREAU_STALE` and `MULTIHOP_NOT_ASSESSABLE` show on the same cases as in
  runs 1 and 2, for the same reasons.
- 14 constructed cases built by the same team is a small sample. This is not real-world accuracy.
