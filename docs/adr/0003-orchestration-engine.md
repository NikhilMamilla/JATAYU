# ADR 0003: Keep LangGraph for orchestration (D9)

Status: **proposed** — spike complete 1 Dec 2026, recommendation is KEEP LangGraph. D9 remains
proposed until Nikhil explicitly finalizes it through the project's decision process; this document
is not itself that finalization.

## Context

Decision D9 keeps LangGraph only if it proves durable persistence, interruption and
resume-after-kill on the pinned version. If it does not, the fallback is a thin deterministic
state machine over our own `jobs` / `case_state` tables, with the same graph shape and the same
node functions.

Spike L (W1-03) tested `langgraph 1.2.24` with `langgraph-checkpoint-sqlite 3.1.3` and
`AsyncSqliteSaver` inside the project dev image. Full evidence:
`docs/architecture/spike_langgraph_verdict.md`; harness: `spikes/nikhil/langgraph/`.

A W1-03 follow-up (Spike L11) investigated a specific checkpoint persistence-ordering risk
(upstream LangGraph issue #8039) against this same pinned version. Verdict: **VERIFIED RISK** —
present in `langgraph==1.2.24`, not fixed upstream, reproduced directly. It does not overturn the
KEEP-LangGraph recommendation, but it hardens condition 2 below. Full evidence:
`docs/architecture/spike_L11_persistence_order_8039.md`.

## Decision

Keep LangGraph as the Week-1 orchestration engine, with four mandatory conditions:

1. **Checkpoint durability is `"sync"`** for the worker (verified across 30 crash recoveries). This
   is the intended setting for the tested configuration, but it does **not** eliminate the
   checkpoint persistence-ordering risk identified in Spike L11 (#8039): `"sync"` durability does
   not guarantee that a task's pending writes are durable before the superseding checkpoint is.
2. **Writes are idempotent, enforced at the persistence/store boundary.** `interrupt()`
   re-executes its node from the start on resume, a crash re-executes the interrupted node, and
   (per Spike L11) a crash can also leave the checkpoint ahead of a task's own pending writes. All
   three are normal, not exceptional. Idempotency for every replay-prone business side effect must
   be keyed on a stable identifier at the store write itself (e.g. `task_id` / operation id) —
   never assumed from "the checkpoint says this step completed." A replayed node must never create
   a duplicate business record. This project makes **no claim of exactly-once execution or
   complete crash safety**; the guarantee is idempotent-by-construction writes under normal,
   expected replay.
3. **Timeouts are ours, not the framework's.** Per-node `timeout=` bounds async nodes only; sync
   work goes through `run_with_budget`, and a timed-out sync callable is "result discarded, thread
   may still finish", never "cancelled".
4. **One active job per `(case_id, run_no)` is enforced by the store — mandatory, not optional.**
   The engine accepted two concurrent resumes of one thread without error; the job table's partial
   unique index is the only guard.

Retry policies must name our transient exception class explicitly: `ValueError` is not retried.

## Consequences

- The orchestrator keeps `graph.py`, `worker.py`, `sweeper.py`, `guarded.py`, `budget.py` as
  planned; nodes stay framework-agnostic pure functions so the fallback remains available if a
  later version breaks.
- `store/jobs.py` may use the single-statement `claim_next` (`RETURNING`), since the image ships
  SQLite 3.40.1.
- Graph state may carry contract objects (a Pydantic model with `Decimal`, `StrEnum` and `date`
  round-trips exactly), but the design keeps ids only.
- Not yet proven, and required before the architecture is considered validated end to end: one
  shared SQLite file for checkpoints and application writes (W1-09), kill during the checkpoint
  write itself, the `async` / `exit` durability modes, the natural-scheduling duplication rate for
  the #8039 persistence-ordering window on our target host, and the upstream fix/issue status for
  #8039 (re-check before W1-09).
