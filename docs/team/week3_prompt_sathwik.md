# WEEK 3 PERSONAL PROMPT (v2): SATHWIK (Structuring planner, T-FRA-21, GST-3B and financial-statement parsers)

Paste `MASTER_PROMPT.md` (not in this repository) first, then this whole file, then say: "I am Sathwik."
Where this file and `docs/team/BOARD.md` disagree, the board wins once section 8 carries the Week 3 plan; until then `docs/team/week3_plan.md` wins. This version replaces the first Week 3 prompt.

## State of the repo (read this first)
- On Mon 14 Dec 2026 the repository history was cleaned. If you cloned before that evening, delete your clone and re-clone, then create every branch from `origin/integration`. Never push to an old branch name. Quick check: `git log --oneline -5 origin/integration` shows merge commits for PRs #187, #188 and #189.
- Your coding tool must not add attribution to commits or PR text. Before every push run `git log -10 --format=%B | grep -i -E "co-authored|generated with"`. It must print nothing. If it prints something, fix your tool setting first and do not rewrite anything already pushed; tell Nikhil.
- `ruff` also formats Python code blocks inside Markdown files. Run `ruff format` on any `.md` you change that contains a code block.
- Never write a literal password, key or token in a test or a doc, not even a made-up one: GitGuardian flags it. Use the existing `synthetic_key` helper in the tests.
- One known flaky test: `tests/orchestrator/test_worker_process.py::test_sigterm_on_an_idle_worker_exits_0` can fail with "worker never printed 'worker started'" on a loaded machine. Until Nikhil's fix PR is merged: if it is the only failure in `make check`, run `make check` once more and say so in the PR. Do not edit that test.
- `make check` takes 11 to 17 minutes. Run one at a time on your machine.

## Your mission this week
You wrote the EMI and max-principal kernels. This week you turn them into the pure function that decides a loan structure, the Structuring planner, and you fix one test setup that is due tomorrow. After that, two parsers. Numbers come only from `kernel/`, never from your own arithmetic.

