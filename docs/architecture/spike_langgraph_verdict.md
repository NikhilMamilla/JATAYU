# Spike L verdict: LangGraph prove-or-kill (D9)

**Task:** W1-03 · **Owner:** Nikhil · **Date:** 1 Dec 2026
**Verdict:** **KEEP LangGraph** (for the pinned version and scope tested here)
**Status of the decision:** recommendation only. Changing D9 is Nikhil's approval, not the spike's.
**Harness:** `spikes/nikhil/langgraph/` (throwaway; not imported by `src/`)
**Follow-up:** `docs/architecture/spike_L11_persistence_order_8039.md` investigates a checkpoint
persistence-ordering risk (upstream #8039) not covered by L1–L10 below. Verdict: VERIFIED RISK,
does not change the KEEP recommendation, hardens the idempotency condition in §5.

## 1. Question

Can the pinned LangGraph stack durably checkpoint a workflow, interrupt it, and resume it after
process termination, without losing state, duplicating unsafe writes, or corrupting the SQLite
store — well enough to carry the Saakshya orchestrator (D9)?

## 2. Environment

Everything ran in the project dev image (`saakshya-dev:local`), no host installs, no new
dependencies.

| Component | Version |
|---|---|
| Python | 3.12.16 |
| SQLite (lib) | 3.40.1 (≥ 3.35, so `RETURNING` is available) |
| langgraph | 1.2.24 |
| langgraph-checkpoint | 4.3.2 |
| langgraph-checkpoint-sqlite | 3.1.3 |
| aiosqlite | 0.22.1 |
| pydantic | 2.14.4 |

Command form used throughout:

```bash
docker compose -f docker/docker-compose.yml run --rm --no-deps dev \
  python spikes/nikhil/langgraph/<experiment>.py
```

## 3. Method

A five-node graph (`intake → cash_flow → fraud → human_review(interrupt) → finalize`) compiled
with `AsyncSqliteSaver`. Each experiment writes two SQLite files: checkpoints
(`*.graph.sqlite`) and simulated application writes (`*.effects.sqlite`), kept separate so the
checkpointer's write transaction cannot deadlock against a node's own write.

Two tables make the behaviour observable:

- `node_attempts` — **non-idempotent** counter of how many times a node body executed;
- `node_results` — **idempotent** upsert of what the node persisted (must stay at one row).

`PRAGMA integrity_check` is run on every database after every crash.

The crash test kills the process with SIGKILL while the `fraud` node is inside a 1.5 s sleep,
i.e. **after** its side effect is written and **before** its checkpoint can be. Kill delay is
randomised per run (0.05–1.35 s after the node announces itself).

## 4. Results

| ID | Question | Result | Evidence |
|---|---|---|---|
| L1 | Run to the interrupt | **PASS** | `next == ["human_review"]`, `__interrupt__` returned with `{"question": ..., "case_id": ...}`, checkpoint id present |
| L2 | Resume in the same process | **PASS** | resume value `APPROVE` arrived intact, steps `intake, cash_flow, fraud, human_review, finalize`, status `DECIDED` |
| L3 | Resume after normal process exit | **PASS** (8/8 checks) | process A exits at the interrupt; process B (fresh interpreter, same DB/thread) continues from `human_review`, does not replay earlier nodes, completes |
| **L4** | **kill -9 mid-node, recover, complete** | **PASS 20/20** | 0 gate failures, 0 integrity failures; `intake`/`cash_flow` executed exactly once in every run; `fraud` re-executed in 20/20 (expected for a mid-node kill); exactly 5 result rows in every run; wall 326.8 s |
| L5 | Durability comparison `sync` vs `async` vs `exit` | **PARTIAL** | `sync`: 10/10 PASS. `async`/`exit`: **not validly measured** — see limitations. L5 is an authorised cut (WEEK01_PLAN §7) |
| L6a | Per-node `timeout=` on an async node | **PASS** | `NodeTimeoutError` after 0.57 s for a 0.5 s timeout; state still readable |
| L6b | Our own `run_with_budget` wrapper | **PASS** | `TimeoutError` at 0.30 s for a 1.0 s call |
| L6c | Sync node in a thread with a timeout | **observed** | coroutine abandoned, but the thread keeps running (3 ticks at timeout → 9 afterwards). A sync node cannot be force-stopped |
| L7a | `RetryPolicy(retry_on=TransientError)` | **PASS** | exactly 3 attempts, then the exception surfaces |
| L7b | `ValueError` with the same policy | **PASS** | **1 attempt — not retried**, confirming the architecture's note |
| L7c | Transient error with no policy | **observed** | 1 attempt, exception surfaces (no implicit retry) |
| L8 | Recursion limit on a rework loop | **PASS** | `GraphRecursionError` at limit 6 after 6 iterations; state still readable |
| L9 | State serialisation round-trip | **PASS** | a frozen Pydantic model with `Decimal("1.41")`, a `StrEnum`, `datetime.date` and a nested model came back **exactly equal** |
| L10 | Two concurrent resumes of one thread | **observed** | both completed with no engine-level rejection — the engine does **not** serialise access to a thread |

## 5. Consequences for `orchestrator/` (what this changes in the plan)

1. **`durability` is real in 1.2.24.** `ainvoke(..., durability="sync")` is accepted and behaved
   correctly across 30 crash recoveries (20 in L4 + 10 in L5-sync). `"sync"` remains the intended
   setting for the tested configuration — pin it for the worker. It does **not**, however,
   eliminate the checkpoint persistence-ordering risk identified in Spike L11 (#8039): `"sync"`
   does not guarantee a task's pending writes are durable before the superseding checkpoint is.
2. **`interrupt()` re-executes its node from the start on resume.** `human_review` logged 2
   attempts in every experiment. Consequence: no un-idempotent side effect may run *before*
   `interrupt()` inside the same node; either write after the interrupt or make the write
   idempotent (which the store requires anyway).
3. **Node re-execution after a crash is normal, not exceptional** — both the ordinary mid-node
   crash (20/20 L4 runs) and the narrower persistence-ordering window in Spike L11. The idempotency
   requirement in `store/agent_writer.py` is therefore load-bearing, not defensive decoration, and
   must be enforced at the persistence/store boundary itself, keyed on a stable identifier
   (`task_id` / operation id) — never assumed from graph execution state or "the checkpoint says
   this step completed." A replayed node must never produce a duplicate business record. No claim
   of exactly-once execution or complete crash safety is made anywhere in this spike; the guarantee
   is idempotent-by-construction writes under expected, normal replay.
4. **Per-node `timeout=` only bounds async nodes.** `guarded()` must use our own
   `run_with_budget` for sync work, and must treat a timed-out sync callable as "result
   discarded, thread may still finish" — never as "cancelled".
5. **`RetryPolicy` must name our transient exception class explicitly**; `ValueError` is not
   retried, which is the behaviour we want for validation failures.
6. **The engine will not protect us from two workers resuming one thread.** Both completed in
   L10. The partial unique index on `(case_id, run_no)` in the `jobs` table is the only guard;
   it is a correctness requirement, not an optimisation.
7. **State may hold contract objects**, and a Pydantic/Decimal/enum state round-trips exactly.
   The design still prefers ids only (smaller checkpoints, no accidental coupling), but this is
   now a design preference rather than a technical limit.
8. **`RETURNING` is available** (SQLite 3.40.1), so `claim_next` can use the single-statement
   form; the two-step `BEGIN IMMEDIATE` fallback is not required.

## 6. What could not be verified

- **`async` and `exit` durability under kill -9.** The `async` arm's kill trigger (a stdout
  marker) did not fire within the 60 s timeout when six processes ran in parallel on this host,
  so those runs did not exercise the intended crash point and are excluded. `exit` has no
  mid-run checkpoint by design, so the same harness question does not apply to it. **Re-run
  serially before relying on either mode; do not adopt them on the strength of this document.**
- **One shared SQLite file for checkpoints and application writes.** The spike used two files.
  Production will use one database in WAL mode; the lock interaction must be validated in W1-09.
- **Kill during the *checkpoint write itself*** (a torn write). The kill landed inside node code,
  not inside the saver's commit. No corruption appeared in 30 runs, but this window was not
  targeted.
- **Restart of the real worker process** (heartbeat, sweeper, job requeue). Only the graph's
  resume was tested; the sweeper is W1-07/W1-09 work.
- **Natural-scheduling duplication rate for the #8039 persistence-ordering window** on our target
  host (Spike L11 ran only 2 natural-mode trials; upstream reports show the rate can vary
  run-to-run on one machine). Re-check this and the upstream fix/issue status before W1-09.
- **Windows-native execution**: everything ran inside Linux containers. Host-side behaviour is
  out of scope by design (D15).

## 7. Obstacle observed, not a blocker

Importing `langgraph.checkpoint.sqlite.aio` costs ~17 s per process on this host (measured;
`python -c pass` is 0.26 s and `import langgraph` is 0.28 s). This is a development-environment
cost for short-lived scripts, not a runtime property: the API and worker are long-lived
processes. It does mean a chaos test that spawns a process per node will be slow, and the suite
should keep the number of process spawns bounded.

## 8. Verdict

**KEEP LangGraph**, on the evidence of L1–L4 (all PASS, L4 20/20) plus L6–L9, under the
constraints listed in section 5. No kill criterion from the master prompt was triggered: no run
lost state, no database was corrupted, resume at the interrupt worked across processes, and no
unlocked dependency was needed. This is **not** a claim of exactly-once execution or complete
crash safety — see the L11 follow-up for a persistence-ordering window (#8039) that checkpoint
durability alone does not close, and §5 for why application-level idempotency is the actual
guarantee this architecture relies on.

The conditions attached to the KEEP are not optional: idempotent writes, our own timeout wrapper
for sync nodes, an explicit transient-exception set, and a job table that guarantees one active
job per run.
