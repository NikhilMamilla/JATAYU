# Saket: status blocks (from Mon 7 Dec 2026; newest at the bottom; format in MASTER_PROMPT 13.1)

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
