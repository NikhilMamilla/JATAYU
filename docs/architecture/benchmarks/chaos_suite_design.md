# W3-SW-02 chaos suite: scope and design note

Owner: Sathwik. Status: **scope, 15 Dec 2026.** Code (written by Nikhil as a backstop): harness and K1 to K4 merged (#306); K5 to K8 merged (#313); K9 and K10 merged (#321), K10 passing since the hardening 44 fix (#326); K11 to K16 PLANNED. Kill points accepted by Nikhil on 15 Dec (section 7); the K15 case status was answered on 21 Dec (decision 69, section 7 item 2); the `RECORD_REPLACED` rule was amended on 21 Dec (decision 70, section 7 item 3). Code is Week 4.

The suite is Week 4 (board: 1.5 days, reassigned from Nikhil's parked list). It needs Nikhil's list of kill points, which is his row 6 small item (Fri 18 to Mon 21 Dec). The kill points below are my **proposal** for that list. Nothing is built until he confirms or replaces it.

Board acceptance: "kill the worker at each node, restart, same final state, no duplicate rows, hash chain verifies." Tests go in `tests/chaos/` (CODEOWNERS: Nikhil) under the existing `chaos` pytest marker, which `make check` (`test-unit`) excludes.

## 1. What exists today (read on `integration` `dfe64e7`)

- `tests/orchestrator/test_kill9_recovery.py`: a child process SIGKILLs itself when the graph asks for Credit Risk. The sweeper requeues the job, and a second worker runs it to the gate. The store's metrics and findings then equal a clean run's.
- `tests/orchestrator/test_worker_process_kill9.py`: the same through the real worker process. The kill is placed from outside with a `sitecustomize.py` on the first worker's `PYTHONPATH`, so the worker code is untouched.
- `tests/orchestrator/test_crash_recovery.py`: a worker that claims a job and never completes it.
- Recovery model (`orchestrator/worker.py`, `store/jobs.py`):
  - no mid-graph checkpoint; a requeued job re-runs the graph from the start;
  - every agent write is idempotent on its own id; a different second write is replaced with one `RECORD_REPLACED` audit event, only while the run is `RUNNING`;
  - `sweep_abandoned` requeues a `RUNNING` job whose heartbeat is older than `abandoned_after_s` (`JOB_REQUEUED`), or marks it `ABANDONED` once `attempt` reaches `max_attempts` (`JOB_ABANDONED`). Since #286 (hardening item 30, on `integration` `11b0c72`), when that job's run is still the case's live run, the same transaction sets the run `FAILED` and the case `INTERRUPTED`, with a `RUN_FAILED` event after `JOB_ABANDONED`;
  - the `worker:` block of `config/app.yaml` sets 60 s and 5.
- Ingestion child process (`ingestion/child/parent.py`): deadline gives `E-ING-001`, `MemoryError` under the cap gives `E-ING-002`, and a crash or signal kill gives `E-ING-003`.

So one kill point (before Credit Risk) is covered, on scenario A only. The suite generalises it.

## 2. Failure injections (PROPOSED kill-point list)

Each kill is placed from outside the code under test, with the same `sitecustomize.py` or registry-wrapper technique as the existing tests. No production code changes for the suite.

| Id | Where | How |
|---|---|---|
| K1 to K9 | At the start of each graph node (`intake`, `cash_flow`, `fraud`, `credit_risk`, `policy_pass1`, `structuring`, `policy_pass2`, `challenger`, `cam_writer`), before the agent runs | SIGKILL when `registry.resolve` is asked for that node's agent (Policy twice: by stage). With the real policy bundle wired, the graph builds Policy, Structuring and the Challenger through its own factories and never asks the registry, so K5 to K8 wrap `graph.make_policy_run` (call 1 is pass 1, K5; call 2 is pass 2, K7), `make_structuring_run` (K6) and `make_challenger_run` (K8) instead; the graph calls them inside each node at run time (#313). |
| K10 | `cash_flow_recheck` on scenario B (Fraud's REQUEST_RECHECK loop) | SIGKILL when Cash-Flow is resolved the second time |
| K11 | Inside an agent, after its first write and before its last | SIGKILL from a wrapper on the agent writer after N writes (N = 1 and N = half), for Cash-Flow and Fraud |
| K12 | Inside a store transaction, before commit | SIGKILL from a wrapper just before `COMMIT` |
| K13 | After the graph reaches the gate, before the job is marked `SUCCEEDED` | SIGKILL after `graph.run_once` returns |
| K14 | Lost ownership: the first worker is paused (SIGSTOP) past `abandoned_after_s`, a second worker claims the job, then the first resumes (SIGCONT) | process signals |
| K15 | The same kill on every attempt | SIGKILL at K4 on every run, up to `max_attempts` |
| K16 | SQLite busy or locked during an agent write | a second connection holds a write lock past the busy timeout |

Kept out unless Nikhil's list adds them:
- the ingestion child's own failures (Hansika's tests already cover `E-ING-001` to `003`);
- the upload chunk path (`E-UPL-006`, Hansika's #249);
- the officer's decision write;
- power loss or file-system corruption (we rely on SQLite's journal; not simulated);
- several hosts, network partitions, an Ollama crash (no LLM in the graph's deterministic path).

## 3. Expected fail-closed outcomes (assertions for every injection)

For K1 to K14, after recovery (sweeper, then a second worker):

| Id | Assertion |
|---|---|
| A1 | The store equals a clean, uninterrupted run of the same case. Metrics, findings, policy results, objections, the proposal and the claims are compared by id and by payload, not only by id. |
| A2 | No duplicate rows. The number of `RECORD_REPLACED` and of `POLICY_RESULTS_REPLACED` events after the replay equals that scenario's clean-run baseline and never exceeds it: A 0, B 1, B-single 0, C 0 (decision 70; B's one is Fraud's re-check loop rewriting its `GST_BANK_MISMATCH` finding on the second pass). A replaced record keeps the same evidence ids as in the clean run. A kill never adds a replacement. Policy replay (hardening 43, #363): Pass 1 and pass 2 judge disjoint rules, so a clean run logs none. A replace is logged only when the same rule of the same run is written again with a row that differs in outcome, value or evidence ids. An identical rewrite logs nothing. (#363 compares the whole stored row, so a difference in any other field of the row, such as the threshold, reason code, clause or stage, is logged too.) Tested after the kills at K6 to K8 (scenario A), K9 and the K12 CAM Writer kill (all four scenarios). |
| A3 | `verify_chain` returns `None` (the audit chain is intact). The sequence of audit actions equals the clean run's plus one `JOB_REQUEUED` per requeue. That is my expectation; any other difference (for example a second `RUN_STARTED` or `CASE_STATUS_CHANGED`) is reported as a finding, not written into the test as accepted. Since hardening 42 (#357), `begin_run` audits `CASE_STATUS_CHANGED` only when the status changes: a requeued job finds the case already `RUNNING`, so a recovered run has no second `CASE_STATUS_CHANGED`, and the sequence is the clean one plus exactly one `JOB_REQUEUED`. The full sequence is asserted after K1 to K4, K11 (Cash-Flow and Fraud writes), K12 (Cash-Flow, Policy and CAM Writer transactions) and K14 on scenario A, and after K13 on all four scenarios. |
| A4 | The case ends at `AWAITING_APPROVAL` (the gate). It never reaches an officer decision state by itself, and never while a job is still `RUNNING`. |
| A5 | The job ends `SUCCEEDED` exactly once, with `attempt` = kills + 1. No job is completed by a worker that lost ownership (K14: the first worker returns `False` and leaves the job alone). |
| A6 | Nothing from the documents (narration, amounts) appears on the killed process's stderr or in any log. |

For K13 (after the gate, before the job is marked `SUCCEEDED`): the run is already complete, so the second worker does not run the graph again. A `SUCCEEDED` job after K13 carries `last_error_code` `SUPERSEDED`. The audit sequence is the clean one plus one `JOB_REQUEUED`.

For K15 (every attempt killed): after `max_attempts`, the job is `ABANDONED` with one `JOB_ABANDONED` event, the chain verifies, and the case is not approvable. It also asserts the case status, which Nikhil set in decision 69 (#286):
- the run is `FAILED` and the case is `INTERRUPTED`;
- `RUN_FAILED` comes after `JOB_ABANDONED`;
- the case is not approvable (E-DEC-001), and a new run can start from `INTERRUPTED`.

For K16 (lock): the write fails as a store error reported by the agent, not raised past it. A lock fails the run closed: `RUN_FAILED` is written, the case is `AGENT_FAILED` and not approvable, and the job ends `SUCCEEDED` on its first attempt, so the sweeper does not pick it up again. There is no retry (hardening row 45, PLANNED), and an officer starts a new run. There must be no partial row: the table holds exactly the rows of the writes before the locked one.

## 4. Matrix and cost (PROPOSED)

- Scenarios: A, B, B-single and C, each on development seed 1 only (never a hold-out seed).
- K1 to K9 run on all four scenarios. K10 runs on B only. K11 to K16 run on A.
- That is about 45 subprocess runs. At a few seconds each the suite takes a few minutes, so it stays under the `chaos` marker and out of `make check`. Nikhil decides whether CI runs it nightly or on demand.
- Waits are bounded and come from config; no wall-clock sleep longer than the abandon window, which the tests shorten through the sweeper's arguments, as the existing tests do. Hardening item 2 (the 120 s waits) applies here too.

## 5. Work list (PROPOSED, Week 4, after Nikhil's list)

| Step | Files | Estimate |
|---|---|---|
| 1. Shared harness: kill placement, clean-run comparison (A1 to A6) | `tests/chaos/harness.py` | 0.4 day |
| 2. K1 to K10 on the four scenarios | `tests/chaos/test_kill_each_node.py` | 0.4 day |
| 3. K11 to K13 (inside agent, inside transaction, after the gate) | `tests/chaos/test_kill_inside_writes.py` | 0.3 day |
| 4. K14 to K16 (lost ownership, give-up, lock) | `tests/chaos/test_ownership_and_give_up.py` | 0.3 day |
| 5. PR, with every finding reported and none fixed in another owner's code without asking | none | 0.1 day |

## 6. Open questions for Nikhil

1. Is this the kill-point list, or what do you change?
2. Which case status should a case show after its job is `ABANDONED` (K15)?
3. Should `RECORD_REPLACED` be zero on every replay (A2)? My reading is yes, from the existing tests.
4. Are the ingestion child and upload kill points in scope, or do they stay with Hansika?
5. Should the suite run nightly in CI, or on demand?

## 7. Decisions (Nikhil, 15 Dec 2026)

Nikhil's answers to the questions in section 6:

1. **Kill points:** K1 to K16 (section 2) are the kill-point list, accepted as written.
2. **Status after `ABANDONED` (K15):** answered on Mon 21 Dec, decision 69, implemented in #286 (hardening item 30). The run is `FAILED` and the case `INTERRUPTED`, in the same transaction, with `RUN_FAILED` after `JOB_ABANDONED`. `INTERRUPTED` is never approvable, and a new run starts from it. K15 asserts exactly this (section 3).
3. **`RECORD_REPLACED`:** must be zero on every replay. A2 stands as written (it also counts `POLICY_RESULTS_REPLACED`). **Amended by decision 70 (Mon 21 Dec 2026, #308):** group 1 (#306) showed that scenario B's clean, uninterrupted run already has one `RECORD_REPLACED`, so "zero" became "equal to the scenario's clean-run baseline (A 0, B 1, B-single 0, C 0), never above it, evidence ids of a replaced record unchanged". A2 in section 3 now says this. Whether the re-check pass should rewrite a finding with a different payload at all stays open; decision 70 does not change it.
4. **Ingestion child and upload kill points:** these stay with Hansika and are out of this suite.
5. **When it runs:** on demand, and once before gate G4 (Fri 25 Dec). It does not run nightly in CI.
