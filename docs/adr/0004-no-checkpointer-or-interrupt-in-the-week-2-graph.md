# ADR 0004: No LangGraph checkpointer and no `interrupt()` in the Week-2 graph

Status: **accepted** for Week 2 (W2-NK-05 part 6, Mon 7 Dec 2026). Revisit at the G2b gate if a
reason below stops holding. Builds on ADR 0003 (keep LangGraph) and `DECISIONS_LOG.md` entry 47.

## Context

ADR 0003 kept LangGraph on the condition that writes are idempotent at the store boundary and that
checkpoint durability is `"sync"` if a checkpointer is used. It also recorded the Spike L11 risk
(upstream #8039): a crash can leave a checkpoint ahead of a task's own pending writes.

The Week-2 graph (`orchestrator/graph.py`) is compiled **without** a checkpointer. Its terminal nodes
are `human_gate` and `run_failed`. Nothing sets `APPROVED`: the officer's decision is a separate
store call (`lifecycle.submit_decision`), made after the run has ended at `AWAITING_APPROVAL`.

## Decision

1. **No checkpointer.** A worker that dies mid-graph leaves its job `RUNNING`. The sweeper requeues
   it and the next worker runs the whole graph again from `intake`. Every agent write is idempotent on
   its own id (findings and metrics REPLACE with a `RECORD_REPLACED` audit event while the run is
   `RUNNING`; messages and objections are keep-first), so the second run ends with the same rows as an
   uninterrupted one. Evidence: `tests/orchestrator/test_kill9_recovery.py` kills a real worker
   process with SIGKILL after Fraud and before Credit Risk, then compares the store with a clean run
   (same metric codes and periods, same finding ids, job `SUCCEEDED` on attempt 2).
2. **No `interrupt()`.** The human gate is a status (`AWAITING_APPROVAL`), not a paused graph. A paused
   graph would need a checkpointer, would re-execute its node on resume (ADR 0003, condition 2), and
   would hold a worker slot while a person thinks. A run that has reached the gate is finished; a
   decision or a new run supersedes it (`lifecycle.StaleRunError`).
3. **Loop state is typed graph state, not checkpoint state.** Re-route counts, Challenger rounds and
   pending message ids live in `GraphState` and are copied to `CaseState` at the end. After a crash
   they restart at zero with the whole run, which is correct because the whole run restarts.

## Consequences

- A crash costs one full run. That is accepted for Week 2, with no LLM nodes in the graph. The cost grows with Week-3 LLM nodes; if a run becomes expensive, a
  checkpointer may be added then, with the ADR 0003 conditions (sync durability, store-level
  idempotency, no claim of exactly-once).
- The Spike L11 ordering risk does not apply, because there is no checkpoint to be ahead of the
  writes.
- Anything that needs a human **during** a run (not after it) cannot be built on this graph without
  revisiting point 2. None is planned.
- What is not covered: a crash inside a single store transaction is the store's job (SQLite
  atomicity), not this graph's. The kill test kills between agents, not inside a write.
