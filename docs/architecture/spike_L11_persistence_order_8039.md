# Spike L11: checkpoint persistence-ordering risk (LangGraph #8039)

**Task:** W1-03 follow-up (targeted persistence-risk investigation) · **Owner:** Nikhil · **Date:** 1 Dec 2026
**Status:** investigation complete, informational — does not change D9. Changing D9 is Nikhil's call.
**Harness:** `spikes/nikhil/langgraph/l11_persistence_order.py` (already written before this session; this
session read it, ran it, inspected the installed source, and checked the upstream issue)

## 1. Exact pinned versions (confirmed from `uv.lock` / `pyproject.toml`, this run)

| Component | Version |
|---|---|
| langgraph | **1.2.24** |
| langgraph-checkpoint | 4.3.2 |
| langgraph-checkpoint-sqlite | 3.1.3 |
| aiosqlite | 0.22.1 |
| Python | 3.12.16 (dev image) |

Same versions as the Spike L verdict (`docs/architecture/spike_langgraph_verdict.md`); no drift.

## 2. Implementation inspected (installed package, inside the dev container)

- `langgraph/pregel/_loop.py` — `PregelLoop.put_writes` (~L519-556), `_put_checkpoint` (~L1275-1420),
  `AsyncPregelLoop._checkpointer_put_after_previous` (~L2004-2019).
- `langgraph/pregel/_executor.py` — `AsyncBackgroundExecutor.submit` (~L150-172).
- `langgraph_checkpoint_sqlite/aio.py` — `AsyncSqliteSaver.aput` / `aput_writes` (installed source).
- Upstream: `langchain-ai/langgraph` issue **#8039** (full body + all comments, via `gh api`, not from
  memory), and PRs **#8055**, **#8050**.

## 3. Does #8039 apply to our pinned version? Yes — confirmed three independent ways

**A. Source reading of the installed 1.2.24 code.** `put_writes` (`_loop.py` L523-556) submits
`checkpointer.aput_writes` as a background task via `self.submit(...)` and **discards the returned
future** unless the write touches a `DeltaChannel` (`_delta_write_futs`) or carries an error-handler
marker (`_error_handler_write_futs`). `_checkpointer_put_after_previous` (L2004) awaits only
`delta_write_futs` and the *previous* checkpoint's put future — never the current step's ordinary
`aput_writes` future — before calling `checkpointer.aput`. Our graphs (`StateGraph(dict)` / Pydantic
state, no `DeltaChannel`) take the unguarded path. This is the exact mechanism the issue describes, line
for line, in 1.2.24.

**B. Our own fault-injection experiment (`l11_persistence_order.py`, run this session).** See §5.

**C. Upstream issue status, checked today, not assumed.** Issue **#8039** is **open**
(`state: "open"`, no `closed_at`), filed 2026-06-10 against langgraph 1.2.0/1.2.4, reproduced by
multiple independent commenters up through langgraph 1.2.16. The most recent comment
(`cuhawk`, 2026-11-30T11:37:04Z — **one day before this investigation**) re-verified on
**langgraph `main` at `langgraph==1.2.24`** — our exact pinned version — with an in-process pytest
reproducer: *"both `SyncPregelLoop` and `AsyncPregelLoop` allow `put`/`aput` to run before an in-flight
`put_writes`/`aput_writes` finishes... and still persist checkpoints when `put_writes` raises."*

## 4. Upstream fixes: do they exist, and are they in our pinned version?

**No fix is merged into langgraph as of this writing.** Two candidate PRs were opened and closed
**unmerged**:

- **#8055** (`i-anubhav-anand`) — await the superstep's `put_writes` futures before the superseding
  `put`. Closed, `merged: false`.
- **#8050** — also closed unmerged.

Per `cuhawk`'s comment, both were auto-closed by a repo bot (`require_issue_link.yml`) for process
reasons, not rejected on technical grounds — the fix itself (retaining the write future in
`_delta_write_futs`/a new pending-writes list whenever `durability == "sync"`, `_loop.py:564`) was
reported to pass all 4 new ordering/failure tests plus the existing 11-test suite. A third-party fork
(`bigboateng/langgraph#1`) and a "PR #8055 + 3 lines" variant were independently regression-tested
(`lucafranco1994pot-cloud`, 2026-11-06) and both passed 20/20 SIGKILL-resume and 20/20 write-failure
trials where the unmerged mainline fails 0/20 on both. **None of this is in `langgraph==1.2.24`,
our pin.** Upgrading would not currently help — no released version contains the fix.

## 5. Experiment design and commands

`spikes/nikhil/langgraph/l11_persistence_order.py` (pre-existing in this branch; not written by this
session, which read, ran and reported on it). It isolates exactly the #8039 window, distinct from L4:

