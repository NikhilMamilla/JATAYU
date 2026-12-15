# W2-RS-08: two open scorecard questions, for decision on Wed 9 Dec 2026
Owner: Rishith. Decide with: Nikhil and Sathwik. Status: **DECIDED Sun 6 Dec 2026 (DECISIONS_LOG entry 47 item n).**
Q1 accepted (80, scorecard 1.1.0), applied in the scorecard 1.1.0 PR (Mon 7 Dec): final hash
`f5d69ba95f5046a9085bf84fdacf0ceb5b6a1614dcba2df03edb88449901fc7a`, R4 rerun in `docs/architecture/api/spike_verdicts.md`,
T-SCR-44 moved to 80, T-SCR-44b added (the old 70 % case is INCONCLUSIVE), T-CR-13b added (the decision's condition: A and C
score with every factor present). Q2 decided as proposed below: an EXACT cycle is CRITICAL (cap E), a POSSIBLE match is at
most MEDIUM; Sathwik implements it in the Fraud agent (W2-SW-07), no scorecard change.
The text below is the proposal as written on Sun 6 Dec (scorecard then `SAAKSHYA_MSME` 1.0.0, hash `83aef9d3e0fd36a7...`). All
numbers are SYNTHETIC.

## Q1 (P12): raise `min_scored_weight_pct` from 70 to 80?
**Why it is asked.** R4 profile P12 (no bureau score, no DSCR, no GST ratio) is graded C with 30 % of the points missing,
because 70 % present is exactly the threshold (inclusive). Missing factors score 0, so the grade is conservative, but
whether to grade at all with that much missing data is a policy question (scorecard_design.md section 12, question 1).

**Measured effect** (Sun 6 Dec 2026, dev container; scratch script, not committed; the 80 % card is an in-memory copy):
| Set | At 70 (today) | At 80 |
|---|---|---|
| R4 profiles P01..P18 | Week 1 grades | **only P12 changes: C -> INCONCLUSIVE**; the other 17 are unchanged |
| P01 (strong) with any **one** standard-card factor missing | A | A (unchanged for all 11 factors; the largest, `BUREAU_SCORE`, leaves exactly 80 %) |
| P01 with **two** factors missing whose points total more than 20 | B | INCONCLUSIVE (13 pairs, e.g. no bureau score and no ABB) |
| Thin-file card | graded down to 70 % | needs 80 %: missing ABB (20) plus any other factor no longer grades |

**Proposal: accept 80.** One missing factor still grades (missing scores 0, never imputed); two large gaps no longer
produce a grade that looks like a real assessment. An INCONCLUSIVE grade blocks through Policy's "risk grade available"
rule (Saket's fix, Nikhil's answer of Sun 6 Dec), so the officer is told data is missing instead of seeing a C.

**Side finding (no change proposed):** a strong applicant with **no bureau score at all** still grades A at 80 %, because
the remaining 80 points are all present and full. Requiring `BUREAU_SCORE` through a knock-out is not proposed: the same
knock-out would make every thin-file case INCONCLUSIVE. If the team wants a cap here, the cleaner option is a separate
rule in Policy, not in the scorecard.

**If accepted, what changes (one PR, Rishith):** `config/scoring/scorecard_v1.yaml` `min_scored_weight_pct: 80` and
`version: "1.1.0"`; the new hash (with only the threshold changed it is `9161868063ac6136...`; the version bump changes it
again, the PR states the final value); `SCORECARD_V1_HASH` in `agents/credit_risk/agent.py`; the R4 table rerun; the tests
that pin 70 (T-SCR-44 and any other) updated in the same PR. **Coordination:** Nikhil's `load_scorecard()` (due Wed 9 Dec)
pins `SCORECARD_V1_HASH`; the change should land before or together with it, so the worker never pins the old hash.
**If rejected:** nothing changes; this note records why, and P12 stays a documented known behaviour.

## Q2 (R-RS-02): which severity does the Fraud agent emit for circular trading?
**Why it is asked.** The scenario B label says `CIRCULAR_TRADING` `min_severity: HIGH`; the plan expected CRITICAL.
The scorecard caps HIGH at D (`CAP_HIGH_FRAUD`) and CRITICAL at E (`CAP_CRITICAL_FRAUD`) (R4 P09, P10). The demo line
depends on which one.

**Proposal (Sathwik decides, he owns the Fraud agent):**
- An **EXACT** cycle (`match_level == "EXACT"`): **CRITICAL**, so the grade caps at E. This matches the plan, the demo line
  "strong profile, capped E by circular trading", and R-SW-01 answer (2) (one level higher when a round-trip sits on the
  same credits, cap CRITICAL).
- A **POSSIBLE** party match: the contract already caps it at MEDIUM (decision A4), so it never caps the grade; the
  officer sees it as an objection.
- The B label needs no edit: CRITICAL satisfies `min_severity: HIGH`.
- No scorecard number changes for Q2, so no hash change.

**Note for the demo:** B can only show the cap once its non-bank documents exist (W2-SW-12, due Fri 11 Dec). Until then the
agent grades B INCONCLUSIVE (no KYC, Udyam, bureau or application), which still blocks; the cap itself is proven on A's
documents with an injected, labelled fraud finding (test T-CR-14).

*Note (15 Dec 2026): from generator 0.6.0 scenario B carries A's non-bank documents; this text describes 0.5.0.*

## Record
After the Wednesday decision: one line each in the requests table (section 7 of BOARD.md) and an entry in
`docs/architecture/DECISIONS_LOG.md` (Nikhil's file; written by him or with his OK).
