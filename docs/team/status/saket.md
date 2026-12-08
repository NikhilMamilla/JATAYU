# Saket: status blocks (from Mon 7 Dec 2026; newest at the bottom; format in MASTER_PROMPT 13.1)

### Saket, Mon 7 Dec (W2-SK-10, PR to be opened)
Plan (one slice, 0.5 day): (1) `store/decisions.py`: zero policy results counts as UNKNOWN and gives `E-DEC-006` for APPROVE only; (2) hand-seeded test cases get one passing HARD result through one shared helper (setup only, no assertion edited); (3) three new tests (blocked, all-PASS still approves, REJECT unaffected). Done when: a run with zero results and APPROVE returns `E-DEC-006`; all existing decision tests pass with unchanged assertions.
Done: all three. Tier 1 store change, needs Nikhil's review.
Evidence: `make check`: mypy `Success: no issues found in 183 source files`, import-linter `Contracts: 5 kept, 0 broken`, `2680 passed, 1 xfailed in 85.41s`.
Not verified / limits: the store holds no rule list, so a PARTIAL set of results (some rules missing) is not caught, only an empty one; Policy must write every rule of its stage. Seven existing tests needed a passing HARD result in their setup because they approved with no policy results; their assertions are unchanged.

### Saket, Mon 7 Dec (W2-SK-11 fact-unit fix, PR to be opened)
Plan (one slice, 0.25 day): (1) `case_facts.py` converts `CASH_DEPOSIT_SHARE` (BPS int) exactly to a ratio and accepts only the BPS unit; (2) tests: boundaries 0, 2500, 4000 pass, 4001 and 10000 fail, a RATIO unit gives no fact, scenarios A, B, C through the real graph give `POL-CSH-001` PASS value 0; (3) list every fact and its metric unit (in the test docstring and PR body). Done when: `POL-CSH-001` is never UNKNOWN on A, B, C.
Done: all three. Measured before the fix (probe): the rule was UNKNOWN on A, B, C; after: PASS on all three (0 bp, status OK, PARTIAL, OK).
Evidence: `make check`: import-linter `Contracts: 5 kept, 0 broken`, `2961 passed, 5 xfailed in 168.63s`. The new tests fail without the fix (9 failures).
Found while checking units: `POL-UDY-001` (HARD) is UNKNOWN on clean scenario A, not for a unit reason: `UDYAM_VALID` is INCONCLUSIVE `MISSING_INPUT` (no Udyam record parsed yet). `POL-RSK-001` FAILs on A in my probe because the risk assessment was not usable on that base. Both are for their owners (Intake, Rishith) and are not touched here.
Reviews done (read-only, comments for the human to post): #107 against my side of the contract (details in chat: Challenger not yet wired in `_resolve`, my checklist sends no OBJECTION message so the re-route loop never triggers from it); CCR-006: agree, no change for Policy, Challenger or CAM.
Next: W2-SK-05 CAM Writer.
Not verified: INFLOW_CONCENTRATION is still not read by `case_facts.py` (R-SW-10, separate change).
