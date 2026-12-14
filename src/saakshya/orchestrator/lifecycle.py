"""The orchestrator's own entry point for starting and running a case end to end (architecture.md
5.2's repository layout lists this file at L4, distinct from `store.lifecycle`, which owns the
store-transactional case/run state changes `graph.py` calls into).

Owner: Nikhil. Allowed imports: contracts, store, llm, kernel, ingestion, agents.

This is a convenience composition, not new behaviour: `start_run` (enqueue the job) then
`worker.run_one_job` (claim and run it) — useful for a demo script, a test, or any caller that
wants a run driven synchronously in one call, without a separate long-running worker process.
"""

from __future__ import annotations

import sqlite3

from saakshya.contracts.ids import CaseId
from saakshya.contracts.ports import Clock
from saakshya.contracts.state import CaseState
from saakshya.kernel.policy import PolicyBundle
from saakshya.orchestrator import graph, policy_wiring, scorecard_wiring, worker
from saakshya.store import lifecycle as store_lifecycle
from saakshya.store.repos import cases


def start_and_run(
    conn: sqlite3.Connection,
    clock: Clock,
    case_id: CaseId,
    *,
    request_id: str,
    worker_id: str = "inline-worker",
    agents_timeout_s: dict[str, int] | None = None,
    policy_bundle: PolicyBundle | None = None,
) -> CaseState:
    """Start the next run for `case_id` and drive it to completion in this call. Returns the
    `CaseState` snapshot `graph.run_once` produced.

    Without `policy_bundle`, the active bundle is loaded first (`policy_wiring`): an invalid,
    missing or duplicated policy file raises `PolicyInvalid` before the run is queued, so
    nothing is written and no case state changes. The pinned scorecard is loaded the same way
    (`scorecard_wiring`): a missing, invalid or changed scorecard file refuses before any write."""
    bundle = policy_bundle if policy_bundle is not None else policy_wiring.load_active_bundle()
    scorecard_wiring.load_scorecard()
    case = store_lifecycle.start_run(conn, clock, case_id, request_id=request_id)
    assert case.current_run_no is not None
    run_no = case.current_run_no
    claimed = worker.run_one_job(
        conn,
        clock,
        worker_id=worker_id,
        agents_timeout_s=agents_timeout_s,
        policy_bundle=bundle,
    )
    if not claimed:  # pragma: no cover - defensive: start_run always enqueues a claimable job
        raise RuntimeError(
            f"no claimable job for case {case_id!r} run {run_no} right after start_run"
        )
    final_case = store_lifecycle.get_status(conn, case_id)
    assert final_case is not None
    run = cases.get_run(conn, case_id, run_no)
    assert run is not None
    return CaseState(
        case_id=case_id,
        run_id=run.run_id,
        run_no=run_no,
        status=final_case.status,
        current_node=graph.NODE_HUMAN_GATE
        if final_case.status.value == "AWAITING_APPROVAL"
        else graph.NODE_RUN_FAILED,
        challenger_rounds=0,
        policy_hash=run.policy_hash or graph.PROVISIONAL_POLICY_HASH,
    )