- **L4** (existing, not rerun per the task's constraint) kills the process *inside* a node, before
  `put_writes` is even submitted.
- **L11** lets the node finish, then races only the two saver calls: `aput_writes` (pending writes for
  the completed task) vs. `aput` (the superseding checkpoint), on **ordinary channels** (not
  `DeltaChannel` — the case #8039 reports and the case our graphs use).

Two probes, three forced interleavings (`natural`, `writes-delay` artificially slows `aput_writes`,
`put-delay` artificially slows `aput`):

- **A. Ordering probe** — timeline only, no crash: does `aput` ever get entered while a write is still
  open?
- **B. Consequence probe** — `SIGKILL` the process at the first `put:enter` where a write is open, then
  resume in a fresh process, and check whether the node's side effect ran once (replayed) or twice
  (re-executed).

Command:
```bash
docker compose -f docker/docker-compose.yml run --rm --no-deps dev \
  python spikes/nikhil/langgraph/l11_persistence_order.py
```

## 6. Results (this run, full output retained in session log)

**A. Ordering is not enforced in any mode** — `order_enforced_all_modes: false`. `put:enter` was
logged while a write was still open 4/4 (natural), 4/4 (writes-delay) and 3/3 (put-delay) times. This
confirms the engine gives no ordering guarantee, matching §3A.

**B. Consequence — the crash outcome differs by mode, exactly as #8039 predicts:**

| Mode | Trials | Duplicate effect (re-executed) | Exactly-once |
|---|---|---|---|
| natural | 2 | 0/2 | 2/2 |
| writes-delay (forces writes to commit first) | 2 | 0/2 | 2/2 |
| **put-delay** (forces put to win the race) | 2 | **2/2** | 0/2 |

Under `put-delay`, both trials show `checkpoints: 2` and `effects_at_crash: {"step1": 1}` at the kill,
then `effects_after_resume: {"step1": 2, ...}` — the checkpoint for a later step was durable while
`step1`'s own write was not, so resume re-executed it and duplicated its side effect. `PRAGMA
integrity_check` was `ok` in every case; no corruption, only duplication.

Why `natural` and `writes-delay` stayed safe here, and why that is not a guarantee: our installed
`AsyncSqliteSaver.aput` and `.aput_writes` both take the *same* `self.lock` (an `asyncio.Lock` on the
saver instance) before touching the connection, and `AsyncBackgroundExecutor.submit` schedules both as
`asyncio.Task`s on one event loop (`run_coroutine_threadsafe` to that loop), not on a real OS
`ThreadPoolExecutor`. The original #8039 report used the **sync** `SqliteSaver` + `BackgroundExecutor`
(a genuine `ThreadPoolExecutor`), where two OS threads race and the outcome is host-CPU-dependent
(a 1-vCPU container vs. a 16-thread desktop gave opposite, each-consistent-per-host results in the
upstream repro). Our async path's single-event-loop cooperative scheduling happens to let the
earlier-submitted `aput_writes` task usually reach the lock first — but "usually," driven by scheduling
order, is not an engine contract, and `cuhawk`'s 2026-11-30 reproduction explicitly reports both
`SyncPregelLoop` **and** `AsyncPregelLoop` exhibit the unordered `put`-before-`put_writes` entry on
langgraph 1.2.24. `put-delay` reproduced the failure mode on this host in 2/2 trials with no change to
hardware — only to which coroutine's internal step was artificially slowed. 2 trials per mode is a
demonstration of reachability, not a statistical bound; a true duplication rate on this host under
natural scheduling was not established (L4/L5's 20-30 run budget was spent on the node-crash window,
per the task's "do not redo the 20 kill tests" constraint).

## 7. Remaining risks

- The exact natural-scheduling duplication *rate* on our target host/container is unmeasured (only 2
  natural trials ran, both safe). Upstream reports (`MounirMeziani`, 2026-10-19) show it can vary
  run-to-run on one machine, not just host-to-host: "15 duplicated, 5 exactly-once" over 20 runs with
  no injected delay. Our "natural mode is safe" result is not something to rely on across hosts or
  future code changes.
- This spike used ordinary channel writes matching our planned state shape; it did not test a mixed
  graph where some channels are `DeltaChannel` (which *would* get the ordering guarantee) and some are
  not — not currently planned for Saakshya but worth flagging if that changes.
- No merged upstream fix exists to adopt or wait for on a realistic timeline; the two candidate PRs are
  closed unmerged for process reasons (missing issue link), not because the fix was rejected.

## 8. Recommendation

**VERIFIED RISK.**

The persistence-ordering defect in LangGraph issue #8039 is real, present in our exact pinned stack
(`langgraph==1.2.24`), not fixed upstream, and this session reproduced its duplicate-side-effect
consequence directly (2/2 trials under forced `put-delay`) — not inferred from a passing SIGKILL test
elsewhere. It does **not**, on its own, overturn the KEEP-LangGraph verdict, because ADR 0003 /
Spike L's condition 2 already requires every store write to be idempotent *for the independent reason*
that `interrupt()` and mid-node crashes (L1-L4) cause normal re-execution. That same idempotency
requirement is exactly what the upstream thread converges on as the mitigation for #8039: key each
effect on the logical write (`task_id`/operation id), not on "the checkpointer said this step is done."
`store/agent_writer.py`'s idempotent-upsert requirement therefore also covers this window — but only if
every write path actually goes through it, with no store write that trusts "checkpoint committed" as a
substitute for its own idempotency key.

**Action for the plan, not for this session to make:** treat condition 2 of ADR 0003 ("writes are
idempotent") as covering the #8039 window explicitly, not just node re-execution after `interrupt()`/
crash. No change to D9 itself. Re-check this issue's upstream status before W1-09 (the shared-SQLite-file
validation), since a merged fix or a new reproduction at a different version would change this
assessment.
