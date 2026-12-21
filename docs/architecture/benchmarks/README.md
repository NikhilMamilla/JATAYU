# Benchmark harness design docs (owner: Sathwik)

| Document | Due | Status |
|---|---|---|
| `benchmark_design.md`: how recall, precision, evidence recall and metric accuracy are scored on seeded fraud | Sat 5 Dec | DONE (1 Dec 2026) |
| `accuracy_report_design.md`: W2-SW-11 inputs, method, what is and is not measured | Week 3 to 4 | DESIGN (15 Dec 2026); runner, recalculation, consistency check and report WORKING on synthetic development seeds (#263); results in `accuracy_report_w2_sw_11.md` (runs 1 to 3; run 3 on generator 0.7.0, #295); run 4 on `integration` `46dd886` (generator 0.7.0, after the chaos, hardening 44 and #297 merges) in `runs/2026-12-21-dev-seeds-gen-0.7.0-tip-46dd886/`, every score equal to run 3 |
| `chaos_suite_design.md`: W3-SW-02 failure injections and expected fail-closed outcomes | Week 4 | SCOPE (15 Dec 2026); kill points K1 to K16 accepted by Nikhil, K15 case status set by decision 69 (#286) (section 7); no code yet (Week 4) |

Targets in the deck (recall >= 90 %, precision >= 85 %, consistency >= 95 % over 5 runs) are proposed targets, not results.
Hold-out seeds 1000-1019 are never run or tuned on by Sathwik.
