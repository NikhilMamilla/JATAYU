"""T-FAIL (W1-10): the five failure modes `docs/architecture/failure_modes.md` documents.
Store busy, an agent raising, an agent gracefully reporting `FAILED`, a job exhausting its
retries, and the policy-hash pinning primitive (the bundle comparison itself is tested in
`tests/orchestrator/test_policy_wiring.py`) — each proven, or proven absent, rather than assumed.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from tests.architecture.conftest import FakeClock

from saakshya.contracts.agent_io import AgentContext, AgentInput, AgentOutput, Budget
from saakshya.contracts.enums import AgentName, AgentStatus
from saakshya.orchestrator import graph, guarded, sweeper
from saakshya.store import db, jobs, lifecycle
from saakshya.store.agent_writer import StoreAgentWriter
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.db import connect_and_migrate
from saakshya.store.repos import cases
from saakshya.store.repos.evidence import StoreEvidenceResolver

pytestmark = pytest.mark.unit

_CASE_ID = "CASE-FAIL01"


def _agent_input(clock: FakeClock) -> AgentInput:
    return AgentInput(
        case_id=_CASE_ID,
        run_id="RUN-FAIL01-0001",
        run_no=1,
        agent=AgentName.CASH_FLOW,
        correlation_id="corr-1",
        policy_hash=graph.PROVISIONAL_POLICY_HASH,
        budget=Budget(max_tokens=0, max_llm_calls=0, max_wall_s=30),
        attempt=1,
    )


def _ctx(conn: sqlite3.Connection, clock: FakeClock) -> AgentContext:
    resolver = StoreEvidenceResolver(conn)
    from saakshya.orchestrator.ports_stub import NotWiredFormulaPort, NotWiredPolicyEnginePort

    return AgentContext(
        case=StoreCaseReader(conn, case_id=_CASE_ID, run_no=1),
        out=StoreAgentWriter(
            conn, clock, resolver, case_id=_CASE_ID, run_no=1, agent=AgentName.CASH_FLOW
        ),
        clock=clock,
        budget=Budget(max_tokens=0, max_llm_calls=0, max_wall_s=30),
        llm=None,
        resolver=resolver,
        formulas=NotWiredFormulaPort(),
        policy=NotWiredPolicyEnginePort(),
    )


# ------------------------------------------------------------------ 1. store busy
def test_store_busy_rolls_back_and_raises(tmp_path: Path) -> None:
    db_path = str(tmp_path / "busy.sqlite")
    holder = connect_and_migrate(db_path, busy_timeout_ms=50)
    contender = db.connect(db_path, busy_timeout_ms=50)
    holder.execute("BEGIN IMMEDIATE")
    holder.execute(
        "INSERT INTO cases (case_id, applicant_name, status, case_version, current_run_no, "
        "policy_hash, created_by, synthetic, created_at, updated_at) VALUES "
        "('CASE-HOLD', 'Holder', 'DRAFT', 1, NULL, NULL, 'u', 0, '2026-01-01', '2026-01-01')"
    )
    try:
        with pytest.raises(sqlite3.OperationalError), db.transaction(contender):
            contender.execute(
                "INSERT INTO cases (case_id, applicant_name, status, case_version, "
                "current_run_no, policy_hash, created_by, synthetic, created_at, updated_at) "
                "VALUES ('CASE-CONTEND', 'Contender', 'DRAFT', 1, NULL, NULL, 'u', 0, "
                "'2026-01-01', '2026-01-01')"
            )
    finally:
        holder.execute("ROLLBACK")
        holder.close()
    # The failed transaction left no partial write: a fresh connection sees nothing contended.
    checker = connect_and_migrate(db_path)
    assert checker.execute("SELECT 1 FROM cases WHERE case_id = 'CASE-CONTEND'").fetchone() is None
    checker.close()
    contender.close()


# ------------------------------------------------------------------ 2. agent raises
def test_agent_raises_becomes_failed_output(conn: sqlite3.Connection, clock: FakeClock) -> None:
    def _broken(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
        raise RuntimeError("boom")

    output = guarded.call_agent(_broken, _ctx(conn, clock), _agent_input(clock))
    assert output.status == AgentStatus.FAILED
    assert output.errors[0].code == guarded.ERROR_AGENT_RAISED


# ------------------------------------------------------------------ 3. agent reports FAILED
def test_agent_returns_failed_status_without_raising(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    def _graceful_failure(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
        del ctx
        return AgentOutput(
            case_id=inp.case_id,
            run_id=inp.run_id,
            agent=inp.agent,
            status=AgentStatus.FAILED,
            duration_ms=1,
        )

    output = guarded.call_agent(_graceful_failure, _ctx(conn, clock), _agent_input(clock))
    assert output.status == AgentStatus.FAILED
    assert output.errors == ()  # the agent reported this itself; guarded() added nothing


# ------------------------------------------------------------------ 4. job abandoned
def test_sweeper_abandons_job_past_max_attempts(conn: sqlite3.Connection, clock: FakeClock) -> None:
    case = lifecycle.create_case(
        conn, clock, applicant_name="Abandon Co", created_by="user-1", request_id="req-1"
    )
    with db.transaction(conn):
        job_id = jobs.enqueue(conn, case_id=case.case_id, run_no=1, max_attempts=1, at=clock.now())
        jobs.claim_next(conn, worker_id="worker-1", at=clock.now())
    clock.advance(120)  # past abandoned_after_s: the heartbeat set at claim time is now stale
    touched = sweeper.run_once(conn, clock, abandoned_after_s=60, max_attempts=1)
    assert job_id in touched
    row = conn.execute("SELECT status FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
    assert row["status"] == "ABANDONED"
    events = lifecycle.list_audit(conn, case.case_id)
    assert any(e.action.value == "JOB_ABANDONED" for e in events)


# ------------------------------------------------------------------ 5. policy hash pinning
def test_policy_hash_is_pinned_once_and_a_mismatch_is_refused(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """Not a *real-bundle* mismatch detector (none exists yet — see `failure_modes.md` row 5,
    which needs Saket's policy-bundle loader): proves the pinning primitive itself fails
    closed, rather than silently re-pinning, when asked to pin a second, different hash."""
    case = lifecycle.create_case(
        conn, clock, applicant_name="Policy Pin Co", created_by="user-1", request_id="req-1"
    )
    lifecycle.start_run(conn, clock, case.case_id, request_id="req-2")
    lifecycle.begin_run(conn, clock, case.case_id, 1, policy_hash="a" * 64, request_id="req-3")

    # Idempotent: the same hash again is a no-op, not an error.
    lifecycle.begin_run(conn, clock, case.case_id, 1, policy_hash="a" * 64, request_id="req-4")

    with pytest.raises(lifecycle.PolicyHashMismatchError):
        lifecycle.begin_run(conn, clock, case.case_id, 1, policy_hash="b" * 64, request_id="req-5")

    run = cases.get_run(conn, case.case_id, 1)
    assert run is not None
    assert run.policy_hash == "a" * 64
