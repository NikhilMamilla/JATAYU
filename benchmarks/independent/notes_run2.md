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
