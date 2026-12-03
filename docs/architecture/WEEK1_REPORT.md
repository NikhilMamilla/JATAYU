# Week 1 report: Nikhil (contracts, store/ledger/audit, orchestrator, synthetic data, CI)

**Status: draft, written Thu 3 Dec 2026 (night); final after the v1.0 freeze (Sun 6 Dec 12:00).**
Scope: `docs/ai-context/NIKHIL_ROLE.md`. Branches this block: `feat/contracts-0.2.4`,
`fix/adapters-0.2.4`, `fix/start-run-guard`, `docs/week1-status-and-report` (this file).
Evidence for every line is in `docs/architecture/STATUS.md`; data shown anywhere is synthetic.
Nothing in this report that is only planned is written as done.

## 1. Completed

- Contracts v0.2.4 (CCR-002 decisions D1-D4, D6-D11; D-11b amendment): `feat(contracts): v0.2.4`
  (`a151582`), merged PR #31.
- Store: `objection_blocks_approval` as the single shared predicate for RULE-vs-LLM origin
  objections, used identically by `finalize_decision`, `get_review_packet` and the API's
  `_blocking_view` (`2a6aad6`, `0de3183`, merged PR #31); a 3-site consistency test
  (`tests/store/test_objection_blocking_consistency.py`).
- Fixed Saket's three adapters (policy, structuring, CAM writer) to the 0.2.4 shape:
  `fix(adapters): align policy, proposal and CAM adapters with contracts 0.2.4` (`1c2780a`),
  merged PR #35.
- `start_run` guard (request 5d): a case not in `RUN_STARTABLE` is refused inside the same
  transaction as the run insert, so two concurrent `start_run` calls on one case cannot both
  succeed (`5a77c47`, PR #39, open — not yet merged).
- `docs/architecture/STATUS.md` row W1-06 and the Sathwik row corrected from the stale
  `CONTRACT_VERSION = "0.2.2"` to `0.2.4`, with PR #31/#35 evidence (this branch).

## 2. Implemented (code that runs)

| Part | Works on | Evidence |
|---|---|---|
| `store/{db,migrations,repos/*,agent_writer,case_reader,audit_chain,decisions,jobs,lifecycle}.py` | SQLite, `BEGIN IMMEDIATE` transactions | `tests/store/` (102 tests, all passing — see section 3) |
| `orchestrator/{state,registry,stub_agents,guarded,graph,worker,sweeper,lifecycle,ports_stub}.py` | the real graph + store, synthetic scenarios A/B/C | `tests/orchestrator/` |
| `synthetic/{generator,scenarios,labels}/` | scenarios A (clean), B (circular, + single-account), C (hidden instruction) | `tests/synthetic/` |
| CI: `.github/workflows/ci.yml` blocking `make check`; non-blocking `Contract JSON-schema snapshots` step | GitHub Actions | `tests/contracts/test_contract_snapshots.py` + `tests/contracts/snapshots/*.json` (61 models) |
| `store.lifecycle.start_run`'s `RUN_STARTABLE`/`RunNotStartableError` guard | transaction-scoped, SQLite `BEGIN IMMEDIATE` | `tests/store/test_lifecycle.py` (PR #39) |

## 3. Tests

Real counts, run inside the pinned dev container (`docker compose -f docker/docker-compose.yml
run --rm dev ...`), on `integration` at `787be3b` (before PR #39 merges):

- `make check` (lint, format, mypy, import-linter, `pytest -m unit and not slow/integration/
  chaos/redteam/contract_snapshot`): **green**. `ruff check`: all checks passed. `ruff format
  --check`: 415 files already formatted. `mypy src`: no issues in 164 source files.
  `lint-imports`: passed (layering contract intact).
- `pytest -m unit -q`: part of `make check`'s `test-unit` step — **1999 passed, 62 deselected,
  4 xfailed**.
- `pytest -q` (full suite, including slow/integration/chaos/redteam/contract_snapshot): not
  re-run on this exact commit for this report; see PR #39's own report for the full-suite count
  on its branch (2070 passed, 4 xfailed, including that branch's own new tests).
- `tests/store`, `tests/orchestrator`, `tests/synthetic`, `tests/contracts` together: **778
  passed**.
- On `fix/start-run-guard` (PR #39, not yet merged): `make check` green, `pytest -m unit -q`
  1613 passed / 457 deselected / 4 xfailed, `pytest -q` 2070 passed / 4 xfailed.

## 4. Spike results

- `docs/architecture/spike_langgraph_verdict.md` (verdict: KEEP), `spike_L11_persistence_
  order_8039.md`, `docs/adr/0003-orchestration-engine.md` (accepted, finalized 2 Dec),
  `DECISIONS_LOG.md` entry 37 — carried over from before this block, not redone here.

## 5. Architecture or contract changes requested

- None new this block. CCR-002 (contracts 0.2.4) was the change already in flight; request 5d
  (start_run race) is resolved by PR #39 without a contract or new error-code change — the
  existing `E-API-008` was reused.

## 6. Edge cases addressed (highlights)

- Two concurrent `start_run` calls on the same case: exactly one succeeds, the other raises
  `RunNotStartableError` (`tests/store/test_lifecycle.py::test_start_run_concurrent_calls_
  exactly_one_wins`, 8 threads).
- LLM-origin objections never block approval, even OPEN, across all three places that decide
  blocking (store's `finalize_decision`, `get_review_packet`, and the API's `_blocking_view`).

## 7. Remaining work and Week 2 estimate

- Merge PR #39 (`fix/start-run-guard`) and this docs branch into `integration`.
- W1-06: the v1.0 freeze itself (due Sun 6 Dec 12:00) — tag `contracts-v1.0`, make the snapshot
  job and `test-unit`'s current exclusions blocking. Not started; out of scope for this block.
- W1-11: `docs/weekly/week1/checkpoint1.md`/`checkpoint2.md`/`doctor_matrix.md` still missing.
- CCR-005 decision file (Step 2 of this session's plan) and Hansika's-input review (Step 3) are
  queued after this report, per the session's explicit step ordering.

## 8. Risks and blockers

- The contract-snapshot CI job stays `continue-on-error: true` until the freeze (tracked as a
  freeze-checklist item, not removed early — see this session's Step 4).
- `W1-09`'s orchestrator is still a walking skeleton: no LangGraph checkpointer/interrupt, no
  objection gate/loop-back, no real per-agent wall-clock timeout.

## 9. Integration status

- Merged into `integration`: PR #31 (contracts 0.2.4), PR #35 (adapter fix). Open: PR #39
  (`fix/start-run-guard`, base `integration`). Pending push/PR: `docs/week1-status-and-report`
  (this file plus the STATUS.md fix).

## 10. Git status

- `feat/contracts-0.2.4` — merged, PR #31.
- `fix/adapters-0.2.4` — merged, PR #35.
- `fix/start-run-guard` — pushed, PR #39 open, not yet merged.
- `docs/week1-status-and-report` — this report plus the STATUS.md version fix; not yet pushed
  as of this draft.

## 11. `make doctor` output

- Not re-run for this report. Last recorded cross-machine lock-hash check is still outstanding
  (W1-02's own open item in `STATUS.md`); this report does not claim one.

## 12. What I need from others

- Nikhil approval/merge on PR #39.
- Confirmation from the team that no other branch still assumes `CONTRACT_VERSION = "0.2.2"`
  before the v1.0 freeze (the STATUS.md fix in this branch only corrected the two mentions found
  by grep in that one file).
