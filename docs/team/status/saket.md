# Saket: status blocks (from Mon 7 Dec 2026; newest at the bottom; format in MASTER_PROMPT 13.1)

### Saket, Mon 7 Dec (W2-SK-10, PR to be opened)
Plan (one slice, 0.5 day): (1) `store/decisions.py`: zero policy results counts as UNKNOWN and gives `E-DEC-006` for APPROVE only; (2) hand-seeded test cases get one passing HARD result through one shared helper (setup only, no assertion edited); (3) three new tests (blocked, all-PASS still approves, REJECT unaffected). Done when: a run with zero results and APPROVE returns `E-DEC-006`; all existing decision tests pass with unchanged assertions.
Done: all three. Tier 1 store change, needs Nikhil's review.
Evidence: `make check`: mypy `Success: no issues found in 183 source files`, import-linter `Contracts: 5 kept, 0 broken`, `2680 passed, 1 xfailed in 85.41s`.
Not verified / limits: the store holds no rule list, so a PARTIAL set of results (some rules missing) is not caught, only an empty one; Policy must write every rule of its stage. Seven existing tests needed a passing HARD result in their setup because they approved with no policy results; their assertions are unchanged.
