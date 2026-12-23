# WEEK 3 PERSONAL PROMPT (v2): RISHITH (API test for G2b, evidence and audit viewers, parsers, upload screen)

Paste `MASTER_PROMPT.md` (not in this repository) first, then this whole file, then say: "I am Rishith."
Where this file and `docs/team/BOARD.md` disagree, the board wins once section 8 carries the Week 3 plan; until then `docs/team/week3_plan.md` wins. This version replaces the first Week 3 prompt.

## State of the repo (read this first)
- On Mon 14 Dec 2026 the repository history was cleaned. If you cloned before that evening, delete your clone and re-clone, then create every branch from `origin/integration`. Never push to an old branch name. Quick check: `git log --oneline -5 origin/integration` shows merge commits for PRs #187, #188 and #189.
- Your coding tool must not add attribution to commits or PR text. Before every push run `git log -10 --format=%B | grep -i -E "co-authored|generated with"`. It must print nothing. If it prints something, fix your tool setting first and do not rewrite anything already pushed; tell Nikhil.
- `ruff` also formats Python code blocks inside Markdown files. Run `ruff format` on any `.md` you change that contains a code block.
- Never write a literal password, key or token in a test or a doc, not even a made-up one: GitGuardian flags it. Use the existing `synthetic_key` helper in the tests.
- One known flaky test: `tests/orchestrator/test_worker_process.py::test_sigterm_on_an_idle_worker_exits_0` can fail with "worker never printed 'worker started'" on a loaded machine. Until Nikhil's fix PR is merged: if it is the only failure in `make check`, run `make check` once more and say so in the PR. Do not edit that test.
- `make check` takes 11 to 17 minutes. Run one at a time on your machine.

## Your mission this week
Tomorrow's gate needs one real-worker API test from you. After that, give the officer screens that show what the system found (evidence viewer, audit viewer), and build the four parsers behind the facts you own (identity, bureau, application). The viewers come first because they depend on nobody; the upload screen waits for Hansika's ports.

## Read before you start
- `MASTER_PROMPT.md` (not in this repository), `docs/team/week3_plan.md`, `docs/team/BOARD.md` section 8.
- `tests/api/test_real_worker.py` (your file: T-API-121 A, B, C and T-API-122 are strict xfails that Nikhil's Structuring PR will flip) and the G2b section of `docs/team/BOARD.md`.
- The evidence and audit endpoints in `src/saakshya/api/`, and the web app in `web/`.
- Hansika's parser guide (PR #134) before the parsers; the identity and scorecard code you wrote in Weeks 1 and 2.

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
**Row 1. Real-worker API test (Tue 15 Dec, gate G2b at 18:00).** W2-RS-05: an API test on a case completed by the real worker, one for each of scenarios A, B and C. Subtasks: (a) read the existing tests in `tests/api/test_real_worker.py` and how the real worker is started; (b) one test per scenario asserting the case reaches the stage it should today (Structuring is still a stub, so no approval yet), with pasted output; (c) PR by Tue 15 Dec 16:00 so Nikhil can review before the gate. Do not change the five strict xfails.

**Row 2. Evidence viewer (W3-RS-02) and audit viewer (W3-RS-04) (Wed 16 to Fri 18 Dec).** Each viewer shows what the officer needs to trust a result: for evidence, the document, page and field for each finding; for the audit log, the hash chain and whether it verifies. Subtasks per viewer: the API read (use existing endpoints; if one is missing, tell Nikhil, do not edit the store), the component, the empty and error states, a test; screenshots in the PR. Demo data stays labelled DEV ONLY.

**Row 3. W3-RS-07 parsers (Wed 16 to Wed 23 Dec).** KYC, Udyam, bureau and loan-application parsers, each with a minimal PDF renderer for tests. The Udyam parser must extract `pan`, `enterprise_class` and `nic_code`, each with a field evidence id, so the real path gives the same facts as the seeded one (POL-UDY-001 and POL-SEC-001 read them). This settles R-HK-02. Subtasks: one parser at a time, Udyam first; identity checks look at structure only and never repair a value; non-ASCII is invalid.

**Row 4. Upload screen (W3-RS-03), then Credit Risk on parsed documents (W3-RS-01) (from Mon 21 Dec).** The upload screen starts only after Hansika's ports are merged (planned Mon 21 Dec 12:00).

**Row 5. ADR 0005, `layering.md`, the setup troubleshooting line (W2-RS-07).** First to be cut; hardening window at the latest.

## Heads-up
- Nikhil's Structuring PR flips T-API-121 (A, B, C) and T-API-122 in your file. He tells you first; you review the change to your file.
- Removing your adapter workarounds (W2-RS-04) moved to the hardening window; they stay and are documented.
- Status block by Tue 22 Dec 18:00. The Week 3 deck is built from the status blocks.

## Not yours, not built
Store-backed login lockout (W3-RS-06) and W3-RS-05 stay P2 (decision Mon 21 Dec). Do not edit `contracts/`, the store or other people's agents.

## Definition of done for row 3
Each parser, run on its generated PDF, returns the same facts as the seeded fixture for scenarios A, B and C, with evidence ids; a mangled file gives a finding or a refusal, never a repaired value; the identity checks keep rejecting look-alike characters.

## First action
Run the start-of-session checklist (MASTER_PROMPT 6.1), post the acknowledgement with your work list and honest estimates for every row, including the viewers, the upload screen and W3-RS-01 (the plan did not have sizes), then start row 1: it is due before tomorrow's gate.
