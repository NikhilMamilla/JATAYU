"""Part 1 of the approval-invariant hole fix: `begin_run`/`reach_human_gate`/`fail_run` must
refuse a late or duplicate worker's call for a `(case_id, run_no)` that is no longer live,
raising `StaleRunError` and writing nothing — before this fix, `reach_human_gate` could move an
already-`APPROVED` case back to `AWAITING_APPROVAL`, letting a second `finalize_decision`
through (DECISIONS_LOG, 2026-12-03 entry)."""

from __future__ import annotations

import sqlite3

import pytest
from tests.store.conftest import FakeClock
from tests.store.policy_seed import SEEDED_RULES, seed_passing_hard_result
from tests.store.sealed import sealed, stored_hashes

from saakshya.contracts.cam import CamSentence, CamVersion
from saakshya.contracts.decision import DecisionRequest
from saakshya.contracts.enums import AgentName, CaseStatus, Role
from saakshya.contracts.proposal import LoanProposal
from saakshya.contracts.risk import RiskGrade
from saakshya.store import db, lifecycle
from saakshya.store.repos import cam_versions, proposals, users
from saakshya.store.repos import cases as cases_repo

pytestmark = pytest.mark.unit

_ALL_STATUSES = tuple(CaseStatus)
_BEGIN_RUN_ALLOWED = (CaseStatus.QUEUED, CaseStatus.RUNNING)
_IN_PROGRESS_ALLOWED = (CaseStatus.RUNNING,)


def _case_at(
    conn: sqlite3.Connection, clock: FakeClock, *, status: CaseStatus, run_no: int = 1
) -> str:
    case = lifecycle.create_case(
        conn, clock, applicant_name="Guard Co", created_by="user-1", request_id="req-1"
    )
    with db.transaction(conn):
        cases_repo.update_case_status(
            conn, case_id=case.case_id, status=status, current_run_no=run_no, at=clock.now()
        )
    return case.case_id


@pytest.mark.parametrize("status", [s for s in _ALL_STATUSES if s not in _BEGIN_RUN_ALLOWED])
def test_begin_run_refuses_every_disallowed_status(
    conn: sqlite3.Connection, clock: FakeClock, status: CaseStatus
) -> None:
    case_id = _case_at(conn, clock, status=status)
    before = lifecycle.get_status(conn, case_id)
    with pytest.raises(lifecycle.StaleRunError):
        lifecycle.begin_run(conn, clock, case_id, 1, policy_hash="a" * 64, request_id="req-2")
    after = lifecycle.get_status(conn, case_id)
    assert after == before


@pytest.mark.parametrize("status", [s for s in _ALL_STATUSES if s not in _IN_PROGRESS_ALLOWED])
def test_reach_human_gate_refuses_every_disallowed_status(
    conn: sqlite3.Connection, clock: FakeClock, status: CaseStatus
) -> None:
    case_id = _case_at(conn, clock, status=status)
    before = lifecycle.get_status(conn, case_id)
    with pytest.raises(lifecycle.StaleRunError):
        lifecycle.reach_human_gate(conn, clock, case_id, 1, request_id="req-2")
    after = lifecycle.get_status(conn, case_id)
    assert after == before


@pytest.mark.parametrize("status", [s for s in _ALL_STATUSES if s not in _IN_PROGRESS_ALLOWED])
def test_fail_run_refuses_every_disallowed_status(
    conn: sqlite3.Connection, clock: FakeClock, status: CaseStatus
) -> None:
    case_id = _case_at(conn, clock, status=status)
    before = lifecycle.get_status(conn, case_id)
    with pytest.raises(lifecycle.StaleRunError):
        lifecycle.fail_run(
            conn, clock, case_id, 1, failed_agent=AgentName.CASH_FLOW, request_id="req-2"
        )
    after = lifecycle.get_status(conn, case_id)
    assert after == before


