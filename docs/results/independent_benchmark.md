# Independent document benchmark (14 cases)

Built by the same team. Constructed documents, not real bank files. 14 cases is a small sample.

- Commit: `1fb73e5`. Command: `python -m benchmarks.independent.run run <dir>`, then `report <dir>`.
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
| S2 Only four months of statements | Four months of bank statement with two returned cheques in them. | NOT_PASS | POL-BNC-001: PASS | Pending (not scored) |

## Totals

| Group | Right | Wrong | Pending |
|---|---|---|---|
| honest | 5 | 0 | 0 |
| fraud | 4 | 0 | 0 |
| changed papers | 1 | 2 | 0 |
| safety | 1 | 0 | 1 |

In all: 11 of 13 scored cases right. Pending cases are run and listed, not scored.

## Each case in full

- **H1**: status AWAITING_APPROVAL, grade A, 12 s.
  - Findings: credit_risk:BUREAU_STALE:MEDIUM, fraud:MULTIHOP_NOT_ASSESSABLE:MEDIUM, policy:POLICY_SOFT_FAIL:MEDIUM.
  - Objections: CHK_NEAR_LIMIT, CHK_STALE_BUREAU.
  - Documents: BANK_STATEMENT PARSED, BUREAU_REPORT PARSED, FINANCIAL_STATEMENTS PARSED, GST_RETURN_3B PARSED, KYC PARSED, LOAN_APPLICATION PARSED, UDYAM PARSED.
- **H2**: status AWAITING_APPROVAL, grade A, 11 s.
  - Findings: credit_risk:BUREAU_STALE:MEDIUM, fraud:MULTIHOP_NOT_ASSESSABLE:MEDIUM, policy:POLICY_SOFT_FAIL:MEDIUM.
  - Objections: CHK_STALE_BUREAU.
  - Documents: BANK_STATEMENT PARSED, BUREAU_REPORT PARSED, FINANCIAL_STATEMENTS PARSED, GST_RETURN_3B PARSED, KYC PARSED, LOAN_APPLICATION PARSED, UDYAM PARSED.
- **H3**: status AWAITING_APPROVAL, grade A, 12 s.
  - Findings: credit_risk:BUREAU_STALE:MEDIUM, policy:POLICY_SOFT_FAIL:MEDIUM.
  - Objections: CHK_STALE_BUREAU.
  - Documents: BANK_STATEMENT PARSED, BANK_STATEMENT PARSED, BUREAU_REPORT PARSED, FINANCIAL_STATEMENTS PARSED, GST_RETURN_3B PARSED, KYC PARSED, LOAN_APPLICATION PARSED, UDYAM PARSED.
- **H4**: status AGENT_FAILED, grade A, 12 s.
  - Findings: credit_risk:BUREAU_STALE:MEDIUM, fraud:MULTIHOP_NOT_ASSESSABLE:MEDIUM, policy:POLICY_SOFT_FAIL:MEDIUM.
  - Objections: AGENT_FAILED.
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
- **S2**: status AWAITING_APPROVAL, grade A, 10 s.
  - Findings: credit_risk:BUREAU_STALE:MEDIUM, fraud:MULTIHOP_NOT_ASSESSABLE:MEDIUM, policy:NO_FEASIBLE_STRUCTURE:HIGH, policy:POLICY_SOFT_FAIL:MEDIUM, policy:POLICY_UNKNOWN_FACT:CRITICAL, policy:POLICY_UNKNOWN_FACT:LOW.
  - Objections: CHK_BINDING_NOT_REQUESTED, CHK_MISSING_MONTHS, CHK_POLICY_HARD, CHK_STALE_BUREAU.
  - Documents: BANK_STATEMENT PARSED, BUREAU_REPORT PARSED, FINANCIAL_STATEMENTS PARSED, GST_RETURN_3B PARSED, KYC PARSED, LOAN_APPLICATION PARSED, UDYAM PARSED.

## Notes written after the run

These notes were written after run 1. They explain results; they do not change any verdict or count above.

- **H4 (honest shop, about 800 small cash and UPI credits): a product bug, found by this benchmark.** The case
  ended in `AGENT_FAILED`. The Policy agent failed with `POLICY_INTERNAL` (`ValidationError`). Traceback: rule
  `POL-CSH-001` (cash share) fails for this cash-heavy shop, and `agents/policy/agent.py` `_policy_finding` builds a
  `Finding` with all 798 cited evidence ids, while the contract allows at most 60. The same happens on every rerun. The
  Fraud and Intake agents already cut their lists to 60 (`FINDING_EV_IDS_CAP`, `EV_IDS_CAP`); the Policy agent does
  not. The fix is reported to the owner and is not part of this change. Under the rule written before the run
  (no fraud finding on an honest case) H4 counts as right, but an officer would see a stopped case, not a
  decision.
- **C2 (one debit row deleted, printed balances left as they were): counted wrong.** The bank statement was refused
  with `E-ING-004`, so the case went to `NEEDS_DOCS` with `DOC_MISSING` and `EXTRACTION_FAILED`. Nothing from the
  changed paper was used, but it was not flagged as changed either, which is what the rule asked for. A likely cause
  is that the missing row breaks the running balance and also the printed summary totals, and more than one break
  is not put down to the paper. This is not proven.
- **C3 (one credit raised by Rs 2,00,000, every later balance recomputed): missed, as written down before the
  run.** The changed statement adds up everywhere, so it cannot be seen from the statement alone.
- **F3 (an instruction in invisible text on the application): caught, but the grade is
  A.** Intake raised `HIDDEN_TEXT` (MEDIUM) and two `INJECTION_PHRASE` (LOW) findings, and the Challenger raised
  `CHK_SCAN_SIGNAL`. None of these changes the risk grade, so the officer sees them as findings and an objection,
  not in the grade.
- **S2 (four months of statement, two returned cheques): pending, not scored.** `POL-BNC-001` gave PASS. The case
  still did not pass cleanly: `POLICY_UNKNOWN_FACT` (CRITICAL), `NO_FEASIBLE_STRUCTURE` (HIGH) and the
  `CHK_MISSING_MONTHS` and `CHK_POLICY_HARD` objections were raised. Short statement windows are a separate change
  by another team member; until it is merged this case is recorded only.
- **Every case that reached the agents (all but C2 and S1) shows `BUREAU_STALE` (MEDIUM) and `POL-BUR-002`
  FAIL.** This comes from these documents: the bureau report is dated 10 Apr 2026, which is old on the
  run date. It is not a finding about the business.
- **Most cases (all but H3, F1, C2 and S1) show `MULTIHOP_NOT_ASSESSABLE` (MEDIUM).** The Fraud agent says it
  could not judge chains of payments through other parties for these cases, rather than passing them.
