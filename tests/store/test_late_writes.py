"""A worker that comes back late may add nothing: its run is over, or a newer run has taken its place."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable

import pytest
from tests.store.conftest import FakeClock
from tests.store.test_agent_writer import (
    _CASE_ID,
    _cam_version,
    _finding,
    _metric,
    _objection,
    _policy_result,
    _proposal,
    _risk,
    _seed_case_and_evidence,  # noqa: F401  (autouse fixture)
    _writer,
)

from saakshya.contracts.enums import AgentName, CaseStatus, Severity
from saakshya.contracts.messages import AgentMessage
from saakshya.store import db
from saakshya.store.agent_writer import StoreAgentWriter
from saakshya.store.lifecycle import StaleRunError
from saakshya.store.repos import cases

pytestmark = pytest.mark.unit

MESSAGE = AgentMessage(
    msg_id="MSG-LATE",
    run_id="RUN-1",
    frm=AgentName.FRAUD,
    to=AgentName.CASH_FLOW,
    kind="FINDING",
    severity=Severity.INFO,
    code="NOTE",
    text="late",
)
WRITES: dict[str, tuple[AgentName, Callable[[StoreAgentWriter], None]]] = {
    "findings": (AgentName.CASH_FLOW, lambda w: w.write_finding(_finding(AgentName.CASH_FLOW))),
    "metrics": (AgentName.CASH_FLOW, lambda w: w.write_metric(_metric())),
    "objections": (
        AgentName.CHALLENGER,
        lambda w: w.write_objection(_objection(AgentName.CHALLENGER)),
    ),
    "messages": (AgentName.FRAUD, lambda w: w.write_message(MESSAGE)),
    "risk_assessments": (AgentName.CREDIT_RISK, lambda w: w.write_risk_assessment(_risk())),
    "policy_results": (AgentName.POLICY, lambda w: w.write_policy_results((_policy_result(),))),
    "proposals": (AgentName.STRUCTURING, lambda w: w.write_proposal(_proposal())),
    "cam_versions": (AgentName.CAM_WRITER, lambda w: w.write_cam_version(_cam_version())),
}


def _runs(conn: sqlite3.Connection, clock: FakeClock, *runs: str, case: CaseStatus) -> None:
    """Runs 1, 2, ... with these states; the last one is the current run of the case."""
    with db.transaction(conn):
        for n, status in enumerate(runs, start=1):
            cases.insert_run(
                conn,
                run_id=f"RUN-{n}",
                case_id=_CASE_ID,
                run_no=n,
                status=status,
                policy_hash=None,
                at=clock.now(),
            )
        cases.update_case_status(
            conn, case_id=_CASE_ID, status=case, current_run_no=len(runs), at=clock.now()
        )


@pytest.mark.parametrize(
    ("runs", "case"),
    [
        (("RUNNING", "RUNNING"), CaseStatus.RUNNING),
        (("FAILED", "QUEUED"), CaseStatus.QUEUED),
        (("SUCCEEDED",), CaseStatus.AWAITING_APPROVAL),
        (("SUCCEEDED",), CaseStatus.APPROVED),
        (("FAILED",), CaseStatus.AGENT_FAILED),
    ],
    ids=["newer-run-runs", "newer-run-waits", "at-the-gate", "approved", "failed"],
)
@pytest.mark.parametrize("table", WRITES)
def test_run_1_adds_nothing_once_it_is_over(
    conn: sqlite3.Connection, clock: FakeClock, table: str, runs: tuple[str, ...], case: CaseStatus
) -> None:
    _runs(conn, clock, *runs, case=case)
    agent, write = WRITES[table]
    with pytest.raises(StaleRunError):
        write(_writer(conn, clock, agent=agent))
    assert conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0


@pytest.mark.parametrize("table", WRITES)
def test_the_running_run_can_write(conn: sqlite3.Connection, clock: FakeClock, table: str) -> None:
    _runs(conn, clock, "FAILED", "RUNNING", case=CaseStatus.RUNNING)
    with db.transaction(conn):  # the rows above are for run 1: make it the current, running one
        cases.update_run_status(conn, case_id=_CASE_ID, run_no=1, status="RUNNING", at=clock.now())
        cases.update_case_status(
            conn, case_id=_CASE_ID, status=CaseStatus.RUNNING, current_run_no=1, at=clock.now()
        )
    agent, write = WRITES[table]
    write(_writer(conn, clock, agent=agent))
    assert conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 1
