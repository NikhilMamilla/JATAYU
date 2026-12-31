"""Hardening item 30: a job the sweeper abandons must not leave its case RUNNING forever.

When `sweep_abandoned` marks a job `ABANDONED`, the run it was working on becomes `FAILED` and the
case becomes `INTERRUPTED`, in the same transaction as the `JOB_ABANDONED` event, with a
`RUN_FAILED` audit event. The officer can start a new run from `INTERRUPTED`, and an
`INTERRUPTED` case is never approvable (E-DEC-001)."""

from __future__ import annotations

import sqlite3
from datetime import timedelta

import pytest
from tests.store.conftest import FakeClock
from tests.store.policy_seed import SEEDED_RULES, seed_passing_hard_result
from tests.store.sealed import sealed, stored_hashes

from saakshya.contracts.cam import CamSentence, CamVersion
from saakshya.contracts.decision import DecisionRequest
from saakshya.contracts.enums import CaseStatus, Role
from saakshya.contracts.proposal import LoanProposal
from saakshya.contracts.risk import RiskGrade
from saakshya.store import db, jobs, lifecycle
from saakshya.store.decisions import StaleApprovalError
from saakshya.store.repos import cam_versions, proposals, users
from saakshya.store.repos import cases as cases_repo

pytestmark = pytest.mark.unit


def _running_case(conn: sqlite3.Connection, clock: FakeClock, *, begin: bool = True) -> str:
    """A case whose run 1 was started and claimed by a worker (and begun, unless `begin` is
    False), with `max_attempts=1` so the first stale sweep abandons it."""
    case = lifecycle.create_case(
        conn, clock, applicant_name="Abandon Co", created_by="user-1", request_id="req-1"
    )
    lifecycle.start_run(conn, clock, case.case_id, request_id="req-2", max_job_attempts=1)
    with db.transaction(conn):
        claimed = jobs.claim_next(conn, worker_id="worker-1", at=clock.now())
    assert claimed is not None and claimed.case_id == case.case_id
    if begin:
        lifecycle.begin_run(conn, clock, case.case_id, 1, policy_hash="a" * 64, request_id="req-3")
    return case.case_id


def _sweep(conn: sqlite3.Connection, clock: FakeClock, *, max_attempts: int = 1) -> tuple[str, ...]:
    later = clock.now() + timedelta(seconds=120)
    with db.transaction(conn):
        return jobs.sweep_abandoned(conn, at=later, abandoned_after_s=60, max_attempts=max_attempts)


def _actions(conn: sqlite3.Connection, case_id: str) -> list[str]:
    return [e.action.value for e in lifecycle.list_audit(conn, case_id)]


