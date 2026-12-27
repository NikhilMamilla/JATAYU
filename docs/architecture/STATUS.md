<!-- Owner: Nikhil. Updated on every status change (NIKHIL_WEEK01_MASTER.md 1). "DONE" is never
written for something only planned; evidence is a real commit, PR, or test name, never an
assertion. Where the repo does not show enough to judge a row, that row says so. -->

# STATUS.md — Week 1

**This is a record of Week 1 and is not updated any more.** What is built today, and what is not, stands in
`saakshya_architecture.md`, section 2.

Snapshot as of `integration` at `b2172df` (after PR #73), Fri 4 Dec 2026. Contracts 1.0.0 is frozen
(tag `contracts-v1.0`). On 4 Dec the W1-02, W1-06, W1-10 and W1-11 rows and "Not in the files" were
brought up to date; the other rows still describe the Thu 3 Dec state and were not re-checked.

## Week-1 tasks (W1-01 .. W1-11)

| Task | Item | State | Evidence | Next step |
|---|---|---|---|---|
| W1-01 | Repository baseline | DONE | `0409359` scaffold commit | — |
| W1-02 | Toolchain baseline | DONE | `Makefile`, `docker/`, `pyproject.toml`/`uv.lock` exist and `make check` is green; `docs/weekly/week1/doctor_matrix.md` has all 5 rows, same `uv.lock` sha256, all `ALL PINNED PACKAGES MATCH` (PR #60) | — |
| W1-03 | LangGraph recovery spike (D9) | DONE | `docs/architecture/spike_langgraph_verdict.md` (verdict: KEEP), `docs/architecture/spike_L11_persistence_order_8039.md`, `docs/adr/0003-orchestration-engine.md` (status: accepted, finalized 2 Dec), `DECISIONS_LOG.md` entry 37 | — |
| W1-04 | Contracts v0.1 | DONE | PR #7 (MERGED) | — |
| W1-05 | Contract review/iteration (CCR-003, CCR-004) | DONE | `docs/contracts/decisions/CCR-003-004-decisions.md` (ACCEPTED); PR #11 (MERGED) | — |
| W1-06 | Contracts v1.0 freeze | DONE | `CONTRACT_VERSION = "1.0.0"` on `integration`; PR #66 merged as `36a09a3` (Fri 4 Dec 2026); annotated tag `contracts-v1.0` (tag object `7c01ca5b26b56de6e51911ded0b0df8a7202e5c1`, peeled to `36a09a3`, checked with `git ls-remote origin refs/tags/contracts-v1.0`); no shape change from 0.2.6 (no snapshot file changed); the snapshot CI step is blocking (`continue-on-error` removed from `.github/workflows/ci.yml`) and `make test-unit` no longer deselects `contract_snapshot` | After the freeze any contract change is a CCR plus a version bump |
| W1-07 | Store, ledger, audit foundations | DONE | `src/saakshya/store/{db.py, migrations/0001-0004, repos/*, agent_writer.py, case_reader.py, audit_chain.py, decisions.py, jobs.py, lifecycle.py}`; schema, repositories, audit hash chain, job queue, the approval invariant (now with a one-decision-per-run check and migration 0004's backing `UNIQUE` index), and the W1-09 run-transition helpers (`begin_run`/`reach_human_gate`/`fail_run`, now guarded against a stale run — see failure mode 6) are all built and tested | — |
| W1-08 | Synthetic data, scenarios, labels | DONE | `synthetic/{generator,scenarios,labels}/`; scenarios A (clean), B (circular, + single-account variant), C (hidden instruction); dev seed 1 fixtures committed; hold-out seeds 1000-1019 documented, not generated (`synthetic/README.md`) | — |
| W1-09 | Orchestrator graph and lifecycle skeleton | STUB (walking skeleton) | `src/saakshya/orchestrator/{state,registry,stub_agents,guarded,graph,worker,sweeper,lifecycle,ports_stub}.py` (commits `96efc93`, `605a45b`, `7980537`, plus the approval-invariant hole fix block); `tests/orchestrator/` (18 tests): synthetic scenarios A/B/C reach `AWAITING_APPROVAL` through the real graph+store, a forced agent failure routes to the HARD `AGENT_FAILED` objection and never reaches the human gate, a crashed worker's job is requeued by the sweeper and completed by a second worker, a second run gets `run_no + 1`, two cases sharing one file each resolve its evidence independently, the heartbeat thread keeps refreshing `heartbeat_at` for a slow node (CCR-001 Q10), a `StaleRunError` from a superseded job completes it `SUCCEEDED`/`SUPERSEDED` rather than FAILED, a heartbeat that loses ownership stops `run_one_job` from marking the job complete, and the heartbeat lifetime cap stops beating for a hung node. See "What is real vs. placeholder" below | `errors.py`/`harness.py` (architecture.md 5.2's file list) not built; no LangGraph checkpointer/interrupt (ADR 0003's still-open items); no objection gate/loop-back; real `AgentInput.policy_hash` pinning needs Saket's `kernel/policy`/`config/policy/`; the ingestion child process's own hard timeout and `E-ING` timeout code (also CCR-001 Q10) are not wired — no node calls into ingestion yet; no real per-agent wall-clock timeout (D9 condition 3, see entry 37's 2026-12-03 amendment in `DECISIONS_LOG.md`) |
| W1-10 | CI, integration, contract, failure checks | DONE | AST determinism guard over `kernel/` (`tests/architecture/test_kernel_determinism.py` — already landed via a merged PR before this block, verified against CCR-003 section C item 2, not rebuilt); CI runs `make check` as the blocking gate (`.github/workflows/ci.yml`, unchanged) plus a `Contract JSON-schema snapshots` step that is blocking since PR #66 (`continue-on-error: true` removed; added as non-blocking in commit `1b466bb`); `tests/contracts/test_contract_snapshots.py` + `tests/contracts/snapshots/*.json` (51 models); `docs/architecture/failure_modes.md` + `tests/architecture/test_failure_modes.py` (5 failure modes, commit `2cc2aaf`) | Done at the freeze (PR #66): the snapshot step is blocking and `make test-unit` no longer excludes `contract_snapshot`. failure_modes.md row 5 (policy-bundle hash mismatch) is still open: `kernel/policy/loader.py` and `config/policy/lending_policy_v1.yaml` now exist, but the orchestrator still uses `PROVISIONAL_POLICY_HASH` and `NotWiredPolicyEnginePort`, so no loaded bundle hash is compared with the pinned one yet (Week 2: policy bundle wiring at worker start). The row's own text still says no loader exists; that wording is stale |
| W1-11 | Checkpoints and Week-1 report | IN PROGRESS (not DONE) | `docs/weekly/week1/checkpoint1.md` (written Fri 4 Dec for the record), `checkpoint2.md` (filled in PR #68), `doctor_matrix.md` (5 of 5 rows filled), PRs #51 and #60; Week 1 slide outline `docs/weekly/slides/outline_week1.md` (PR #51); the report is `docs/architecture/WEEK1_REPORT.md` (marked final in the Week 1 final pass PR; DONE once that PR is merged) | Checkpoint 2 is a presentation on Sat 5 Dec evening; Checkpoint 2 PENDING rows are listed in `checkpoint2.md` |

## W1-09: what is real vs. placeholder

- **Real, wired, tested:** the graph's node order (architecture.md section 6/7's agent list),
  `guarded.call_agent`'s contract gate, `registry.resolve`'s real-agent-or-fallback lookup,
  `store.lifecycle.begin_run`/`reach_human_gate`/`fail_run`'s transitions and audit events,
  `worker.run_one_job`'s claim-run-complete cycle (plus an opt-in heartbeat thread, see below),
  `sweeper.run_once` wrapping the existing job-queue sweep. Cash-Flow, Fraud and Credit-Risk run
  their own real (honest-stub) `run()` against the real store through the graph, exactly as
  `agent_harness.md` describes.
- **Worker heartbeat (CCR-001 Q10):** `worker.run_one_job(..., heartbeat_database=<path>)` starts
  a background thread that opens its own connection to that database (a connection cannot be
  handed across threads; `:memory:` cannot be shared this way) and calls `jobs.heartbeat()` every
  `heartbeat_interval_s` seconds while the graph runs on the main thread — independent of the
  node currently executing, so a slow node cannot starve the heartbeat and get the job wrongly
  reclaimed by `sweep_abandoned`. `heartbeat_database=None` (the default) runs with no heartbeat
  thread, matching the pre-existing behaviour every other caller/test relies on.
- **Placeholder, by design, documented where it lives:** Intake, Policy, Structuring,
  Challenger, CAM Writer have no real `agents.<name>.agent.run` yet — the registry falls back
  to `stub_agents.generic_fallback` (`INCONCLUSIVE`, `missing=("AGENT_NOT_IMPLEMENTED",)`,
  never a fabricated finding). No placeholder agent behaviour exists in `src/`. Structuring: superseded 15 Dec 2026, see line 72.
  `AgentInput.policy_hash`/`CaseState.policy_hash` use `graph.PROVISIONAL_POLICY_HASH` (a fixed
  documented constant), not a real pinned policy bundle. `ctx.formulas`/`ctx.policy` are
  `orchestrator.ports_stub`'s "not wired yet" placeholders that raise if ever called (none of
  the real agents call them yet).
- **Not built at all this block, flagged rather than faked:** a LangGraph checkpointer/
  `interrupt()` (the graph runs start-to-finish in one call, with no mid-graph pause —
  `graph.py`'s own module docstring explains why this block's test list does not need one); the
  objection gate/reroute loop (`config/app.yaml`'s `graph.max_reroutes_to_fraud`/
  `max_challenger_rounds` are unused); `budget.run_with_budget` is built and unit-tested on its
  own but not wired into `guarded.call_agent`, because every agent call reads through the run's
  one shared `sqlite3.Connection`, which `store/db.py` documents as never shared across threads
  — running an agent on a second thread would violate that; `orchestrator/errors.py` and
  `orchestrator/harness.py` (architecture.md 5.2's file list) do not exist.

## Teammate deliverables verifiable in the repo

This section reports directory contents and the latest touching commit only — it is not a
review of code quality or correctness, which is each owner's own report. Not re-verified this
block beyond what W1-09 itself touches (agents/cash_flow, agents/fraud, agents/credit_risk).

| Item | Owner | State | Evidence | Next step |
|---|---|---|---|---|
| Ingestion (parsers, OCR, classify, scan, validate, upload) | Hansika | not re-checked this block | see prior snapshot | Ask Hansika for her own status |
| Finance/reconciliation kernel, Cash-Flow & Fraud agents | Sathwik | STUB | `agents/cash_flow/agent.py`, `agents/fraud/agent.py` exist as honest stubs, written against contracts v0.2.2 and last changed in PR #17; the suite is green on 1.0.0 (`make check`, 4 Dec: 2164 passed, 4 xfailed) (`IS_STUB = True`, real `run()`); exercised end-to-end through the W1-09 graph in `tests/orchestrator/` | Ask Sathwik for his own status |
| LLM layer, policy kernel, Policy/Challenger/CAM Writer | Saket | not re-checked this block | see prior snapshot | Ask Saket for his own status |
| Structuring agent (moved from Saket, 6 Dec 2026; built in Week 3; fallback Sathwik) | Nikhil | WORKING (15 Dec 2026): the graph runs the real planner when a policy bundle is wired; the stub only without one | `agents/structuring/` (`planner.py`, `agent.make_run`), `orchestrator/graph.py` `_resolve`, `tests/orchestrator/test_structuring_wired.py` (T-STR-50 to 54); `agent.run` stays Saket's stub (`IS_STUB = True`) | Nikhil |
| Cases/decisions/audit routers, auth, React UI, scoring kernel, Credit Risk agent | Rishith | STUB | `agents/credit_risk/agent.py` exists as an honest stub (`IS_STUB = True`); exercised through the W1-09 graph | Ask Rishith for his own status |
| Benchmarks (accuracy harness) | Sathwik/shared | not re-checked this block | see prior snapshot | Ask the owning teammate |

## Not in the files

- `docs/architecture/layering.md` — still absent (`store.md`, `agent_harness.md`, `failure_modes.md` exist).
- ADRs 0004 (SQLite/WAL/no-ORM) and 0005 (evidence IDs/hashing) named in the master's documentation list (section 14) — only 0001–0003 exist.
- A merged final Week 1 report: `docs/architecture/WEEK1_REPORT.md` is marked final in the Week 1 final pass PR, which is not merged yet; Checkpoint 2 was filled in PR #68 and still has PENDING rows.
- `orchestrator/errors.py`, `orchestrator/harness.py` (architecture.md 5.2's file list).
- A LangGraph checkpointer/`interrupt()`-based human-review pause; the objection gate/reroute loop.


## History

- Fri 4 Dec 2026: Week 1 final pass (contracts 1.0.0 frozen, `contracts-v1.0` tag, STATUS, WEEK1_REPORT and Checkpoint 2 brought up to date). PR #74.
- Fri 4 Dec 2026: Week 1 closed: clean-up after the freeze (stale lines, `.gitignore`, Week 2 open items), then promotion of `integration` to `main`. PR #75.
