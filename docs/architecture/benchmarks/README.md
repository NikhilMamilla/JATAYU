# Benchmark harness design docs (owner: Sathwik)

| Document | Due | Status |
|---|---|---|
| `benchmark_design.md`: how recall, precision, evidence recall and metric accuracy are scored on seeded fraud | Sat 5 Dec | DONE (1 Dec 2026) |
| `accuracy_report_design.md`: W2-SW-11 inputs, method, what is and is not measured | Week 3 to 4 | DESIGN (15 Dec 2026); runner and report PLANNED |
| `chaos_suite_design.md`: W3-SW-02 failure injections and expected fail-closed outcomes | Week 4 | SCOPE (15 Dec 2026); kill points K1 to K16 accepted by Nikhil (section 7); no code yet |

Targets in the deck (recall >= 90 %, precision >= 85 %, consistency >= 95 % over 5 runs) are proposed targets, not results.
Hold-out seeds 1000-1019 are never run or tuned on by Sathwik.
