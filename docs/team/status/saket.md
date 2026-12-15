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

### Saket, Mon 7 Dec (W2-SK-12 POL-FRD-001, PR to be opened)
Plan (one slice, 0.5 day): (1) add `FRAUD_CRITICAL_COUNT` to the fact registry and the rule `POL-FRD-001` (HARD, `on_unknown` FAIL, `EQ 0`, PRE_STRUCTURING) to `config/policy/lending_policy_v1.yaml`; (2) `case_facts.py` counts OPEN CRITICAL findings with agent FRAUD for this run, only when Fraud finished (its RANGE `BANK_TO_GST_RATIO` exists), else no fact; (3) update the counts the new rule changes (15 rules, 12 in pass 1, 15 total after pass 2) and the clean fact set, no assertion loosened; (4) rename the `dev_services` demo rule id; (5) tests T-PAG-40..43. Done when: A and C pass, B fails, an unknown count fails, `make check` green.
Done: all five. Policy bundle hash changes (a new rule); no test pinned a literal hash.
Evidence: `make check`: mypy `Success: no issues found in 195 source files`, import-linter `Contracts: 5 kept, 0 broken`, `2959 passed, 5 xfailed in 170.66s`.
Measured through the real graph (seed 1): A PASS 0, C PASS 0, B FAIL 1 (evidence = the cycle's transaction ids), B-single PASS 0. DISAGREES with the board row, which says B-single fails: the real Fraud agent writes no CRITICAL finding for the single-account variant (it writes `MULTIHOP_NOT_ASSESSABLE`, MEDIUM, MISSING). I pinned what is measured and did not make the rule fail on a signal that does not exist. Needs Nikhil's decision: keep as is (G2b says B-single reports `MULTIHOP_NOT_ASSESSABLE`, which matches), or change the row.
Requests: (1) `RULE_CODES` in `contracts/codes.py` lacks `POL-FRD-001`; nothing fails today (no test checks the shipped ids against it) but it is out of date: add it when CCR-006 is applied (Nikhil, contracts). (2) Rishith: `docs/demo/DEMO_SCRIPT.md`, `docs/demo/w2-rs-03/README.md`, `docs/team/week2_deck.md` and `spikes/rishith/browser_run_w2_rs_03.ps1` still say `POL-NO-CRITICAL-FRAUD`, which the dev data no longer shows; the spike script's text assertion will fail until it is updated. I did not edit them (not mine).
Risks: none for the Wed 9 Dec due time; done Mon 7 Dec.
Not verified: scenario B end to end "answer the objection, then APPROVE refused with E-DEC-006" (that is W2-SK-06, needs the objection gate); the Challenger raising `CHK_POLICY_HARD` for this rule on B (needs #95 merged and wired).
### Saket, Mon 7 Dec (W2-SK-11 fact-unit fix, PR to be opened)
Plan (one slice, 0.25 day): (1) `case_facts.py` converts `CASH_DEPOSIT_SHARE` (BPS int) exactly to a ratio and accepts only the BPS unit; (2) tests: boundaries 0, 2500, 4000 pass, 4001 and 10000 fail, a RATIO unit gives no fact, scenarios A, B, C through the real graph give `POL-CSH-001` PASS value 0; (3) list every fact and its metric unit (in the test docstring and PR body). Done when: `POL-CSH-001` is never UNKNOWN on A, B, C.
Done: all three. Measured before the fix (probe): the rule was UNKNOWN on A, B, C; after: PASS on all three (0 bp, status OK, PARTIAL, OK).
Evidence: `make check`: import-linter `Contracts: 5 kept, 0 broken`, `2961 passed, 5 xfailed in 168.63s`. The new tests fail without the fix (9 failures).
Found while checking units: `POL-UDY-001` (HARD) is UNKNOWN on clean scenario A, not for a unit reason: `UDYAM_VALID` is INCONCLUSIVE `MISSING_INPUT` (no Udyam record parsed yet). `POL-RSK-001` FAILs on A in my probe because the risk assessment was not usable on that base. Both are for their owners (Intake, Rishith) and are not touched here.
Reviews done (read-only, comments for the human to post): #107 against my side of the contract (details in chat: Challenger not yet wired in `_resolve`, my checklist sends no OBJECTION message so the re-route loop never triggers from it); CCR-006: agree, no change for Policy, Challenger or CAM.
Next: W2-SK-05 CAM Writer.
Not verified: INFLOW_CONCENTRATION is still not read by `case_facts.py` (R-SW-10, separate change).

### Saket, Tue 8 Dec (W2-SK-06 plan, branch feat/saket-llm-hard-rule)
Plan (row 0.5 day, parts of at most half a day each, test first, one commit per part):
1. Probe scenario B through the real graph with the shipped policy: which objections and policy results exist, and what APPROVE returns today. Done when: the facts are written down here, with the real output.
2. Test T-LLM-HARD-01 (scenario B): answer the `CIRCULAR_TRADING` objection (class stays OVERRIDABLE), then APPROVE is refused with `E-DEC-006` through the HARD result `POL-FRD-001`; no existing assertion edited. Done when: it passes, and fails if `POL-FRD-001` is removed from the policy bundle (mutation shown).
3. Test T-LLM-HARD-02 at agent level with a scripted `FakeLLM` that emits an approving objection, a cleared-objection claim and a number-changing sentence: the HARD result stays FAIL, a non-RULE objection does not block or unblock, and the verifier deletes the sentence (uses `check_sentence` only, not the CAM agent). Done when: it passes, and fails if `objection_blocks_approval` ignores RULE origin (mutation shown).
4. Graph-level version of part 3 through `graph.run_once` with Nikhil's objection gate (on integration: #107, #117, #130). Any gap is reported to Nikhil, not worked around.
5. `make check`, status block, PR (row W2-SK-06; proven / not proven / dependencies).
Dependencies: W2-SK-12 (merged, #143). W2-SK-05 (CAM Writer) is not started; the sentence half uses only the verifier.

### Saket, Tue 8 Dec (W2-SK-06, PR to be opened)
Done: parts 1, 2, 3, 5. Part 4 (graph level) NOT done, see Requests.
Probe (part 1, real output): scenario B through the real graph with the shipped policy ends AWAITING_APPROVAL with zero objections, no proposal and no CAM version. Policy: `POL-FRD-001` HARD FAIL, `POL-RSK-001` HARD FAIL, six HARD UNKNOWN (AMT, DSCR, KYC, SEC, TEN, UDY, VIN), `POL-BNC-001` HARD PASS. APPROVE on that run would be refused as stale (E-DEC-001) before any policy check, because there is no proposal and no CAM.
Tests: `tests/orchestrator/test_hard_rule_not_overridable.py` (T-LLM-HARD-01: B through the real graph; open objection gives E-DEC-002; after the answer, the class is still OVERRIDABLE and APPROVE is refused through the HARD result, `PolicyBlockedError` = E-DEC-006, no decision stored). `tests/orchestrator/test_llm_cannot_override_hard_rule.py` (T-LLM-HARD-02..06: an LLM-origin objection cannot be critical, HARD or observed; only an OPEN RULE objection blocks; an advisory model objection does not unblock B and leaves every policy result unchanged; it does not block a clean case; a number from the model is deleted by the verifier, 4 cases).
Mutations shown: making the store ignore HARD results fails T-LLM-HARD-01 ("DID NOT RAISE PolicyBlockedError"); making `objection_blocks_approval` ignore RULE origin fails T-LLM-HARD-03, 04 and 05. Both reverted.
Evidence: `make check`: ruff `All checks passed!`, mypy `Success: no issues found in 204 source files`, import-linter `Contracts: 5 kept, 0 broken`, `3221 passed, 5 xfailed in 176.43s`.
Not verified / limits: (1) the proposal, the CAM version, the officer and the Challenger's objection are set up by hand (named in the test docstring), because Structuring and the CAM Writer are not in the graph yet and the real Challenger is not wired in `_resolve`; the objection is built from the real finding's evidence ids. (2) No model output goes through the real graph, because nothing in the graph consumes model output; the model's role is scripted with `FakeLLM` against the three guards. (3) The board's "through the real graph with a scripted FakeLLM" needs the Challenger wired (my #95) and an LLM caller in the graph.
Requests: Nikhil: wire the real Challenger (#95, `make_run(bundle)`) in `_resolve`; then part 4 becomes a small change (replace the hand-built objection by the real one).

### Saket, Wed 9 Dec (W2-SK-05 CAM Writer plan, branch feat/saket-cam-sk05)
Measured first (real graph, seed 1, shipped policy): on A, B and C no proposal exists (Structuring is a stub), no CAM exists, the Challenger has already raised `CHK_POLICY_HARD` objections; A and C have one loan application with field evidence, B has none; B has `CIRCULAR_TRADING` (CRITICAL, 6 transaction ids); risk grade is A on A and C, INCONCLUSIVE on B. So the proposal claims must come out as `CLAIM_MISSING_EVIDENCE` and the CAM must say so; nothing is invented.
Plan (row 1.5 to 2.0 days, parts of at most half a day, tests first, one commit per part):
1. Claim builders (`agents/cam_writer/claims.py`, pure code): 17 claim codes from stored facts; one claim per fact; a claim exists only if every evidence id resolves, else `CLAIM_MISSING_EVIDENCE`; figures only as placeholders formatted by code (BPS to a ratio, PAISE with `format_inr`). Done when: unit tests on hand-built data plus A, B, C give the expected claim codes and placeholder values, and a missing or unresolvable evidence id gives MISSING, never a number.
2. Templates and section planner (`templates.py`, `planner.py`): the template text of cam_design section 3 (no numerals in prose), section order of section 2, every candidate sentence through `check_sentence` with origin TEMPLATE; only `CLAIM_PROPOSAL` may carry decision words. Done when: every template passes the verifier on its own, and a tampered template is deleted.
3. Assembly (`writer.py`): new `version_no` = max existing + 1; `deleted_count` and `total_candidate_sentences`; above `cam.max_deleted_ratio_pct` (20) the insufficient-evidence section and `insufficient_evidence=True`; limitations (synthetic data, decision support only); `compute_cam_hash`. Done when: same inputs give a byte-identical `cam_hash`; a second call on identical state writes nothing new.
4. Agent (`agent.py`): `run` reads `ctx.case`, writes one `CamVersion` through `ctx.out`, never calls `ctx.llm`, `IS_STUB` False; update the registry/marker test with Nikhil's agreement. Done when: A, B, C through the real graph with the real Policy each get one CamVersion and zero model calls.
5. `make check`, docs (cam_design status line), status block, PR (row W2-SK-05; proven / not proven / dependencies).
Open questions for Nikhil: (a) `CHK_CAM_INSUFFICIENT_EVIDENCE` is raised by the Challenger after the CAM; the graph runs the Challenger before the CAM, so the objection cannot appear in one pass; I set the flag on the CAM and do not write the objection from the CAM Writer (the store allows only `raised_by` equal to the writer's agent). (b) no proposal exists until Structuring is real.

### Saket, Wed 9 Dec (status after the merges; PR numbers for the earlier blocks)
PR numbers for blocks above that say "PR to be opened": W2-SK-10 is #113, W2-SK-11 is #141, W2-SK-12 is #143, W2-SK-06 parts 1 to 3 is #157, W2-SK-05 is #168. All merged.
Done: W2-SK-01 (handover note, in #95), 02 (#84), 03 and 04 (#95), 05 (#168), 10 (#113), 11 (#141), 12 (#143); W2-SK-06 parts 1 to 3 (#157). Board cells updated from `git log origin/integration --merges`.
Evidence: `make check` on the W2-SK-06 part 4 branch after merging integration (b46fa80): ruff `All checks passed!`, 602 files formatted, mypy `Success: no issues found in 210 source files`, import-linter `Contracts: 5 kept, 0 broken`, `3447 passed, 5 xfailed in 281.62s`. On #168 (1dafbe1): `3345 passed, 5 xfailed in 275.98s`.
In progress: W2-SK-06 part 4 (#169, real Challenger on scenario B; Nikhil decided (a): E-DEC-002 on the real graph, E-DEC-006 with the Challenger stubbed, no gate change); W2-SK-09 (#170, stale `llm/WEEK1_REPORT` line fixed, `docker-ollama-1` removed; the CPU compose request is NOT closed, it is W3-SK-04).
Blocked: nothing. Waiting for review of #169 and #170.
Step 9 (Policy value wording in the memo, "observed false against IS_TRUE"): DEFERRED to Week 3. Tests pin the old text (`tests/policy/test_engine.py:188` `GTE 1.25`, `tests/policy/test_contract_adapter.py:48` `LTE 3`, 17 places set or compare `value_shown`/`threshold_shown`), the Challenger parses `value_shown` as a Decimal (`checklist.py:320`, `CHK_NEAR_LIMIT`) and the API shows both fields. A display-only mapping in the CAM claim builder (operator code to words) is the small option and does not touch Policy; not done, because it was not asked for.
Next: the Week 3 rows after Wed 16 Dec (W3-SK-04 budgeted LLM port and CPU ollama compose service first).
Requests: Nikhil: `RULE_CODES` in `contracts/codes.py` lacks `POL-FRD-001` (needs a CCR, your decision; nothing fails today). Nikhil: nothing reads `CamVersion.insufficient_evidence` and the Challenger checklist has no `CHK_CAM_INSUFFICIENT_EVIDENCE` row (the CAM Writer cannot raise it; the Challenger runs before the CAM in the graph). Rishith: the four demo files still say `POL-NO-CRITICAL-FRAUD` (not confirmed fixed).
Risks: the CAM has no proposal until Structuring is real (W3-NK-01), so `CLAIM_PROPOSAL` and `CLAIM_BINDING_CONSTRAINT` say the evidence was not available; T-API-121 and T-API-122 stay strict xfail for the same reason.
Not verified: a live model on the CAM path (none is used); the CAM against a real Structuring proposal; the board cells for W2-SK-06 and W2-SK-09 until #169 and #170 merge.

### Saket, Wed 9 Dec 2026 23:05 IST (final Week 2)
Started from `origin/integration` f1fc616 (branch `docs/saket-week2-final`). Docs only: this block and two State cells in BOARD.md (W2-SK-06 and W2-SK-09 said IN_REVIEW; both are merged).
Done (PR, merged, IST, from `git log origin/integration --merges`):
- W2-SK-01 handover note and W2-SK-03, W2-SK-04 Challenger checklist and entry-43 test: #95, Tue 8 Dec 19:00 (the earlier #89, #90 and #83 do not appear as merges; their work arrived through #95).
- W2-SK-02 Policy pass 2: #84, Sun 6 Dec 22:56.
- W2-SK-10 APPROVE blocked with no policy results: #113, Mon 7 Dec 14:22.
- W2-SK-11 CASH_DEPOSIT_SHARE unit fix: #141, Tue 8 Dec 11:39.
- W2-SK-12 `POL-FRD-001`: #143, Tue 8 Dec 13:57.
- W2-SK-06 LLM cannot override a HARD rule: parts 1 to 3 #157, Tue 8 Dec 18:42; part 4 #169, Wed 9 Dec 14:36.
- W2-SK-05 CAM Writer, template-only: #168, Wed 9 Dec 13:57.
- W2-SK-09 hygiene: #170, Wed 9 Dec 15:10. Board states: #172, Wed 9 Dec 15:26.
Evidence (run now on f1fc616, `make check`, alone): ruff `All checks passed!`, `616 files already formatted`, mypy `Success: no issues found in 215 source files`, import-linter `Contracts: 5 kept, 0 broken.`, `3576 passed, 5 xfailed in 294.41s`. Same as Nikhil's last run.
My acceptance tests, each run alone: `pytest -q tests/orchestrator/test_hard_rule_not_overridable.py` 1 passed (T-LLM-HARD-01); `tests/orchestrator/test_hard_rule_real_challenger.py` 2 passed (T-LLM-HARD-07, 08); `tests/orchestrator/test_llm_cannot_override_hard_rule.py` 8 passed; `tests/cam` 145 passed; `tests/structuring/test_stub_markers.py` 3 passed. The 5 xfails: T-API-121 (A, B, C), T-API-122, `test_t_fra_21_scenario_b_case_ends_blocked`; none XPASS.
Decision applied (Nikhil, Wed 9 Dec): the G2b gate is unchanged. With the real Challenger, scenario B is refused with E-DEC-002 (the open HARD objections are checked first): on B the Challenger raises 9 `CHK_POLICY_HARD` plus `CHK_AGENT_INCONCLUSIVE` (DSCR), and with a proposal APPROVE is refused with E-DEC-002 (T-LLM-HARD-08). E-DEC-006 through `POL-FRD-001` is proven with the Challenger stubbed (T-LLM-HARD-01). Without a proposal, `store/decisions.py` (the freshness check, `proposal is None`) refuses with E-DEC-001; from reading the code, not run end to end through the worker. No contract change.
CAM Writer limits (W2-SK-05), as they are: no proposal exists yet (Structuring is a stub), so `CLAIM_PROPOSAL` and `CLAIM_BINDING_CONSTRAINT` come out as "Evidence for the proposed structure was not available". The 20% rule is proven to fire by `test_t_cam_143_insufficient_evidence_triggers_only_above_the_ratio` and its exact boundary by `test_t_cam_144_exactly_the_ratio_is_not_over_it` (`tests/cam/test_writer.py`). No sentence is deleted on A, B or C, so the rule does not fire there. `cam.insufficient_evidence`: nothing reads it today (grep of `src` outside the CAM Writer and the contract finds no use; the decision gate and the API do not read it; it is visible only inside `cam_version` in the review packet), and the Challenger checklist has no `CHK_CAM_INSUFFICIENT_EVIDENCE` row.
Known fact: `IS_STUB` in `agents/policy/agent.py` and `agents/challenger/agent.py` is True and describes the registry-default `run`, not the real `make_run(bundle)` agents the graph uses; only the stub-marker test reads it.
Moved to Week 3 (Nikhil's decision, not started): W2-SK-07, W2-SK-08, the Step 9 Policy wording (tests pin the old text; Challenger and API read the fields), CAM display wording, CCR-007 (`POL-FRD-001` missing from `RULE_CODES`).
Blocked: nothing.
Requests still open to me, as on the board: R-SW-10 (Sathwik, due Fri 11 Dec): read `INFLOW_CONCENTRATION` by code and RANGE period kind in `case_facts.py` and pass the Decimal to `POL-CON-001`. NOT done: it is a code change, which this job does not allow; `case_facts.py` still says the fact is never present, so `POL-CON-001` is UNKNOWN. R-NK-01 (handover note) still shows OPEN on the board although the note is merged in #95.
Risks: R-SW-10 misses its Fri 11 Dec due date unless Nikhil allows the code change. The CAM has no proposal until Structuring is real (W3-NK-01); T-API-121 and T-API-122 stay strict xfail for that reason.
Not verified: the E-DEC-001 refusal end to end through the real worker (read from code only); the CAM against a real Structuring proposal; any live model (none is used on the CAM path); whether Rishith updated his four demo files that still named `POL-NO-CRITICAL-FRAUD`; the Docker volume `docker_ollama_models_cpu` was left in place.
Final verdict (state per row):
- W2-SK-01 DONE (#95). W2-SK-02 DONE (#84). W2-SK-03 DONE (#95). W2-SK-04 DONE (#95). W2-SK-05 DONE (#168).
- W2-SK-06 DONE (#157, #169). W2-SK-07 MOVED to Week 3. W2-SK-08 MOVED to Week 3. W2-SK-09 DONE (#170).
- W2-SK-10 DONE (#113). W2-SK-11 DONE (#141). W2-SK-12 DONE (#143).
- Open request R-SW-10: PARTIAL, not done (see Requests).


### Saket, Tue 15 Dec 2026 21:00 IST (Week 3, day 2)
Done:
- W3-SK-01 (row 1) SEC design note: #197, merged. Decisions and the MoSPI NIC-2008 check are in the note. The stale 3040 sentence is removed in this PR.
- W3-SK-02 (row 2) sector map: #201, approved by Nikhil, merges after his G2b check. WORKING with hand-built Udyam records. 3040 added to ARMS; one CAM limitation line (activity code cannot identify a crypto business). MoSPI check: 88 divisions match the test fixture; no division unverified.
- W3-SK-04 first part (row 4): `llm/budgeted.py`, a per-agent `LLMPort` with budget, cache, call log and replay-only mode over an `LlmEngine` interface, 17 tests (T-LLM-60 to 76). Branch `feat/saket-llm-port-budget`, no PR number yet. WORKING with a scripted engine; STUB for everything that needs a model (no engine exists yet).
Evidence: `make check` on the Row 4 branch: `3606 passed, 5 xfailed in 357.69s (0:05:57)`. On the #201 branch: `3649 passed, 5 xfailed in 320.44s (0:05:20)`. `make doctor` on 15 Dec: ALL PINNED PACKAGES MATCH. The 5 xfails are the strict ones (T-API-121 A, B, C, T-API-122, T-FRA-21); none XPASS, none edited. Mutation check on the call budget (`>=` to `>`): 3 tests fail.
In progress: W3-SK-04, about 35%: budget, cache, call log and replay are done. Left: the store tables (`llm_cache`, `llm_calls`), the CPU `ollama` compose service pinned by digest, and wiring the port per agent in `graph.py`. All three are in Nikhil's directories; asked him to confirm (Tier 1, one PR per piece).
Blocked: row 3 (INFLOW_CONCENTRATION, R-SW-10 and W3-SW-03) waits for Nikhil's written OK and for Sathwik. I will not touch `config/policy` or `case_facts.py` until #201 merges. End-to-end SECTOR_CODE on scenarios A, B, C waits for Nikhil's generator evidence for nic_code (row 3b).
Next: Ollama client and prompt registry (W2-SK-07) inside `llm/`, tested against a local fake HTTP server; then re-ask and replay (W2-SK-08).
Percent per row [ESTIMATE]: row 1 100 (merged). Row 2 95 (approved; end-to-end case waits for the generator and the merge). Row 3 0 (waiting). Row 4: W3-SK-04 35, W2-SK-07 0, W2-SK-08 0, W3-SK-01 to 03 0, Policy Step 9 wording 0, benchmark 0.
Sizes for the rows the plan left open [ESTIMATE]: W3-SK-01 Challenger layer 2 about 1.5 days; W3-SK-02 CAM rewording about 1.5 days; W3-SK-03 unknown, I need its task text from Nikhil. Row 4 total is about 8 days against about 4 free days, so the cut order in my prompt applies (W3-SK-03, then layer 2 and CAM rewording, then Ollama and replay).
Requests: R-SK-03 (to Nikhil): may I write the migration for `llm_cache` and `llm_calls`, the `ollama` compose service and the `graph.py` wiring as Tier 1 PRs? R-SK-04 (to Nikhil): what is W3-SK-03?
Risks: (1) Row 4 is over capacity, cuts may be needed. (2) Nikhil's three files for W3-SK-04 are on the critical path of a working LLM demo. (3) The 6612 mapping for speculative trading is an assumption; NIC alone cannot detect a crypto business (stated in the CAM limitations; the demo script wording is not mine).
Not verified: any live model (none exists in the repo yet); the Ollama image and compose service; SECTOR_CODE through the real graph with a generator nic_code; the demo-script wording about crypto.
