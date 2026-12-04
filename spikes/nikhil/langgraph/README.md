# Spike L — LangGraph prove-or-kill (W1-03)

Throwaway but reproducible. **Not imported by `src/`.** Code here is deliberately blunt; the
point is evidence about recovery behaviour under the pinned versions, not clean design.

Decision it feeds: architecture **D9** (keep LangGraph, or switch to a deterministic state
machine over our own `jobs` / `case_state` tables).

## Environment

Everything runs in the project dev image; no host installs, no new dependencies.
`langgraph 1.2.24`, `langgraph-checkpoint 4.3.2`, `langgraph-checkpoint-sqlite 3.1.3`,
`aiosqlite 0.22.1`, `pydantic 2.14.4`, Python 3.12.16, SQLite 3.40.1.

## Commands

Run from the repository root.

```bash
# API surface probe (versions, signatures, durability support)
docker compose -f docker/docker-compose.yml run --rm --no-deps dev \
  python spikes/nikhil/langgraph/_probe.py

# L1 run to the interrupt + L2 resume in the same process
docker compose -f docker/docker-compose.yml run --rm --no-deps dev \
  python spikes/nikhil/langgraph/l1_l2_flow.py

# L3 resume after a normal process exit, in a fresh interpreter
docker compose -f docker/docker-compose.yml run --rm --no-deps dev \
  python spikes/nikhil/langgraph/l3_restart.py

# L4 20 randomised kill -9 recoveries (the decision-critical experiment)
docker compose -f docker/docker-compose.yml run --rm --no-deps dev \
  python spikes/nikhil/langgraph/l4_kill9.py --runs 20 --durability sync

# L6 timeouts, L7 retry/error handling, L8 recursion bounds
docker compose -f docker/docker-compose.yml run --rm --no-deps dev \
  python spikes/nikhil/langgraph/l6_l7_l8.py

# L9 state serialisation round-trip, L10 concurrent resume
docker compose -f docker/docker-compose.yml run --rm --no-deps dev \
  python spikes/nikhil/langgraph/l9_l10.py

# L11 checkpoint persistence-ordering risk (upstream #8039), ordering + crash-consequence probes
docker compose -f docker/docker-compose.yml run --rm --no-deps dev \
  python spikes/nikhil/langgraph/l11_persistence_order.py
```

Each script prints machine-readable `*_RESULT` / `*_SUMMARY` lines and exits non-zero when a
check fails. All state is written under `/tmp` inside the container (`SPIKE_WORKDIR`
overrides it), so nothing lands in the repository.

## Layout

| File | Role |
|---|---|
| `_probe.py` | prints versions and call signatures; writes nothing |
| `common.py` | `SpikeState`, side-effect store, `build_graph()`, `open_graph()` |
| `_worker.py` | child process for L3/L4/L5: runs or resumes one thread |
| `l1_l2_flow.py` | L1 stop-at-interrupt, L2 resume in-process |
| `l3_restart.py` | L3 resume in a new process |
| `l4_kill9.py` | L4 kill -9 + recover + complete, N randomised runs |
| `l6_l7_l8.py` | L6 timeouts, L7 retry policy, L8 recursion limit |
| `l9_l10.py` | L9 Pydantic/Decimal round-trip, L10 two concurrent resumes |
| `l11_persistence_order.py` | L11 checkpoint persistence-ordering risk (#8039): does `aput` ever enter before a task's `aput_writes` is durable, and what happens to the node's side effect on crash at that boundary |

## Two databases, on purpose

Each experiment uses `<name>.graph.sqlite` (LangGraph checkpoints) and
`<name>.effects.sqlite` (simulated application writes). They are separate so the
checkpointer's serialisation write transaction cannot deadlock against a node's own write.

Production will use **one** SQLite database in WAL mode for both. That interaction is not
proven here and must be validated in W1-09 against the real store.

## What the harness measures

- `node_attempts` — non-idempotent counter: how many times a node body actually executed.
- `node_results` — idempotent upsert: what a node persisted. The invariant is exactly one row
  per node even after replays.
- `PRAGMA integrity_check` on every database touched, after every crash.

## Known behaviour this harness relies on

- `interrupt()` pauses *before* the node's return value is committed, so that node re-executes
  from its start when the run is resumed. Side effects placed before `interrupt()` inside the
  same node therefore run twice — write after the interrupt, or make the write idempotent.
- `Command(resume=...)` resumes a run that is *paused at an interrupt*. After a mid-node crash
  the run is not paused there, so a recovery resume continues to the next interrupt and stops.

## Known limitation, not covered by L1–L10

L1–L10 crash a process *inside* a node, before that task's writes are even submitted to the
checkpointer. They do not exercise the narrower window between a completed task's own
`put_writes` and the superseding checkpoint `put` — that is `l11_persistence_order.py`'s subject
(upstream LangGraph issue #8039). Verdict: VERIFIED RISK, present in our pinned version, not fixed
upstream. See `docs/architecture/spike_L11_persistence_order_8039.md`. It does not change the
recommendation to keep LangGraph; it hardens the existing idempotency requirement above.
