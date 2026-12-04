# Week 1 report: Nikhil (contracts, store/ledger/audit, orchestrator, synthetic data, CI)

**Status: draft, written Thu 3 Dec 2026 (night), updated Fri 4 Dec 2026 to `integration` at `52115ee`; final after the v1.0 freeze (Sun 6 Dec 12:00).** Scope: Week 1 only (Mon 30 Nov to Sun 6 Dec 2026). Thursday's facts are kept as history where they are marked so.
Scope: `docs/ai-context/NIKHIL_ROLE.md`. Branches this block: `feat/contracts-0.2.4`,
`fix/adapters-0.2.4`, `fix/start-run-guard`, `docs/week1-status-and-report` (this file).
Evidence for every line is in `docs/architecture/STATUS.md`; data shown anywhere is synthetic.
Nothing in this report that is only planned is written as done.

## 1. Completed

- Contracts v0.2.4 (CCR-002 decisions D1-D4, D6-D11; D-11b amendment): `feat(contracts): v0.2.4`
  (`a151582`), merged PR #31.
- Contracts are at **0.2.6** on `integration` today (Fri 4 Dec): 0.2.5 is PR #45 (merge `952e522`), 0.2.6 is PR #50 (merge `ed53ca5`).
- Store: `objection_blocks_approval` as the single shared predicate for RULE-vs-LLM origin
  objections, used identically by `finalize_decision`, `get_review_packet` and the API's
  `_blocking_view` (`2a6aad6`, `0de3183`, merged PR #31); a 3-site consistency test
  (`tests/store/test_objection_blocking_consistency.py`).
- Fixed Saket's three adapters (policy, structuring, CAM writer) to the 0.2.4 shape:
  `fix(adapters): align policy, proposal and CAM adapters with contracts 0.2.4` (`1c2780a`),
  merged PR #35.
- `start_run` guard (request 5d): a case not in `RUN_STARTABLE` is refused inside the same
  transaction as the run insert, so two concurrent `start_run` calls on one case cannot both
  succeed (`5a77c47`, PR #39, merged Thu 3 Dec as `1130e6c`).
- `docs/architecture/STATUS.md` row W1-06 and the Sathwik row were corrected on Thu 3 Dec from the
  stale `CONTRACT_VERSION = "0.2.2"` to `0.2.4` (PR #40). As of Fri 4 Dec contracts are at 0.2.6 on
  `integration`; the freeze as 1.0.0 is due Sun 6 Dec 12:00 and has not happened.

Friday 4 Dec 2026 (every item below is a merged PR; merge commits are in "Week 1 merged work"):

- Contracts 0.2.5 (PR #45): CCR-005 item 2 request 5a, `E-SYS-003`, `E-API-009`, `policy_hash`
  docstring. CCR-005 itself: draft PR #42, ACCEPTED PR #44.
- Contracts 0.2.6 (PR #50): new `AuditAction.RECORD_REPLACED`; new objection code
  `CHK_CAM_INSUFFICIENT_EVIDENCE` (the CAM as a whole has no single evidence id to cite). Store
  second-write rules (`docs/architecture/store.md`): identical content is a no-op; metrics, risk
  assessments, proposals, findings and policy results are replaced with one audit event per
  replaced row (`RECORD_REPLACED`; `POLICY_RESULTS_REPLACED` for policy results), only while the
  run is RUNNING; CAM versions and objections (material fields) fail closed with
  `ConflictingWriteError`. DECISIONS_LOG entries 40 and 41 (PR #50), 42 and 43 (PR #52).
- `A_clean` and scenario C clear the `DSCR_PROFORMA` HARD threshold with headroom (PR #47).
- Ollama image pinned by index digest: `ollama/ollama:0.40.19@sha256:7e8c7ba387b11b09dcce1eff1118b1ab433564ed263434a7730c209f2ee346f4` in `docker/docker-compose.gpu.yml` (PR #54).
- Ingestion scan configuration (CCR-001 Addendum C, PR #56): `min_text_height_cpt` 250,
  `min_char_width_cpt` 141, `min_contrast_x100` 117, `covered_min_pct` 28, `offpage_margin_cpt` 0.
- OCR per-page timeout (CCR-001 Addendum D, PR #59): `ocr_page_timeout_s: 30` in
  `config/app.yaml`; Hansika's `IngestLimits` mirror is PR #61.
- Checkpoint files, the first doctor matrix and the Week 1 slide outline (PR #51); the matrix
  rows of the other four members (PR #60).
- `make doctor` matrix: five of five rows show `ALL PINNED PACKAGES MATCH`, `uv.lock` sha256
  `1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e`, Python 3.12.16 in every
  container (`docs/weekly/week1/doctor_matrix.md`).
- Saket's run of `docs/setup/SETUP.md` from a fresh clone (nine findings) and the fixes (PR #62),
  including the branch naming rule `<type>/<your-name>-<topic>`, created from `integration`.

## 2. Implemented (code that runs)

| Part | Works on | Evidence |
|---|---|---|
| `store/{db,migrations,repos/*,agent_writer,case_reader,audit_chain,decisions,jobs,lifecycle}.py` | SQLite, `BEGIN IMMEDIATE` transactions | `tests/store/` (170 tests collected on Fri 4 Dec by `pytest tests/store --collect-only -q`; 102 on Thu 3 Dec) |
| `orchestrator/{state,registry,stub_agents,guarded,graph,worker,sweeper,lifecycle,ports_stub}.py` | the real graph + store, synthetic scenarios A/B/C | `tests/orchestrator/` |
| `synthetic/{generator,scenarios,labels}/` | scenarios A (clean), B (circular, + single-account), C (hidden instruction) | `tests/synthetic/` |
| CI: `.github/workflows/ci.yml` blocking `make check`; non-blocking `Contract JSON-schema snapshots` step | GitHub Actions | `tests/contracts/test_contract_snapshots.py` + `tests/contracts/snapshots/*.json` (61 models) |
| `store.lifecycle.start_run`'s `RUN_STARTABLE`/`RunNotStartableError` guard | transaction-scoped, SQLite `BEGIN IMMEDIATE` | `tests/store/test_lifecycle.py` (PR #39) |

## 3. Tests

Real counts, run inside the pinned dev container (`docker compose -f docker/docker-compose.yml
run --rm dev ...`), on `integration` at `787be3b` (Thursday record, before PR #39 merged):

- `make check` (lint, format, mypy, import-linter, `pytest -m unit and not slow/integration/
  chaos/redteam/contract_snapshot`): **green**. `ruff check`: all checks passed. `ruff format
  --check`: 415 files already formatted. `mypy src`: no issues in 164 source files.
  `lint-imports`: passed (layering contract intact).
- `pytest -m unit -q`: part of `make check`'s `test-unit` step — **1999 passed, 62 deselected,
  4 xfailed**.
- `pytest -q` (full suite, including slow/integration/chaos/redteam/contract_snapshot): not
  re-run on this exact commit for this report; see PR #39's own report for the full-suite count
  on its branch (2070 passed, 4 xfailed, including that branch's own new tests); today's totals
  are in the last bullet below.
- `tests/store`, `tests/orchestrator`, `tests/synthetic`, `tests/contracts` together: **778
  passed**.
- Thursday record, on `fix/start-run-guard` (PR #39, since merged as `1130e6c`): `make check` green, `pytest -m unit -q`
  1613 passed / 457 deselected / 4 xfailed, `pytest -q` 2070 passed / 4 xfailed.
- **Fri 4 Dec 2026, `integration` at `f1e5c15`, measured today in the dev container:**
  `make check`: **2056 passed, 62 deselected, 4 xfailed**. `pytest -q`: **2118 passed,
  4 xfailed**. `pytest --collect-only -q` per folder: `tests/store` 170, `tests/orchestrator`
  19, `tests/synthetic` 49, `tests/contracts` 579.

## 4. Spike results

- `docs/architecture/spike_langgraph_verdict.md` (verdict: KEEP), `spike_L11_persistence_
  order_8039.md`, `docs/adr/0003-orchestration-engine.md` (accepted, finalized 2 Dec),
  `DECISIONS_LOG.md` entry 37 — carried over from before this block, not redone here.

## 5. Architecture or contract changes requested

- Thursday: none new. CCR-002 (contracts 0.2.4) was the change already in flight; request 5d
  (start_run race) is resolved by PR #39 without a contract or new error-code change — the
  existing `E-API-008` was reused.
- Friday: CCR-005 (contracts 0.2.5, PR #45) and contracts 0.2.6 (PR #50); see section 1.

## 6. Edge cases addressed (highlights)

- Two concurrent `start_run` calls on the same case: exactly one succeeds, the other raises
  `RunNotStartableError` (`tests/store/test_lifecycle.py::test_start_run_concurrent_calls_
  exactly_one_wins`, 8 threads).
- LLM-origin objections never block approval, even OPEN, across all three places that decide
  blocking (store's `finalize_decision`, `get_review_packet`, and the API's `_blocking_view`).

## 7. Remaining work

- Contracts v1.0 freeze itself: see "Still open in Week 1". The items this report listed as pending on
  Thursday are merged (PR #39, the docs branch PR #40, CCR-005 PRs #42 and #44); see "Week 1
  merged work".

## 8. Risks and blockers

- The contract-snapshot CI job stays `continue-on-error: true` until the freeze (a
  freeze-checklist item, `docs/contracts/FREEZE_CHECKLIST.md`).
- The orchestrator (`W1-09`) is a walking skeleton (STUB); the list of what it lacks is in
  `docs/architecture/STATUS.md`.

## 9. Integration status (Fri 4 Dec 2026)

- `integration` head is `52115ee` (PR #62). PRs #1 to #62 are merged except #9 (closed, never
  merged); the full list with owners is in "Week 1 merged work".
- PR #39 (`start_run` guard) is merged (`1130e6c`).

## 10. Git status

- `feat/contracts-0.2.4` merged (PR #31); `fix/adapters-0.2.4` merged (PR #35);
  `fix/start-run-guard` merged (PR #39); `docs/week1-status-and-report` merged (PR #40);
  `feat/contracts-0.2.6` merged (PR #50); the Friday docs and chore branches are merged as listed
  in "Week 1 merged work".

## 11. `make doctor` output

- Run Fri 4 Dec 2026 in the pinned dev container: `ALL PINNED PACKAGES MATCH`, `uv.lock`
  sha256 `1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e`, Python 3.12.16.
  All five rows of `docs/weekly/week1/doctor_matrix.md` are filled and match (PRs #51 and #60).

## 12. What I need from others

- Hansika's Week 1 report (not in the repository yet); see "Waiting on".

## Week 1 merged work

Every PR merged into `integration` during Week 1 (Mon 30 Nov to Fri 4 Dec 2026, the last merge
so far, #62), from `gh pr list --state merged` cross-checked against `git log --merges`. Owner is the
PR author's GitHub account (NikhilMamilla = Nikhil, Sai-Sathwik2718 = Sathwik, Rishith1705 =
Rishith, Saket146 = Saket, hxlatte = Hansika). The delivered column is the PR title; where the
title says nothing (reused branch names) it lists the top-level paths the PR changed, not more.
A title ending in "..." is truncated in GitHub itself.

| PR | Merge commit | Owner | Delivered |
|---|---|---|---|
| #1 | `3f45af8` | Nikhil | ci: run checks on pull requests |
| #2 | `e5bc558` | Nikhil | ci: run checks on pull requests |
| #3 | `495bafe` | Sathwik | Feat/sathwik finance fraud (docs for benchmarks, finance, recon; contract requests; spikes/sathwik) |
| #4 | `a0e904e` | Rishith | Feat/rishith api UI risk (scorecard config and docs for api, scoring, web; contract requests) |
| #5 | `0696612` | Rishith | Feat/rishith api UI risk (docs for api, scoring, web; demo script; SETUP; slides) |
| #6 | `42120ed` | Sathwik | feat(finance): Week 1 calculators, spikes F2-F5, design notes and scoring (batch A+B+C) |
| #7 | `2bcf6c5` | Nikhil | Contracts v0.1 |
| #8 | `6a3f6d0` | Rishith | Feat/rishith api UI risk (api docs, contract requests, slides, spikes/rishith) |
| #10 | `b17c6bb` | Sathwik | docs(finance): add contracts v0.1 gap list to CCR-003 |
| #11 | `75a7452` | Nikhil | Contracts v0.2: apply CCR-003 and CCR-004 decisions |
| #12 | `589a1ce` | Nikhil | Store part 1, STATUS and agent harness guide |
| #13 | `a449ae8` | Nikhil | Contracts 0.2.1, job queue and approval invariant |
| #14 | `a08e2a2` | Hansika | docs(ingestion): add CCR-001 gap list against contracts v0.2 |
| #15 | `56be2b3` | Rishith | Feat/rishith api UI risk (api docs and code, web docs, demo script, API tests) |
| #16 | `b2b94e7` | Rishith | Feat/rishith api UI risk (api and scoring docs, agents, kernel, Credit-Risk stub test) |
| #17 | `7051532` | Sathwik | feat(finance): adopt contracts v0.2.2, FormulaPort.calc, Week 1 final |
| #18 | `826d461` | Nikhil | feat(synthetic,store): add W1-08 scenarios A/B/C with labels; scope evidence keys by case |
| #19 | `0a638c0` | Hansika | Feat/hansika ingestion (ingestion docs, `src/saakshya/ingestion`, validate tests) |
| #20 | `045e113` | Nikhil | docs(contracts): draft CCR-001 decisions (proposed) |
| #21 | `b56a9b8` | Nikhil | fix(synthetic): keep page 0 for whole-document evidence only; regenerate labels |
| #22 | `eff4ace` | Nikhil | docs(contracts): record CCR-003/004 supplement decisions |
| #23 | `fa4bb71` | Sathwik | docs(finance): Week 1 close-out, scenario dry run and 0.2.3 adaptation plan |
| #24 | `77acc3b` | Rishith | Feat/rishith api UI risk (api, scoring, web docs; demo script; SETUP; contract requests) |
| #25 | `e7fb240` | Nikhil | feat(orchestrator): W1-09 walking skeleton, W1-10 guards, and run-state integrity fixes |
| #26 | `ec9e10e` | Nikhil | fix(tests): registry fallback test no longer depends on Intake being unimplemented |
| #27 | `be89d13` | Nikhil | feat(contracts): v0.2.3 (CCR-001, CCR-003/004 supplement) + create_user |
| #28 | `e4b0043` | Sathwik | fix(finance): adapt finance, Cash-Flow and Fraud to contracts 0.2.3 |
| #29 | `8915185` | Rishith | Feat/rishith api UI risk (api and scoring docs, agents, api, kernel, lifecycle-services tests) |
| #30 | `643e4db` | Saket | feat(llm,policy): add LLM port, policy engine, CAM verifier and agent stubs |
| #31 | `c228a17` | Nikhil | feat(contracts): v0.2.4 (CCR-002: LLM, policy, proposal and CAM contracts) |
| #32 | `f0219d5` | Sathwik | docs(spike): GPU results for the local LLM |
| #33 | `903dd10` | Sathwik | docs(finance): update Week 1 status and report for contracts 0.2.4 an... |
| #34 | `54ea882` | Saket | docs(llm,policy): S3 status fix, POL-BNC-001 wording (D10), S5 injection smoke test |
| #35 | `31d5c4b` | Nikhil | fix(adapters): align policy, proposal and CAM adapters with contracts 0.2.4 |
| #36 | `9ae59aa` | Rishith | Docs/rishith blocking docstring 0.2.4 |
| #37 | `787be3b` | Saket | refactor(llm): replace local draft LLM types with contract types |
| #38 | `320bcb0` | Saket | feat(llm): registry decides model tier and token limit; record decisions |
| #39 | `1130e6c` | Nikhil | Store: start_run refuses a non-startable case inside its own transaction |
| #40 | `5c608df` | Nikhil | docs: fix stale contracts version in STATUS.md, add Nikhil Week 1 report |
| #41 | `f949515` | Nikhil | docs(docker): record Ollama 0.40.19 digest as a pin TODO |
| #42 | `c4ca3d8` | Nikhil | docs(ccr): CCR-005 pre-freeze decisions, draft for review |
| #43 | `58683b9` | Nikhil | docs: contracts v1.0 freeze checklist (with a verified dry run) and Week 1 slide input |
| #44 | `6a16741` | Nikhil | docs(ccr): CCR-005 ACCEPTED (follow-up to PR #42) |
| #45 | `952e522` | Nikhil | feat(contracts): v0.2.5 (CCR-005 item 2 request 5a, E-SYS-003, E-API-009, policy_hash docstring) |
| #46 | `31e5528` | Nikhil | test(orchestrator): registry real-agent test no longer depends on cash_flow specifically |
| #47 | `41a2b5a` | Nikhil | fix(synthetic): A_clean and C clear the DSCR_PROFORMA HARD threshold with headroom |
| #48 | `1f032da` | Sathwik | docs(finance): resync Week 1 docs to integration (contracts 0.2.5, A_... |
| #49 | `869004d` | Saket | feat(challenger): honest stub run; docs: final Week 1 sync |
| #50 | `ed53ca5` | Nikhil | feat(contracts): 0.2.6 RECORD_REPLACED and second-write rules for the silent-write tables |
| #51 | `8a00913` | Nikhil | docs(weekly): Checkpoint 1 and 2, doctor matrix, Week 1 slide outline |
| #52 | `8ad4920` | Nikhil | docs(store): record findings removal and exempt-set decisions |
| #53 | `d198e64` | Rishith | Feat/rishith week1 resync (api docs, slides, api code, web api) |
| #54 | `0542159` | Nikhil | chore(docker): pin the Ollama image to 0.40.19 by index digest |
| #55 | `1034468` | Saket | docs(llm): record Nikhil's answers to items 14, 15, 16, 18 and the st... |
| #56 | `f1e5c15` | Nikhil | chore(config): ingestion.scan thresholds and CCR-001 Addendum C decisions |
| #57 | `6a834b5` | Nikhil | docs: Week 1 report and STATUS brought to integration of 4 Dec, outline paths fixed |
| #58 | `e2ff7d2` | Hansika | Feat/hansika ingestion |
| #59 | `ab9869a` | Nikhil | chore(config): ocr_page_timeout_s and CCR-001 Addendum D decisions |
| #60 | `12bf9d6` | Nikhil | docs(weekly): fill the four pending make doctor rows |
| #61 | `d387c03` | Hansika | feat(ingestion): add ocr_page_timeout_s to IngestLimits and record Ad... |
| #62 | `52115ee` | Nikhil | docs(setup): apply the SETUP run fixes and the branch naming rule |

Check: `git log --merges --oneline origin/integration` shows **89** merge commits (counted Fri 4
Dec at `52115ee`), of which **61** are "Merge pull request" commits (the 61 rows above: #1 to #62
without #9) and 28 are branch syncs ("Merge remote-tracking branch ... into <feature branch>") that carry no PR of
their own. PR #9 ("Feat/sathwik finance fraud") was closed without merging and is not listed.

## Still open in Week 1

| Item | Owner | Due |
|---|---|---|
| Contracts v1.0 freeze (version bump, snapshot job and `test-unit` exclusions become blocking, tag `contracts-v1.0`) | Nikhil | Sun 6 Dec 12:00 |
| `checkpoint2.md` (draft exists, unknowns marked "to fill Sat 5 Dec") | Nikhil | Sat 5 Dec evening |
| Final version of this report (this is a draft; the `final` marker is not set) | Nikhil | Sun 6 Dec |

## Waiting on

All OPEN on Fri 4 Dec 2026:

- Hansika's Week 1 report and her Intake stub PR.
- Rishith's PR-B and PR-C.
- The freeze steps on Sun 6 Dec 12:00 (Nikhil).
- Saket's and Sathwik's post-freeze resyncs (merge `integration` once after the freeze).
- The `final` marker for this report.

## Carried to Week 2

Objection `SUPERSEDED` step; `CaseReader` findings filter; per-node timeout; policy bundle
wiring; real agents; the real LLM run; objection gate and loop-back; LangGraph checkpointer;
requests 5b, 5e, 5f, 5g.
