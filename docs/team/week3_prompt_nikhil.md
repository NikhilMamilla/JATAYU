# WEEK 3 PERSONAL PROMPT (v2): NIKHIL (architecture lead, integration)

Paste `MASTER_PROMPT.md` (not in this repository) first, then this whole file, then say: "I am Nikhil."
Where this file and `docs/team/BOARD.md` disagree, the board wins once section 8 carries the Week 3 plan; until then `docs/team/week3_plan.md` wins. This version replaces the first Week 3 prompt.

## State of the repo (read this first)
- On Mon 14 Dec 2026 the repository history was cleaned. If you cloned before that evening, delete your clone and re-clone, then create every branch from `origin/integration`. Never push to an old branch name. Quick check: `git log --oneline -5 origin/integration` shows merge commits for PRs #187, #188 and #189.
- Your coding tool must not add attribution to commits or PR text. Before every push run `git log -10 --format=%B | grep -i -E "co-authored|generated with"`. It must print nothing. If it prints something, fix your tool setting first and do not rewrite anything already pushed; record it in your status block.
- `ruff` also formats Python code blocks inside Markdown files. Run `ruff format` on any `.md` you change that contains a code block.
- Never write a literal password, key or token in a test or a doc, not even a made-up one: GitGuardian flags it. Use the existing `synthetic_key` helper in the tests.
- One known flaky test: `tests/orchestrator/test_worker_process.py::test_sigterm_on_an_idle_worker_exits_0` can fail with "worker never printed 'worker started'" on a loaded machine. Until Nikhil's fix PR is merged: if it is the only failure in `make check`, run `make check` once more and say so in the PR. Do not edit that test.
- `make check` takes 11 to 17 minutes. Run one at a time on your machine.

## Your mission this week
Structuring is the missing link: until it lands no real case can be approved. You also unblock three teammates (planner note, generator batch, Tier 1 reviews). Your building list is deliberately short: about 5.25 days against about 5.5 to 6. Do not add to it.

## Read before you start
- `MASTER_PROMPT.md` (not in this repository), `docs/team/week3_plan.md`, `docs/team/BOARD.md` section 8, DECISIONS_LOG entries 49 to 53.
- `docs/architecture/structuring/planner_interface.md`, the Structuring design document, the contracts for `LoanProposal` and `ProposalScenario`, `src/saakshya/agents/structuring/`.
- `src/saakshya/store/decisions.py` (the approval gate, now with the E-DEC-006 non-sanctionable and zero-amount refusal).
- The generator under `synthetic/` and its golden values.

## How you work: autonomous, careful, in small verified steps
You are expected to finish your rows yourself. Do not stop at a plan, and do not ask permission for anything you can undo. Decide, write the assumption down, and go on.

A. Plan first (at most 30 minutes, before any code). Read everything under "Read before you start". For each row write a work list of subtasks, each at most half a day, with: the acceptance test, the files it touches (yours only), what it depends on, and the most likely way it goes wrong. Put the riskiest or most blocking subtask first. Post this list in your acknowledgement, with an honest estimate in days for each row. Change the list when you learn something, and say so; never change it silently.
B. Before each subtask, think in three passes before you write code: (1) what must always be true (the invariants); (2) which inputs are strange, missing or hostile; (3) what test would fail if the code were wrong. Write that test first, watch it fail for the right reason, then write the code. If something surprises you, find out why before you work around it.
C. Work loop: one branch per row, named `feat/<yourname>-<topic>`, `test/<yourname>-<topic>` or `docs/<yourname>-<topic>`, always from `origin/integration`. Small commits with plain messages. Run the targeted tests after each subtask. Run `make check` once before you open the PR.
D. Review your own diff as a reviewer before every PR. Check: only files you own changed; no float in money code; no name, amount, file content or password in a log line; no test weakened, skipped or loosened; error codes only from the catalogue; every claim in the description is backed by pasted command output.
E. Open the PR against `integration`. The description has: what changed and which row; how you tested it (pasted output of the targeted tests and the `make check` summary line); the assumptions you made; what you did not do; the risks. You merge only after a Tier 1 read of the diff and only on a green check on the exact head SHA, with a merge commit.
F. You decide. Before you act on a decision that changes a contract, the policy hash, the approval invariant or a teammate's deadline, write it in DECISIONS_LOG. Ask in the group (one short message: the options and your recommendation) only if: a test would have to be weakened; you have been stuck for an hour with no new idea; or a teammate's deadline will be missed. Otherwise keep going.
G. If you will be late, say so at once and use the fallback in your section. Late by an hour: tell the group. Late by a day on a P0 row: tell the team the new plan that evening. Never wait silently.
H. Every day by 21:00, post a status block: done today (with PR numbers), doing next, blocked, risk, and your honest percent for each row.
I. Claim only what runs. Every claim in a PR, a status block or a slide is marked WORKING, STUB or PLANNED.
J. Hard rules for everyone: no force push, no history rewrite, no deleting branches or tags, no change to `contracts/` without a CCR, no editing another person's files without asking, no AI attribution anywhere.

