<!-- Owner: Nikhil. W1-10 (CI/integration/contract/failure checks). Each row names the trigger,
what detects it, and what the system does — "DONE" only where a real test proves it; a row with
no test yet says so, not a guess. -->

# Failure modes

Five failure modes this block's brief names explicitly. Each is a trigger that the system must
never turn into silent data loss, a hung run, or an auto-approval.

| # | Failure | Trigger | Detected by | System behaviour | Evidence |
|---|---|---|---|---|---|
| 1 | Store busy | A second connection tries to write while another holds `BEGIN IMMEDIATE` open, past `sqlite.busy_timeout_ms` | SQLite itself (`sqlite3.OperationalError: database is locked`) | `db.transaction()`'s `except BaseException: ROLLBACK; raise` — the caller sees the real exception, no partial write is left committed. The caller (worker/API) decides retry policy; this layer never swallows it. | `tests/architecture/test_failure_modes.py::test_store_busy_rolls_back_and_raises` |
| 2 | Agent raises | An agent's `run()` throws (a bug, an `AgentOutput` construction that fails pydantic validation) | `orchestrator.guarded.call_agent`'s `try/except Exception` | A synthesised `AgentStatus.FAILED` `AgentOutput` (architecture.md line 167's `guarded()`); the node marks `failed_agent`; the graph routes to `store.lifecycle.fail_run` — a HARD `AGENT_FAILED` objection, `CaseStatus.AGENT_FAILED`, `RUN_FAILED` audited. Never a silent pass to the next node. | `tests/architecture/test_failure_modes.py::test_agent_raises_becomes_failed_output`, `tests/orchestrator/test_fallback_on_failure.py` |
| 3 | Agent returns `FAILED` (no exception) | An agent itself decides it cannot proceed and returns `AgentOutput(status=FAILED, ...)` gracefully | The node reading `output.status` after `guarded.call_agent` returns | Identical routing to #2 — the graph does not distinguish "agent raised" from "agent reported FAILED itself"; both reach `fail_run`. | `tests/architecture/test_failure_modes.py::test_agent_returns_failed_status_without_raising` |
| 4 | Job abandoned | A `RUNNING` job's `heartbeat_at` is stale past `worker.abandoned_after_s`, and `attempt` has already reached `max_attempts` | `store.jobs.sweep_abandoned` (via `orchestrator.sweeper.run_once`) | The job moves to `ABANDONED` (not requeued — attempts are exhausted), `JOB_ABANDONED` audited with `actor_kind=SYSTEM`. The case is left at whatever status its last successful transition reached; nothing auto-approves or auto-rejects it. A human (or Nikhil's own re-triage) must act — there is no automatic re-enqueue past `max_attempts`. | `tests/architecture/test_failure_modes.py::test_sweeper_abandons_job_past_max_attempts`, `tests/store/test_jobs.py` (the underlying `sweep_abandoned` behaviour) |
| 5 | Policy file hash mismatch | A case's run is pinned to one policy bundle hash (D14: "pinned by hash per case"), and the bundle a later evaluation would load no longer matches it | **Not enforceable yet** — no `kernel/policy`/`config/policy/` bundle loader exists (Saket's work, still a scaffold per `STATUS.md`), so there is no real bundle hash to compare against. `store.lifecycle.begin_run` pins `AgentInput`/`CaseState`'s required `policy_hash` once per run (`graph.PROVISIONAL_POLICY_HASH` today) via `cases.update_run_status`'s `COALESCE`, which is **already** write-once: a second `begin_run` call with a different hash does not silently replace the pinned one. | `tests/architecture/test_failure_modes.py::test_policy_hash_is_pinned_once_and_not_silently_replaced` (proves the pinning primitive is write-once; does **not** prove a real mismatch is detected and refused — that needs Saket's bundle loader) |

Row 5 is the one genuine gap: there is nothing yet that *compares* a freshly-loaded policy
bundle's hash against a case's pinned one and refuses to proceed on a mismatch, because there
is no bundle loader to load from. When `kernel/policy` lands, that comparison belongs next to
wherever the Policy node loads its bundle, raising (so `guarded()` turns it into the same
`AGENT_FAILED` path as rows 2/3) rather than silently evaluating against the wrong policy.
