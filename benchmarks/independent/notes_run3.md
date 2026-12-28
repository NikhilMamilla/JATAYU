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
