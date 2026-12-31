"""An old worker writes while the newer run of the same case works: the newer run ends as if the old one never came."""

from __future__ import annotations

import sqlite3
from typing import Any

import pytest
from synthetic.scenarios import build_scenario_a
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle

from saakshya.contracts.agent_io import AgentContext, AgentInput
from saakshya.contracts.enums import AgentName, CaseStatus
from saakshya.orchestrator import graph, policy_wiring, worker
from saakshya.store import audit_chain, db, lifecycle
from saakshya.store.repos import bank_statements, cases, parsed_docs

pytestmark = pytest.mark.unit

TABLES = (
    "findings",
    "metrics",
    "objections",
    "messages",
    "risk_assessments",
    "policy_results",
    "proposals",
    "cam_versions",
    "runs",
    "cases",
)


def _stored(conn: sqlite3.Connection, case_id: str) -> dict[str, list[tuple[Any, ...]]]:
    """Everything of the case, and the job of run 2. Only the job of run 1 may still change."""
    found = {
        t: [tuple(r) for r in conn.execute(f"SELECT * FROM {t} WHERE case_id = ?", (case_id,))]
        for t in TABLES
    }
    job = conn.execute("SELECT * FROM jobs WHERE case_id = ? AND run_no = 2", (case_id,))
    return {**found, "job of run 2": [tuple(r) for r in job]}


@pytest.mark.parametrize("newer", ["finished", "still-running"])
def test_a_refused_late_write_does_not_stop_or_change_the_newer_run(
    conn: sqlite3.Connection, clock: FakeClock, monkeypatch: pytest.MonkeyPatch, newer: str
) -> None:
    policy = policy_wiring.load_active_bundle()
    bundle, _label = build_scenario_a(1)
    case_id = seed_case_from_bundle(conn, clock, bundle)
    with db.transaction(conn):  # run 2 has read the same papers; the seed gives them to run 1 only
        for statement in bundle.bank_statements:
            bank_statements.insert_bank_statement(conn, case_id, 2, statement, at=clock.now())
        for paper in (
            *bundle.gst_returns,
            *bundle.itr_returns,
            *bundle.financial_statements,
            *bundle.kyc_packs,
            *bundle.udyam_records,
            *bundle.bureau_reports,
            *bundle.loan_applications,
        ):
            parsed_docs.insert_hashed(conn, case_id, 2, paper, at=clock.now())
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    real_resolve = graph._resolve
    before: dict[str, list[tuple[Any, ...]]] = {}

    def resolve(agent: AgentName, *args: Any, **kw: Any) -> Any:
        real = real_resolve(agent, *args, **kw)

        def run(ctx: AgentContext, inp: AgentInput) -> Any:
            if inp.run_no == 1 and not before:  # this worker hangs; the case goes on without it
                lifecycle.fail_run(
                    conn, clock, case_id, 1, failed_agent=agent, request_id="req-gone"
                )
                lifecycle.start_run(conn, clock, case_id, request_id="req-2")
                if newer == "finished":
                    assert worker.run_one_job(
                        conn, clock, worker_id="worker-new", policy_bundle=policy
                    )
                else:
                    lifecycle.begin_run(
                        conn, clock, case_id, 2, policy_hash=policy.policy_hash, request_id="req-3"
                    )
                before.update(_stored(conn, case_id))
            return real(ctx, inp)

        return run if agent is AgentName.CASH_FLOW else real

    monkeypatch.setattr(graph, "_resolve", resolve)
    assert worker.run_one_job(conn, clock, worker_id="worker-old", policy_bundle=policy)

    if newer == "finished":  # the newer run did real work, all the way to the memo
        assert before["metrics"] and before["proposals"] and before["cam_versions"]
    assert _stored(conn, case_id) == before
    old = conn.execute(
        "SELECT status, last_error_code FROM jobs WHERE case_id = ? AND run_no = 1", (case_id,)
    ).fetchone()
    assert tuple(old) == ("SUCCEEDED", "SUPERSEDED")
    if newer == "still-running":  # and it can still go on to its end
        lifecycle.reach_human_gate(conn, clock, case_id, 2, request_id="req-4")
    case = cases.get_case(conn, case_id)
    assert case is not None
    assert (case.status, case.current_run_no) == (CaseStatus.AWAITING_APPROVAL, 2)
    assert audit_chain.verify_chain(conn) is None