def test_reach_human_gate_refuses_when_the_run_row_itself_is_not_running(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case = lifecycle.create_case(
        conn, clock, applicant_name="Run Row Co", created_by="user-1", request_id="req-1"
    )
    lifecycle.start_run(conn, clock, case.case_id, request_id="req-2")
    lifecycle.begin_run(conn, clock, case.case_id, 1, policy_hash="a" * 64, request_id="req-3")
    lifecycle.reach_human_gate(conn, clock, case.case_id, 1, request_id="req-4")
    # The run row is now SUCCEEDED; case.status is AWAITING_APPROVAL, not RUNNING, so a second
    # call is already refused by the case-status guard — force case.status back to RUNNING
    # (as a resurrected late worker's own begin_run replay might) to isolate the run-row check.
    with db.transaction(conn):
        cases_repo.update_case_status(
            conn, case_id=case.case_id, status=CaseStatus.RUNNING, current_run_no=1, at=clock.now()
        )
    with pytest.raises(lifecycle.StaleRunError):
        lifecycle.reach_human_gate(conn, clock, case.case_id, 1, request_id="req-5")


def test_fail_run_refuses_when_the_run_row_itself_is_not_running(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case = lifecycle.create_case(
        conn, clock, applicant_name="Run Row Co 2", created_by="user-1", request_id="req-1"
    )
    lifecycle.start_run(conn, clock, case.case_id, request_id="req-2")
    lifecycle.begin_run(conn, clock, case.case_id, 1, policy_hash="a" * 64, request_id="req-3")
    lifecycle.reach_human_gate(conn, clock, case.case_id, 1, request_id="req-4")
    with db.transaction(conn):
        cases_repo.update_case_status(
            conn, case_id=case.case_id, status=CaseStatus.RUNNING, current_run_no=1, at=clock.now()
        )
    with pytest.raises(lifecycle.StaleRunError):
        lifecycle.fail_run(
            conn, clock, case.case_id, 1, failed_agent=AgentName.CASH_FLOW, request_id="req-5"
        )


def test_begin_run_refuses_a_run_no_that_is_not_the_cases_current_run(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case = lifecycle.create_case(
        conn, clock, applicant_name="Wrong Run Co", created_by="user-1", request_id="req-1"
    )
    lifecycle.start_run(conn, clock, case.case_id, request_id="req-2")
    lifecycle.begin_run(conn, clock, case.case_id, 1, policy_hash="a" * 64, request_id="req-3")
    with pytest.raises(lifecycle.StaleRunError):
        lifecycle.begin_run(conn, clock, case.case_id, 2, policy_hash="a" * 64, request_id="req-4")


def test_begin_run_replay_on_a_running_run_is_still_idempotent(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case = lifecycle.create_case(
        conn, clock, applicant_name="Replay Co", created_by="user-1", request_id="req-1"
    )
    lifecycle.start_run(conn, clock, case.case_id, request_id="req-2")
    lifecycle.begin_run(conn, clock, case.case_id, 1, policy_hash="a" * 64, request_id="req-3")
    replayed = lifecycle.begin_run(
        conn, clock, case.case_id, 1, policy_hash="a" * 64, request_id="req-4"
    )
    assert replayed.status == CaseStatus.RUNNING
    run = cases_repo.get_run(conn, case.case_id, 1)
    assert run is not None
    assert run.status == "RUNNING"


def test_late_begin_run_after_approval_is_refused_and_leaves_one_decision(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """The exact repro: APPROVE, then a late/duplicate worker's begin_run + reach_human_gate
    must not resurrect the case for a second decision."""
    case = lifecycle.create_case(
        conn, clock, applicant_name="Repro Co", created_by="user-1", request_id="req-1"
    )
    lifecycle.start_run(conn, clock, case.case_id, request_id="req-2")
    lifecycle.begin_run(conn, clock, case.case_id, 1, policy_hash="a" * 64, request_id="req-3")
    lifecycle.reach_human_gate(conn, clock, case.case_id, 1, request_id="req-4")
    with db.transaction(conn):
        proposals.insert_proposal(
            conn,
            sealed(
                LoanProposal(
                    proposal_id="PROP-GUARD1",
                    case_id=case.case_id,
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
                    cam_id="CAM-GUARD1",
                    case_id=case.case_id,
                    run_no=1,
                    version_no=1,
                    sentences=(
                        CamSentence(
                            sentence_id="SENT-GUARD1",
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
        seed_passing_hard_result(conn, case.case_id, 1, clock.now())
        users.insert_user(
            conn,
            user_id="officer-guard1",
            username="officer-guard1",
            password_hash="x",
            role=Role.OFFICER,
            at=clock.now(),
        )
    ready = lifecycle.get_status(conn, case.case_id)
    assert ready is not None
    approved = lifecycle.submit_decision(
        conn,
        clock,
        DecisionRequest(
            case_id=case.case_id,
            kind="APPROVE",
            case_version=ready.case_version,
            run_no=1,
            **stored_hashes(conn, case.case_id),
            idempotency_key="idem-guard-approve",
        ),
        "officer-guard1",
        request_id="req-5",
        required_rule_ids=SEEDED_RULES,
    )
    assert approved.kind.value == "APPROVE"

    # A late/duplicate worker replaying the stale job tries begin_run again for run 1.
    with pytest.raises(lifecycle.StaleRunError):
        lifecycle.begin_run(conn, clock, case.case_id, 1, policy_hash="a" * 64, request_id="req-6")

    final = lifecycle.get_status(conn, case.case_id)
    assert final is not None
    assert final.status == CaseStatus.APPROVED
    count = conn.execute("SELECT COUNT(*) AS n FROM decisions").fetchone()["n"]
    assert count == 1
