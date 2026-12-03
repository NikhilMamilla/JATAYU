"""T-ORC: a second run on the same case gets `run_no + 1` and does not touch the first run's
rows (each run's bank statements/findings/etc. are scoped by `run_no`, master.md 8.3)."""

from __future__ import annotations

import sqlite3

import pytest
from tests.orchestrator.conftest import FakeClock

from saakshya.contracts.enums import CaseStatus
from saakshya.orchestrator import lifecycle as orch_lifecycle
from saakshya.store import db, lifecycle
from saakshya.store.repos import cases

pytestmark = pytest.mark.unit


def test_second_run_increments_run_no_and_leaves_first_run_untouched(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case = lifecycle.create_case(
        conn, clock, applicant_name="Second Run Co", created_by="user-1", request_id="req-1"
    )
    first_state = orch_lifecycle.start_and_run(conn, clock, case.case_id, request_id="req-2")
    assert first_state.run_no == 1

    # A case stays AWAITING_APPROVAL until an officer acts; sending it back (request 5d:
    # `start_run` now refuses a second run on the same case while a prior one is pending
    # review) is what makes a second run legitimate here.
    with db.transaction(conn):
        cases.update_case_status(
            conn,
            case_id=case.case_id,
            status=CaseStatus.SENT_BACK,
            current_run_no=first_state.run_no,
            at=clock.now(),
        )
    second_state = orch_lifecycle.start_and_run(conn, clock, case.case_id, request_id="req-3")
    assert second_state.run_no == 2

    first_run = cases.get_run(conn, case.case_id, 1)
    second_run = cases.get_run(conn, case.case_id, 2)
    assert first_run is not None
    assert second_run is not None
    assert first_run.run_id != second_run.run_id
    # The first run's own row is unchanged by the second run.
    assert first_run.status == "SUCCEEDED"
    assert first_run.finished_at is not None
