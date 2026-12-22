# CCR-007: `POL-FRD-001` is missing from `RULE_CODES`
Requested by: Nikhil   Date: Mon 21 Dec 2026   Needed by: before gate G4 (Fri 25 Dec 2026)

Status: **APPROVED 21 Dec 2026 (Nikhil, DECISIONS_LOG 71).** The change is made by the Tier 1 PR that carries this status line (one id added, `CONTRACT_VERSION` not bumped, guard test added).

## What I need changed in contracts
Add one id to `RULE_CODES` in `src/saakshya/contracts/codes.py` (line 126 on `integration`): `POL-FRD-001`. The set goes from 14 to 15 ids. No new code kind, enum value, field or error code. Whether an additive registry value bumps `CONTRACT_VERSION` (now 1.3.0) is Nikhil's call; I propose it does not.

## Why (which requirement / failure mode)
- The shipped policy file `config/policy/lending_policy_v1.yaml` has 15 rules. `POL-FRD-001` (HARD, fact `FRAUD_CRITICAL_COUNT` EQ 0, `on_unknown: FAIL`, severity on fail CRITICAL, clause POL-3.6) was added by W2-SK-12 after CCR-002 item 8 listed 14.
- `RULE_CODES` still lists the 14 (`codes.py:126-141`). So `validate_code("rule", "POL-FRD-001")` is `False` today.
- `RULE_CODES` is not enforced on `PolicyRule.rule_id` (the policy file is versioned data, `contracts/policy.py:8-10`). Its docstring says it is used by a test that proves the shipped file's ids are all registered. Today the only test that touches it, `tests/contracts/test_codes_errors.py:60-80`, compares the set to a hand-written list of 14; it does not read the shipped file. So nothing fails when the file and the registry disagree. They disagree now, and no test says so.
- Scenario B's block rests on this rule (POL-FRD-001 HARD FAIL, grade E, APPROVE refused). A registry that omits it is a documentation gap that a later use of `validate_code("rule", ...)` would turn into a refusal.

## Proposed type or signature
| Item | Proposal |
|---|---|
| Registry | `RULE_CODES` gains `"POL-FRD-001"`; the docstring says "15 shipped v1 policy-file ids" |
| Enforcement | unchanged: still not enforced on `PolicyRule.rule_id` |
| Guard test | new: every `rule_id` in the shipped policy file is in `RULE_CODES`, and every id in `RULE_CODES` is in the shipped file (both directions), so the two cannot drift again |

## Effect on the approval gate
None. The gate reads `PolicyResult` rows (`store/decisions.py`); it never calls `validate_code("rule", ...)`. `POL-FRD-001` already fails closed (`on_unknown: FAIL`) and already blocks APPROVE with E-DEC-006 on B. No rule, threshold, severity or error code changes.

## Tests (written first)
1. `RULE_CODES` equals the 15 ids (update `test_codes_errors.py`; this fails before the change).
2. `validate_code("rule", "POL-FRD-001")` is `True`; `validate_code("rule", "ANYTHING")` stays `False`.
3. New: the set of `rule_id` in the shipped policy file equals `RULE_CODES`.
4. Contract snapshot tests: re-check that no model snapshot changes (the registry is a plain set, not a model field).
5. Scenario B still ends blocked (T-FRA-21) and A and C are still approvable.

## Who else is affected
- Nikhil: the contract change, Tier 1 review.
- Saket (Policy owner): confirms the 15 ids; adds test 3 next to `test_shipped_policy.py`.
- Everyone else: no change.

## Nikhil's decision (accepted / changed / rejected) and date
Accepted as proposed, Mon 21 Dec 2026 (DECISIONS_LOG 71). `CONTRACT_VERSION` stays 1.3.0: an additive registry value changes no model, field or error code.