## Read before you start
- `MASTER_PROMPT.md` (not in this repository), `docs/team/week3_plan.md`, `docs/team/BOARD.md` section 8.
- `docs/architecture/structuring/planner_interface.md` (Nikhil's interface note, with properties P1 to P14) and the Structuring design document in the same folder (run `ls docs/architecture/structuring/` to find it; it is called `structuring_design.md`). The note is authoritative; if anything in this file disagrees with the note, the note wins.
- `tests/fraud/test_fraud_findings.py` (T-FRA-21 and `_graph_run`) and the G2b replacement test `test_t_fra_21_replacement_scenario_b_case_ends_blocked`.
- `src/saakshya/kernel/` (the formulas you will call), `src/saakshya/contracts/` (`LoanProposal`, `ProposalScenario`, the binding-constraint enum), `src/saakshya/agents/structuring/`.
- Hansika's parser guide (PR #134) before the parsers.

## How you work: autonomous, careful, in small verified steps
You are expected to finish your rows yourself. Do not stop at a plan, and do not ask permission for anything you can undo. Decide, write the assumption down, and go on.

A. Plan first (at most 30 minutes, before any code). Read everything under "Read before you start". For each row write a work list of subtasks, each at most half a day, with: the acceptance test, the files it touches (yours only), what it depends on, and the most likely way it goes wrong. Put the riskiest or most blocking subtask first. Post this list in your acknowledgement, with an honest estimate in days for each row. Change the list when you learn something, and say so; never change it silently.
B. Before each subtask, think in three passes before you write code: (1) what must always be true (the invariants); (2) which inputs are strange, missing or hostile; (3) what test would fail if the code were wrong. Write that test first, watch it fail for the right reason, then write the code. If something surprises you, find out why before you work around it.
C. Work loop: one branch per row, named `feat/<yourname>-<topic>`, `test/<yourname>-<topic>` or `docs/<yourname>-<topic>`, always from `origin/integration`. Small commits with plain messages. Run the targeted tests after each subtask. Run `make check` once before you open the PR.
D. Review your own diff as a reviewer before every PR. Check: only files you own changed; no float in money code; no name, amount, file content or password in a log line; no test weakened, skipped or loosened; error codes only from the catalogue; every claim in the description is backed by pasted command output.
E. Open the PR against `integration`. The description has: what changed and which row; how you tested it (pasted output of the targeted tests and the `make check` summary line); the assumptions you made; what you did not do; the risks. Do not merge or approve; only Nikhil merges.
F. Stop and ask Nikhil in the group (one short message: the options and your recommendation) only if: the work needs a change to `contracts/` or to a file you do not own; a test would have to be weakened; the interface you were given is unclear or contradicts the code; you have been stuck for an hour with no new idea; or a deadline will be missed. Otherwise keep going.
G. If you will be late, say so at once and use the fallback in your section. Late by an hour: tell the group. Late by a day on a P0 row: a 15-minute call with Nikhil that evening. Never wait silently.
H. Every day by 21:00, post a status block: done today (with PR numbers), doing next, blocked, risk, and your honest percent for each row.
I. Claim only what runs. Every claim in a PR, a status block or a slide is marked WORKING, STUB or PLANNED.
J. Hard rules for everyone: no force push, no history rewrite, no deleting branches or tags, no change to `contracts/` without a CCR, no editing another person's files without asking, no AI attribution anywhere.

## Your rows, in order
**Row 1. T-FRA-21 (due Tue 15 Dec 12:00).** Change the setup of `_graph_run` in `tests/fraud/test_fraud_findings.py` so the graph run gets the real policy bundle. The assertion text stays byte-identical, and the xfail marker comes off in the same PR. Subtasks: (a) read `_graph_run` and the G2b replacement test, and find how the replacement test gets the Policy agent a bundle (`make_run(bundle)` is registered when a bundle is passed); (b) show that the old setup fails as expected and the new setup passes, with pasted output; (c) PR, with the diff of the assertion lines in the description to prove they did not change. Do not touch the replacement test.

**Row 2. Structuring planner (Wed 16 Dec to Thu 17 Dec 18:00, PR open).** New file `src/saakshya/agents/structuring/planner.py`: a pure function `plan(inputs, formulas) -> Plan`. Integer paise only, no store, no LLM, no I/O, no `ctx.policy`, money only through `ctx.formulas` (the formula port). The agent glue, the mapping into the contract and the `sanctionable` flag are Nikhil's (steps 4 to 8); you deliver the planner and its tests.
The algorithm (from the design): grade missing gives no structure (reason RISK_INCONCLUSIVE); capacity INCONCLUSIVE gives none (CAPACITY_INCONCLUSIVE); capacity at or below zero gives none (CAPACITY_NOT_POSITIVE); the candidate amount is the smallest of the requested amount, the policy maximum and the capacity, ties named in the order POLICY_CAP, DSCR_CAPACITY, REQUESTED; round down to the rounding unit; below the effective minimum amount (the larger of the minimum ticket and one rounding unit), handled as below the minimum ticket: try the next longer allowed tenure (an extended tenure offers only the effective minimum amount, D-ST-1), else no structure (MIN_TICKET).
Decisions (final):
- D-ST-1: Candidates are the allowed tenures in ascending order, at or below the requested tenure. If the requested tenure is below the smallest allowed one, use the smallest allowed tenure; this shows in the scenario's tenure field, not as a binding. If none of those tenures reaches the effective minimum amount `max(min_ticket_paise, rounding_unit_paise)`, extend upward one allowed tenure at a time, up to the longest allowed one. An extended tenure (above the requested one) offers only the effective minimum amount. The extension stops at the first allowed tenure above the requested one where that amount is feasible: the DSCR capacity and the policy cap allow at least that amount, and the requested amount is at least that amount. If the requested amount is below the effective minimum amount, no tenure works: `NONE_FEASIBLE` with reason `MIN_TICKET`. A scenario that uses a tenure above the requested one must be visible in the scenario (its tenure and label; there is no flag field, D-ST-4).
- D-ST-2: Take the largest feasible amount among the candidates; ties go to the shortest tenure. "No worse than the requested one" holds by construction. The extension rule of D-ST-1 applies only when none of those tenures (at or below the requested one) reaches the effective minimum amount.
- D-ST-3: With no structure the proposal's `binding_constraint` is `NONE_FEASIBLE` (amount 0, EMI 0, `sanctionable` False). Reason codes are returned in the planner's `Plan` as information only: the agent carries them in `AgentOutput.missing`, nothing reads them and the store keeps none. This is a known limit; a possible later fix, on the hardening list, is that `CHK_AGENT_INCONCLUSIVE` reads the Structuring status. The REQUESTED scenario's `binding_constraint` shows why the request failed: `MIN_TICKET`, `DSCR_CAPACITY` or `POLICY_CAP`. The reason set is closed: `RISK_INCONCLUSIVE`, `CAPACITY_INCONCLUSIVE`, `CAPACITY_NOT_POSITIVE`, `MIN_TICKET`, `FORMULA_INCONCLUSIVE`. A formula that returns INCONCLUSIVE gives `FORMULA_INCONCLUSIVE`, never a guess. Policy writes `NO_FEASIBLE_STRUCTURE` for every proposal whose binding is `NONE_FEASIBLE`. Exception (section 12): when the grade or the capacity is inconclusive and no other failure reason applies, the REQUESTED scenario's binding is `NONE_FEASIBLE`, not `MIN_TICKET`, `DSCR_CAPACITY` or `POLICY_CAP`; amount and tenure are the requested ones; when only the capacity is inconclusive it carries the grade's rate and `EMI_AMORT` of the requested amount and tenure (0 if that formula is INCONCLUSIVE); when the grade is missing, rate 0 and EMI 0.
- D-ST-4: There is no flag field; a difference is visible in the scenario's tenure and label. `TENURE_LIMIT` is a scenario's binding only when the requested tenure was above the longest allowed one and `DSCR_CAPACITY` would otherwise bind; otherwise the tie-order value (`POLICY_CAP`, `DSCR_CAPACITY`, `REQUESTED`) stays. The contract spelling is `REQUESTED`.
  - REQUESTED: the requested amount and tenure evaluated exactly, shown even if infeasible.
  - RECOMMENDED: the algorithm's result.
  - Property test P9 (section 7): the CONSERVATIVE EMI is at most the RECOMMENDED EMI.
- D-ST-5: The list is REQUESTED, RECOMMENDED, CONSERVATIVE, in that order, never more than 3. CONSERVATIVE is the same amount at the next longer allowed tenure, else one rounding unit lower at the same tenure, else omitted. A candidate whose amount would be below the effective minimum amount is omitted. With no structure the list is only REQUESTED, and REQUESTED binds `REQUESTED` when feasible. Property tests P10 (no structure implies amount 0, `sanctionable` False, binding `NONE_FEASIBLE` and a list of only REQUESTED) and P11 (order and labels); P12 covers the binding values.
- Effective minimum amount: `max(min_ticket_paise, rounding_unit_paise)`. A candidate whose rounded amount is below it is handled as below the minimum ticket: try the next longer allowed tenure (an extended tenure offers only the effective minimum amount, D-ST-1), else `NONE_FEASIBLE` with reason `MIN_TICKET`. Property test P13: no feasible amount is ever below the effective minimum.
- D-ST-6 (15 Dec): an extended tenure offers only the effective minimum amount (D-ST-1); this keeps P5 true.
- D-ST-7 (15 Dec): a requested tenure below the smallest allowed one is replaced by the smallest allowed tenure, which is the base candidate, not an extension; it offers the full feasible amount; D-ST-6 extension rules apply only above it.
- Inconclusive grade or capacity with no other failure reason: the REQUESTED scenario's binding is `NONE_FEASIBLE` and the reason code is in `reasons`; no EMI is invented beyond the rule in section 12.
- `max_scenarios` below 3 drops only CONSERVATIVE (P11 keeps REQUESTED and RECOMMENDED); a value below 2 is a policy-bundle fault.
Suggested subtasks: (a) read the note, the design and the contracts, and write the types; (b) single-tenure feasibility (cap, capacity, requested, rounding); (c) minimum ticket and tenure extension; (d) tenure choice (D-ST-2); (e) scenarios (D-ST-5); (f) no-structure cases and reasons (D-ST-3); (g) the property tests P1 to P14 from the note, none dropped, plus example cases whose expected numbers you take from the kernel (the design's worked example is approximate: the exact EMI rounds up, so check the exact figure with the kernel and do not copy the design's number); (h) PR. Out-of-range or INCONCLUSIVE inputs give no structure with a reason, never a guess.

**Row 3. GST-3B and financial-statements parsers (Thu 17 to Mon 21 Dec).** A parser for each, each with a minimal PDF renderer for tests, on Hansika's parser guide. Never repair a number; a break is a finding.

**Row 4. R-SW-10 and W3-SW-03 with Saket (by Tue 22 Dec 18:00).** Payer names and `INFLOW_CONCENTRATION`. It moves scenario B's soft concentration result and the demo numbers, so it needs Nikhil's written OK first and must land before the numbers freeze.

**Row 5. Accuracy report (W2-SW-11), then the chaos suite (W3-SW-02).** Week 4. The chaos suite needs Nikhil's list of kill points.

## What you need from others
- Nikhil's planner note is already in the repo. If any part of it is unclear, ask him; do not guess an interface.
- Nikhil reviews the planner as Tier 1. If it is not in review by Thu 17 Dec 18:00, Nikhil takes it back; tell him early if you will miss that.
- Row 3's parsers feed real uploads only; the seeded demo does not wait on them.

## Not yours, not built
GST-1 and ITR parsers and the ITR reconciliation are not built (the claim is "GST-3B and bank reconciliation only"). Do not edit `contracts/`, the store, the generator or other people's agents.

## Definition of done for row 2
All of P1 to P14 pass as tests; the planner has no import from the store, the LLM or `ctx.policy`; amounts are integers; `make check` is green or shows only the known flaky test, rerun once; the PR description lists each decision D-ST-1 to D-ST-7 with the test that proves it.

## First action
Run the start-of-session checklist (MASTER_PROMPT 6.1), post the acknowledgement with your work list and honest estimates (include the sizes of rows 4 and 5, which the plan did not have), then start row 1: it is due before noon tomorrow.