def test_t_jab_01_abandoned_job_fails_the_run_and_interrupts_the_case(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case_id = _running_case(conn, clock)
    touched = _sweep(conn, clock)
    assert len(touched) == 1
    job = conn.execute("SELECT status FROM jobs WHERE job_id = ?", (touched[0],)).fetchone()
    assert job["status"] == "ABANDONED"
    run = cases_repo.get_run(conn, case_id, 1)
    assert run is not None
    assert run.status == "FAILED"
    assert run.finished_at is not None
    case = lifecycle.get_status(conn, case_id)
    assert case is not None
    assert case.status == CaseStatus.INTERRUPTED
    assert case.current_run_no == 1
    actions = _actions(conn, case_id)
    assert actions.count("JOB_ABANDONED") == 1
    assert actions.count("RUN_FAILED") == 1
    seq = {e.action.value: e.seq for e in lifecycle.list_audit(conn, case_id)}
    assert seq["JOB_ABANDONED"] < seq["RUN_FAILED"]  # list_audit is newest first; seq is the order
    assert lifecycle.verify_audit_chain(conn) is None


def test_t_jab_02_a_job_claimed_but_never_begun_also_interrupts_the_case(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case_id = _running_case(conn, clock, begin=False)
    assert lifecycle.get_status(conn, case_id).status == CaseStatus.QUEUED  # type: ignore[union-attr]
    _sweep(conn, clock)
    run = cases_repo.get_run(conn, case_id, 1)
    assert run is not None and run.status == "FAILED"
    assert lifecycle.get_status(conn, case_id).status == CaseStatus.INTERRUPTED  # type: ignore[union-attr]


def test_t_jab_03_the_job_run_and_case_change_in_one_transaction(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case_id = _running_case(conn, clock)
    later = clock.now() + timedelta(seconds=120)
    with pytest.raises(RuntimeError, match="rollback"), db.transaction(conn):
        jobs.sweep_abandoned(conn, at=later, abandoned_after_s=60, max_attempts=1)
        raise RuntimeError("rollback")
    job = conn.execute("SELECT status FROM jobs WHERE case_id = ?", (case_id,)).fetchone()
    assert job["status"] == "RUNNING"
    run = cases_repo.get_run(conn, case_id, 1)
    assert run is not None and run.status == "RUNNING"
    assert lifecycle.get_status(conn, case_id).status == CaseStatus.RUNNING  # type: ignore[union-attr]
    assert "JOB_ABANDONED" not in _actions(conn, case_id)
    assert "RUN_FAILED" not in _actions(conn, case_id)


def test_t_jab_04_a_requeue_leaves_the_run_and_the_case_alone(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case_id = _running_case(conn, clock)
    _sweep(conn, clock, max_attempts=5)
    job = conn.execute("SELECT status FROM jobs WHERE case_id = ?", (case_id,)).fetchone()
    assert job["status"] == "QUEUED"
    run = cases_repo.get_run(conn, case_id, 1)
    assert run is not None and run.status == "RUNNING"
    assert lifecycle.get_status(conn, case_id).status == CaseStatus.RUNNING  # type: ignore[union-attr]
    assert "RUN_FAILED" not in _actions(conn, case_id)


def test_t_jab_05_a_case_that_moved_on_is_not_touched(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """The abandoned job's run is no longer the case's live run (the case already reached the
    human gate): the job is ABANDONED as before, and nothing else changes."""
    case_id = _running_case(conn, clock)
    lifecycle.reach_human_gate(conn, clock, case_id, 1, request_id="req-4")
    before = lifecycle.get_status(conn, case_id)
    _sweep(conn, clock)
    assert lifecycle.get_status(conn, case_id) == before
    run = cases_repo.get_run(conn, case_id, 1)
    assert run is not None and run.status == "SUCCEEDED"
    assert "RUN_FAILED" not in _actions(conn, case_id)


def test_t_jab_06_a_new_run_starts_from_interrupted(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case_id = _running_case(conn, clock)
    _sweep(conn, clock)
    record = lifecycle.start_run(conn, clock, case_id, request_id="req-9")
    assert record.status == CaseStatus.QUEUED
    assert record.current_run_no == 2
    with db.transaction(conn):
        claimed = jobs.claim_next(conn, worker_id="worker-2", at=clock.now())
    assert claimed is not None
    assert (claimed.case_id, claimed.run_no) == (case_id, 2)


def test_t_jab_07_an_interrupted_case_is_never_approvable(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """Even with a complete, passing packet for run 1 already written, APPROVE on an
    INTERRUPTED case is refused with E-DEC-001 and no decision is written."""
    case_id = _running_case(conn, clock)
    with db.transaction(conn):
        proposals.insert_proposal(
            conn,
            sealed(
                LoanProposal(
                    proposal_id="PROP-JAB1",
                    case_id=case_id,
                    run_no=1,
                    amount_paise=5_00_000,
                    tenure_months=6,
                    emi_paise=90_000,
                    rate_bps=1100,
                    binding_constraint="REQUESTED",
                    risk_grade=RiskGrade.A,
                    sanctionable=True,
                    rounding_unit_paise=1_00_000,
                    proposal_hash="d" * 64,
                )
            ),
            at=clock.now(),
        )
        cam_versions.insert_cam_version(
            conn,
            sealed(
                CamVersion(
                    cam_id="CAM-JAB1",
                    case_id=case_id,
                    run_no=1,
                    version_no=1,
                    sentences=(
                        CamSentence(
                            sentence_id="SENT-JAB1",
                            section="summary",
                            claim_ids=("CLAIM-1",),
                            template="x",
                            rendered_text="x",
                        ),
                    ),
                    deleted_count=0,
                    cam_hash="e" * 64,
                )
            ),
            at=clock.now(),
        )
        seed_passing_hard_result(conn, case_id, 1, clock.now())
        users.insert_user(
            conn,
            user_id="officer-jab1",
            username="officer-jab1",
            password_hash="x",
            role=Role.OFFICER,
            at=clock.now(),
        )
    _sweep(conn, clock)
    case = lifecycle.get_status(conn, case_id)
    assert case is not None and case.status == CaseStatus.INTERRUPTED
    with pytest.raises(StaleApprovalError):
        lifecycle.submit_decision(
            conn,
            clock,
            DecisionRequest(
                case_id=case_id,
                kind="APPROVE",
                case_version=case.case_version,
                run_no=1,
                **stored_hashes(conn, case_id),
                idempotency_key="idem-jab-approve",
            ),
            "officer-jab1",
            request_id="req-10",
            required_rule_ids=SEEDED_RULES,
        )
    assert conn.execute("SELECT COUNT(*) AS n FROM decisions").fetchone()["n"] == 0
    assert lifecycle.get_status(conn, case_id).status == CaseStatus.INTERRUPTED  # type: ignore[union-attr]
