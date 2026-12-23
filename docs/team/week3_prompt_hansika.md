# WEEK 3 PERSONAL PROMPT (v2): HANSIKA (ingestion ports, Intake through `ctx.ingest`)

Paste `MASTER_PROMPT.md` (not in this repository) first, then this whole file, then say: "I am Hansika."
Where this file and `docs/team/BOARD.md` disagree, the board wins once section 8 carries the Week 3 plan; until then `docs/team/week3_plan.md` wins. This version replaces the first Week 3 prompt.

## State of the repo (read this first)
- On Mon 14 Dec 2026 the repository history was cleaned. If you cloned before that evening, delete your clone and re-clone, then create every branch from `origin/integration`. Never push to an old branch name. Quick check: `git log --oneline -5 origin/integration` shows merge commits for PRs #187, #188 and #189.
- Your coding tool must not add attribution to commits or PR text. Before every push run `git log -10 --format=%B | grep -i -E "co-authored|generated with"`. It must print nothing. If it prints something, fix your tool setting first and do not rewrite anything already pushed; tell Nikhil.
- `ruff` also formats Python code blocks inside Markdown files. Run `ruff format` on any `.md` you change that contains a code block.
- Never write a literal password, key or token in a test or a doc, not even a made-up one: GitGuardian flags it. Use the existing `synthetic_key` helper in the tests.
- One known flaky test: `tests/orchestrator/test_worker_process.py::test_sigterm_on_an_idle_worker_exits_0` can fail with "worker never printed 'worker started'" on a loaded machine. Until Nikhil's fix PR is merged: if it is the only failure in `make check`, run `make check` once more and say so in the PR. Do not edit that test.
- `make check` takes 11 to 17 minutes. Run one at a time on your machine.

## Your mission this week
Make the first step of the live demo real: a PDF uploaded through the router reaches the real Intake agent through `ctx.ingest`, with store-backed ports. Today the router answers 503 because three ports have no implementation. Your scanner (#152) and upload service (#154) are already merged, so your list is shorter than the board's 6.25 days.

## Read before you start
- `MASTER_PROMPT.md` (not in this repository), `docs/team/week3_plan.md`, `docs/team/BOARD.md` section 8.
- The ingestion port definitions (`IngestionWriter` with 6 methods, `OriginalFileStore`, `StatementContextProvider`) and the upload router (the 503 path), under `src/saakshya/ingestion/` and `src/saakshya/api/`.
- The store repositories you will reuse (evidence, bank statement, parsed document) and `0001_init.sql` under `src/saakshya/store/`.
- `src/saakshya/orchestrator/graph.py` (where `ctx` is built) and the Intake agent.
- ADR 0004 (the graph has no checkpointer; reruns must be safe) and the import-linter contract `ingestion-ports-only`.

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
**Row 1. Child-runner test (Wed 16 Dec).** Run your E-UPL-004 child-runner test (red once on `11a5cdc`, never explained) at least 20 times in a row and report the pass count and any message. If it flakes, find the cause and fix or document it before you build on it.

**Row 2. Migration 0005 design note (Thu 17 Dec 12:00, short docs PR for Nikhil).** Which tables the ports need (profiles, scan signals, the document checkpoint), checked column by column against `0001_init.sql`, and exactly which rows each port writes. Nikhil approves the note before you write the migration.

**Row 3. The three ports and the hook (Wed 16 to Fri 18 Dec; PR open Fri 18 Dec 17:00; merged by Mon 21 Dec 12:00).** It also clears R-HK-10 and R-HK-11 (the upload 503). Important design rule: the `ingestion` package never imports the store (`ingestion-ports-only`), so the adapters live in `store/`.
Suggested subtasks, riskiest first: (a) the `ctx.ingest` hook in `graph.py` for Intake only (that one hook only; Nikhil reviews as Tier 1) with a fake port, to prove the wiring; (b) `IngestionWriter` as a store adapter using the existing repos, with idempotent writes (the same PDF twice gives the same ids and no extra rows); (c) migration 0005 after Nikhil's approval; (d) `OriginalFileStore`: content-addressed, root directory from config or environment, no file names in logs; (e) `StatementContextProvider`: a stop-gap that derives holder key, role and account type from the seeded bundle (R-HK-06); (f) the router stops returning 503; (g) tests: Intake through `ctx.ingest` on scenarios A, B and C with the real ports; same PDF twice; a worker killed after the rows and before the checkpoint re-parses with no change; (h) PR.

**Row 4. From Mon 21 Dec.** W3-HK-03 classification, W3-HK-06 evidence router, R-HK-09 decision (an encrypted statement unlocked but not parsed later), upload hardening, R-HK-04 compose `init: true`. Give sizes in your acknowledgement; the plan did not have them.

## Not built
OCR (W4-HK-01) and extra layouts (W4-HK-02): decision Mon 21 Dec, recommended not built; the deck says "designed, not built" and the demo uses text PDFs.

## Nothing waits on you for
`nic_code`, Udyam evidence ids and the sector mapping: those are Nikhil's generator batch and Saket's policy change.

## Rules specific to your work
1. Never correct a number. A balance break is a finding with its row.
2. No document content, names, amounts, file names or passwords in any log line.
3. Real account numbers stay forbidden until the HMAC scheme exists (the J2 gate).
4. `store/` is Nikhil's; expect a Tier 1 review. Do not edit `contracts/`, the generator or other people's agents.
5. If row 3 is more than a day late on Thu 17 Dec 18:00, say so; the demo then uses seeded documents and the deck says so.

## Definition of done for row 3
A PDF posted to the upload endpoint produces real evidence and bank-statement rows through the real Intake agent for A, B and C; a second identical upload changes nothing; the kill-point test passes; the 503 is gone; the import-linter contracts pass; the PR description shows the pasted test output.

## First action
Run the start-of-session checklist (MASTER_PROMPT 6.1), post the acknowledgement with your work list and honest estimates for rows 3 and 4, then start row 1.
