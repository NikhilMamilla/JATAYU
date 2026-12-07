# Saket: status blocks (from Mon 7 Dec 2026; newest at the bottom; format in MASTER_PROMPT 13.1)

(Blocks below were written on Sun 6 Dec, before the status files existed; moved here from BOARD section 9 and PR #83.)

### Saket, Sun 6 Dec 21:21 IST (first block: acknowledgement)
Done: W2-SK-01 started early (Sunday, at the student's request): Structuring handover note written (`docs/architecture/structuring/HANDOVER_TO_NIKHIL.md`), PR open for review (docs only). Baseline checklist run.
Evidence: `make doctor`: python 3.12.16, uv.lock sha256 `1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e`, ALL PINNED PACKAGES MATCH. `make check`: ruff pass, mypy `Success: no issues found in 167 source files`, import-linter `Contracts: 5 kept, 0 broken`, `2164 passed, 4 xfailed in 56.89s` (on `integration` at `0c7a8db`, 6 Dec). Docker was off at first start (not a test failure) and was started by the student.
In progress: nothing else started; the Week 2 code rows wait for Monday.
Blocked: none. Policy pass 2 (W2-SK-02) can only be tested against the engine until Nikhil's bundle on `ctx` lands (W2-NK-03, Tue evening); fallback in use: a bundle built in the test.
Next: W2-SK-02 (Policy pass 2, 3 PROPOSAL rules, findings, exceptions list, `IS_STUB = False`), then W2-SK-03 (Challenger checklist, 11 rows).
My plan: P0 order W2-SK-01, 02, 03, 04, 05 by Fri 11 Dec (G2a, 5.0 days); tail Mon 14 to Tue 15 Dec: W2-SK-06 (needs Nikhil's objection gate), W2-SK-10 (APPROVE with no policy results; Tier 1), W2-SK-09 (P2). W2-SK-07, 08 and W3-SK-04 are not started this week.
Estimate [ESTIMATE]: rows 1 to 5 are 5.0 days on the board; my honest range is 5.0 to 5.75, because W2-SK-05 (17 claim builders, 2.0 days on Thu and Fri) has no slack and depends on Sathwik's metric names (R-SK-02, Wed). With the tail the Week 2 total is 6.25 to 7.0 days against 7 available (5 plus Mon and Tue). If W2-SK-05 is over by Wed 18:00 I will say so; cut line stays: scenario A claims first, B and C follow in the tail.
Ready-by times others wait for: handover note Mon 12:00 (Nikhil, R-NK-01); Policy agent registered after the bundle lands, one line, Tue 8 or Wed 9 (Nikhil, W2-NK-06); Challenger objections Wed 9 (Rishith's decision screen, W2-RS-03); CAM Writer Fri 11.
Requests: R-SK-01 (bundle on `ctx`, Tue evening; objection gate Thu for W2-SK-06); R-SK-02 (metric names and INFLOW_CONCENTRATION, Wed). New, to Nikhil, answers wanted by Tue: the six questions in the handover note, mainly (1) where `DSCR_PROFORMA` lives (my reading: a `DSCR_PROFORMA` metric written by Structuring) and (2) the node order Structuring, Policy pass 2, Challenger. Also: the Challenger needs rule thresholds for `CHK_NEAR_LIMIT` and `CHK_STALE_BUREAU`; `AgentContext` has only `ctx.policy` (the engine port) and no bundle. Is the bundle passed to the Challenger the same way as to Policy (`make_run(bundle)`), or do you prefer another way?
Risks: (1) Bundle wiring lands late, pass 2 stays engine-level tested. (2) W2-SK-05 has no slack and needs real metric names. (3) `DSCR_PROFORMA` source is not settled, so the `POL-DSCR-001` pass-2 test depends on question 1.
Not verified: the handover note's reading of where `DSCR_PROFORMA` comes from; where `cfads_annual_paise` comes from; the Policy agent against the final replace writer (Week 2 test); nothing of the code rows has been run yet.

### Saket, Sun 6 Dec (addendum to the first block: Nikhil's six answers, PR #83)
Done: W2-SK-01 row now points to PR #83. Nikhil's six answers to the handover questions arrived on 6 Dec.
Answers and effect on my work (none change Monday's work):
1. `DSCR_PROFORMA` is a CALCULATED metric written by Structuring (agent=STRUCTURING, same period on every run, metric replace path); Policy pass 2 reads it from `CaseReader.metrics()`. Matches the pass 2 code already written; no change.
2. Node order Structuring, Policy pass 2, Challenger confirmed; a Fraud re-route re-runs Structuring and pass 2. Pass 2 must be safe to repeat (replace, one row per rule): covered by my repeat-run tests.
3. NONE_FEASIBLE keeps the requested tenure, amount 0, sanctionable False; a missing risk grade also gives it. Matters for Week 3 Structuring (Nikhil's); the pass 2 `NO_FEASIBLE_STRUCTURE` finding already follows the binding constraint.
4. `cfads_annual_paise` still OPEN; read it through one small function, fixture values until decided; existing debt service from EMI_OUTFLOW x 12. Week 3 only. R-SK-02 with Sathwik continues.
5. Tenure below 12 rounds up to 12 and records TENURE_LIMIT; otherwise nearest allowed at or below. Week 3 only.
6. CONSERVATIVE accepted with a property test (never larger than RECOMMENDED, DSCR never lower). Week 3 only.
Next: W2-SK-02 is already done in code (branch `feat/saket-policy-pass2`, commit 82fd017, `make check` 2172 passed, 4 xfailed; PR number to be added); then W2-SK-03, 04, 05 in the board order. No row is behind.
Not verified: nothing new run for this docs-only change.

### Saket, Sun 6 Dec (end of session, second block)
Done: W2-SK-02 in review (PR #84), W2-SK-03 in review (PR #89), W2-SK-04 in review (PR #90, depends on #89), `RISK_GRADE_AVAILABLE` fix requested by Nikhil (on #84; chain test in PR #95, merge after #84, #89, #90). Nikhil's three answers on #89 done (statuses from `inputs_ref`, retire stale objections, scenario B DSCR test).
Evidence: `make check` on the #95 branch: ruff pass, mypy `Success: no issues found in 168 source files`, import-linter `Contracts: 5 kept, 0 broken`, `2222 passed, 5 xfailed`. The 5th xfail is my own strict T-CHL-24.
In progress: W2-SK-05 (CAM Writer): branch `feat/saket-cam-writer` created, design read, no code yet.
Blocked: retiring stale objections does nothing in production until the store accepts OPEN to SUPERSEDED in `write_objection` (asked of Nikhil on #89). Bundle on `ctx` (W2-NK-03) still pending for Policy and Challenger.
Next: W2-SK-05, scenario A claims first (due Fri 11 Dec; checkpoint Wed 9 Dec 18:00).
Behind: no row is behind. Rows 02 to 04 finished 2 to 4 days before their dates.
Not verified: Challenger and Policy against the real graph (needs W2-NK-03); mandatory-metric list for `CHK_AGENT_INCONCLUSIVE` (reconciliation metric names open, R-SK-02); the DSCR test uses a hand-built metric, not a real Cash-Flow agent run.

### Saket, Mon 7 Dec (Part A: open PRs finished)
Done: merged `origin/integration` (incl. #80) into the #95 branch; my Sunday blocks moved here from BOARD section 9 and PR #83; handover note brought into the #95 branch so closing #83 loses nothing. Four fixes: (a) mandatory metrics for `CHK_AGENT_INCONCLUSIVE` are `DSCR`, `BANK_TO_GST_RATIO`, `GST_TURNOVER` only, a borrower with no EMIs gets no HARD blocker (T-CHL-04b); (b) `CHK_MISSING_MONTHS` is one objection per agent and metric code, id independent of evidence, evidence merged (T-CHL-07b, ten PARTIAL months give one); (c) entry-43 test 34 asserts the objection exists and is HARD; (d) `make_run(bundle, stage=None)` for Policy, `None` keeps the inference (T-PAG-18, 19). Retire step now tested on the real store after #80 (T-CHL-24 round 2 supersedes and raises the new one, T-CHL-25 a CLEARED objection is never overwritten); the refusal handling and the strict xfail are removed.
Evidence: `make check`: ruff pass, mypy pass, import-linter `Contracts: 5 kept, 0 broken`, `2727 passed, 1 xfailed in 90.43s`.
Next: W2-SK-05 CAM Writer (plan below when started), W2-SK-10 pulled forward.
Requests: none new. Risks: the #95 PR diff is large because it stacks #89, #90 and the integration merge.
Not verified: Challenger and Policy through the real graph (needs W2-NK-05); the DSCR test uses a hand-built metric, not a real Cash-Flow run.

### Saket, Mon 7 Dec (W2-SK-10, PR to be opened)
Plan (one slice, 0.5 day): (1) `store/decisions.py`: zero policy results counts as UNKNOWN and gives `E-DEC-006` for APPROVE only; (2) hand-seeded test cases get one passing HARD result through one shared helper (setup only, no assertion edited); (3) three new tests (blocked, all-PASS still approves, REJECT unaffected). Done when: a run with zero results and APPROVE returns `E-DEC-006`; all existing decision tests pass with unchanged assertions.
Done: all three. Tier 1 store change, needs Nikhil's review.
Evidence: `make check`: mypy `Success: no issues found in 183 source files`, import-linter `Contracts: 5 kept, 0 broken`, `2680 passed, 1 xfailed in 85.41s`.
Not verified / limits: the store holds no rule list, so a PARTIAL set of results (some rules missing) is not caught, only an empty one; Policy must write every rule of its stage. Seven existing tests needed a passing HARD result in their setup because they approved with no policy results; their assertions are unchanged.
