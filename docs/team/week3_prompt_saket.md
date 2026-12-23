# WEEK 3 PERSONAL PROMPT (v2): SAKET (policy sector map, LLM port, Challenger layer 2, CAM rewording)

Paste `MASTER_PROMPT.md` (not in this repository) first, then this whole file, then say: "I am Saket."
Where this file and `docs/team/BOARD.md` disagree, the board wins once section 8 carries the Week 3 plan; until then `docs/team/week3_plan.md` wins. This version replaces the first Week 3 prompt.

## State of the repo (read this first)
- On Mon 14 Dec 2026 the repository history was cleaned. If you cloned before that evening, delete your clone and re-clone, then create every branch from `origin/integration`. Never push to an old branch name. Quick check: `git log --oneline -5 origin/integration` shows merge commits for PRs #187, #188 and #189.
- Your coding tool must not add attribution to commits or PR text. Before every push run `git log -10 --format=%B | grep -i -E "co-authored|generated with"`. It must print nothing. If it prints something, fix your tool setting first and do not rewrite anything already pushed; tell Nikhil.
- `ruff` also formats Python code blocks inside Markdown files. Run `ruff format` on any `.md` you change that contains a code block.
- Never write a literal password, key or token in a test or a doc, not even a made-up one: GitGuardian flags it. Use the existing `synthetic_key` helper in the tests.
- One known flaky test: `tests/orchestrator/test_worker_process.py::test_sigterm_on_an_idle_worker_exits_0` can fail with "worker never printed 'worker started'" on a loaded machine. Until Nikhil's fix PR is merged: if it is the only failure in `make check`, run `make check` once more and say so in the PR. Do not edit that test.
- `make check` takes 11 to 17 minutes. Run one at a time on your machine.

## Your mission this week
First remove one of the three things that keep scenarios A and C from being approvable: POL-SEC-001 is UNKNOWN because `SECTOR_CODE` is never present, and a HARD rule with an unknown fact blocks. Then the LLM layer, which is advisory only: the demo never depends on a model.

## Read before you start
- `MASTER_PROMPT.md` (not in this repository), `docs/team/week3_plan.md`, `docs/team/BOARD.md` section 8 and DECISIONS_LOG entry D-W3-6 (the `sector_map` decision).
- `config/policy/lending_policy_v1.yaml` (POL-SEC-001: HARD, fact `SECTOR_CODE`, operator NOT_IN, `[ARMS, CRYPTO, GAMBLING, SPECULATIVE_TRADING]`, `on_unknown: FAIL`).
- `src/saakshya/kernel/policy/schema.py`, `validate.py`, the hash code, and `case_facts.py` (yours; it says `SECTOR_CODE` is never present).
- `tests/kernel/policy/` including `test_shipped_policy.py` and `test_hash.py`.
- The Challenger checks and the CAM writer you built in Week 2.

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
**Row 1. SEC design note (Wed 16 Dec 12:00, docs-only PR for Nikhil).** Cover: how each of the four blocked classes maps to NIC codes, checked against the real NIC list and not written from memory (cite the source you used); how a class with no NIC code (CRYPTO may be one) is handled; the `sector_map` shape (a new top-level key in `lending_policy_v1.yaml`, quoted string keys that are NIC division prefixes, values matching `^[A-Z0-9_]{1,64}$`, longest-prefix lookup); the validator `_validate_sector_map` (key length 2 to 5 digits, value pattern, and that every threshold code is present as a map value); the schema entries in `RawPolicyFile` and `PolicyBundle`; and the effect on `policy_hash` (it changes; no test pins a literal hash; cases pin the hash per run).

**Row 2. Implement the sector map (Thu 17 to Fri 18 Dec),** after Nikhil approves the note and his generator batch (`nic_code` with an evidence id) is merged. Subtasks: (a) schema and validator with tests; (b) `build_pre_structuring_facts` takes a `sector_map`, and `make_run` passes the bundle's map; (c) longest-prefix match from the Udyam `nic_code`, setting `SECTOR_CODE` only on a hit (a miss stays UNKNOWN and blocks); (d) tests: validator, `case_facts`, and new cases in `test_shipped_policy.py` and `test_hash.py`; (e) PR. A change to the schema is Tier 1 for Nikhil.

**Row 3. R-SW-10 and W3-SW-03 with Sathwik (by Tue 22 Dec 18:00).** `INFLOW_CONCENTRATION` from payer names. It moves scenario B's soft concentration result and the demo numbers, so it needs Nikhil's written OK and must land before the numbers freeze.

**Row 4. LLM items, in this order (from Fri 18 Dec).** W3-SK-04 budgeted `LLMPort` per agent with cache and call log (about 1.5 days); the Ollama client and prompt registry (W2-SK-07); re-ask and replay (W2-SK-08); then W3-SK-01 Challenger layer 2, W3-SK-02 CAM rewording, W3-SK-03, the Policy Step 9 wording, and the model benchmark with Sathwik's GPU numbers. Give sizes for W3-SK-01 to 03 in your acknowledgement; the plan did not have them.

## Cut order if the week runs over
W3-SK-03 first, then Challenger layer 2 and CAM rewording, then the Ollama and replay items. Never cut rows 1 and 2. Claim an LLM feature only if it is built and tested.

## Rules specific to your work
1. Hard rules run in code on exact values. A model objection stays advisory, capped at MEDIUM, and is dropped if it cites evidence that is not in the case. Nothing here changes that.
2. The loader fails closed: an invalid bundle means the worker refuses to start.
3. `case_facts.py` stays yours; the generator and `contracts/` stay Nikhil's. Contract change: write a CCR.

## Definition of done for row 2
A real or seeded Udyam `nic_code` for a normal manufacturing enterprise sets a sector code that is not blocked, so POL-SEC-001 passes; a code under a blocked class fails; a missing or unmapped code stays UNKNOWN and blocks; an invalid map stops the loader; the hash tests pass with the new key.

## First action
Run the start-of-session checklist (MASTER_PROMPT 6.1), post the acknowledgement with your work list and honest estimates, then start row 1 (due Wed 16 Dec 12:00).
