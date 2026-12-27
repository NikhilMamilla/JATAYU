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
