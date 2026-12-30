"""An error that is no agent's own (a locked database, a bug) ends the job. The case must not be left "Analysing" with
no way out: it can't be started again, removed or decided in that state."""

from __future__ import annotations

import sqlite3

import pytest
from synthetic.scenarios import build_scenario_a
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle

from saakshya.contracts.enums import CaseStatus
from saakshya.orchestrator import graph, main, sweeper, worker
from saakshya.store import lifecycle
from saakshya.store.repos import cases

pytestmark = pytest.mark.unit


def _queued(conn: sqlite3.Connection, clock: FakeClock) -> str:
    case_id = seed_case_from_bundle(conn, clock, build_scenario_a(1)[0])
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    return case_id


@pytest.mark.parametrize("where", ["begin_run", "reach_human_gate"])
def test_a_case_whose_job_broke_can_be_started_again(
    conn: sqlite3.Connection, clock: FakeClock, monkeypatch: pytest.MonkeyPatch, where: str
) -> None:
    case_id = _queued(conn, clock)

    def locked(*_: object, **__: object) -> None:
        raise sqlite3.OperationalError("database is locked")

    with monkeypatch.context() as broken:
        broken.setattr(graph.lifecycle, where, locked)
        with pytest.raises(sqlite3.OperationalError):
            worker.run_one_job(conn, clock, worker_id="w", policy_bundle=main.prepare().bundle)
    case, run = lifecycle.get_status(conn, case_id), cases.get_run(conn, case_id, 1)
    assert case is not None and case.status == CaseStatus.INTERRUPTED
    assert run is not None and run.status == "FAILED"
    actions = [e.action.value for e in lifecycle.list_audit(conn, case_id)]
    assert actions.count("RUN_FAILED") == 1
    assert lifecycle.verify_audit_chain(conn) is None

    lifecycle.start_run(conn, clock, case_id, request_id="req-2")
    assert main.serve(conn, clock, main.prepare(), until_idle=True) == 1
    case = lifecycle.get_status(conn, case_id)
    # the second run went to its end: the seed holds papers for run 1 only, so it asks for them
    assert case is not None and case.status == CaseStatus.NEEDS_DOCS


def test_a_sweep_that_finds_the_database_locked_does_not_stop_the_worker(
    conn: sqlite3.Connection, clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    _queued(conn, clock)

    def locked(*_: object, **__: object) -> tuple[str, ...]:
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(sweeper, "run_once", locked)
    assert main.serve(conn, clock, main.prepare(), until_idle=True) == 1