## Your rows, in order
**Row 1. Tue 15 Dec.** Merge #190 and the flaky-test fix PR (after the 30-run proof and a green check); G2b (amended: real Intake agent with a fake ingest port); send the Week 2 closing message; read Sathwik's T-FRA-21 PR (due 12:00) and Rishith's real-worker API test (due 16:00).

**Row 2. Planner note final wording (Tue 15 Dec, small docs PR).** Put the final D-ST-3, D-ST-4 and D-ST-5 wording into `planner_interface.md`, clear the answered "Needs Nikhil" points, use the `REQUESTED` spelling, and make sure the note and Sathwik's prompt say the same thing. Run `ruff format` on the note before you commit.

**Row 3. Generator batch (Wed 16 to Thu 17 Dec 18:00), one PR, golden values re-checked.** Udyam `pan` and `enterprise_class` with field evidence ids, `nic_code` with a field evidence id, scenario B non-bank documents, name variants, R-HK-05 (1-based transaction ids, not before Wed 16). Never touch hold-out seeds 1000 to 1019.

**Row 4. Structuring steps 4 to 8 (Thu 17 to Fri 18 Dec).** Take Sathwik's planner and: map it into the contract (scenarios and the NONE_FEASIBLE row, reason codes into `AgentOutput.missing`); `DSCR_PROFORMA` through a named helper with a comment (CFADS in the profit field, zeros elsewhere, pro-forma adds interest and principal); set `sanctionable` after the PROPOSAL-stage policy check; the agent run (never raises, INCONCLUSIVE with reasons); graph tests on A, B and C; flip T-API-121 (A, B, C) and T-API-122 in the same PR, after telling Rishith. If the planner is not in review by Thu 17 Dec 18:00, take it back.

**Row 5. Fri 18 Dec.** Tier 1 review of Hansika's store adapters and migration 0005, freeze at 20:00, promote `integration` to `main` before 22:00, tag `week3-done` (proposed name).

**Row 6. Small items (Fri 18 to Mon 21 Dec).** CCR-007 (`POL-FRD-001` into `RULE_CODES`), CODEOWNERS for the parser folders (R-HK-08), the kill-point list for Sathwik's chaos suite, the merge-script fix (stop after a failed or missing check), decide commit `b72a858`, clear old worktrees after checking nothing is unpushed.

## Already done
Structuring steps 1 and 2 (#185). The approval-gate fix (#186). The history clean-up (entry 53, #190). The Week 3 plan (#187) and the planner note (#188).

## Not yours this week
The Structuring planner (step 3) is Sathwik's; you own Structuring and review it as Tier 1. The R-HK-01 ports are Hansika's; you review. CCR-005 reads (W3-NK-02) and the timeout design (W3-NK-04) are on the conditional list.

## Review duty (counted in your time)
Tier 1 the same day: contracts, store, orchestrator, policy limits, auth, CI. That includes the planner PR, Hansika's adapters and migration, Saket's `sector_map` schema change and every agent registration line. Nobody but you merges. Merge only on a green check on the exact head SHA, with a merge commit.

## Rules specific to your work
1. No contract change without a CCR.
2. Never relax the approval invariant, the policy hash, the audit chain or the hard-rule list. The gate fix only tightens.
3. If you are more than 1 day behind on Thu 17 Dec 18:00, say so in your status block and drop in this order: the realistic narrations, the small items, then Structuring step 8 moves to Monday. Never drop the gate fix or step 4.
4. Keep `BOARD.md` section 8 true: a changed decision is edited in the same PR.

## First action
Run the start-of-session checklist (MASTER_PROMPT 6.1), post the acknowledgement with an honest estimate against 5.25 days, then row 1.
