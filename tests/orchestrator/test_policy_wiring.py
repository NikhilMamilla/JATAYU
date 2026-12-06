"""W2-NK-03: the policy bundle is loaded once at worker start, its real hash is pinned on the run,
the Policy agent runs for real, and a hash mismatch fails closed (failure mode 5)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from synthetic.scenarios import build_scenario_a
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle

from saakshya.contracts.enums import CaseStatus, ObjectionStatus
from saakshya.kernel.policy import PolicyInvalid
from saakshya.kernel.policy.schema import PolicyStage
from saakshya.orchestrator import graph, policy_wiring, worker
from saakshya.store import lifecycle
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.repos import cases
from saakshya.store.repos import objections as objections_repo

pytestmark = pytest.mark.unit


def test_active_bundle_loads_and_has_a_real_hash() -> None:
    bundle = policy_wiring.load_active_bundle()
    assert len(bundle.policy_hash) == 64
    assert bundle.policy_hash != graph.PROVISIONAL_POLICY_HASH


def test_bad_policy_file_refuses_to_start(tmp_path: Path) -> None:
    (tmp_path / "bad.yaml").write_text("rules: [unclosed", encoding="utf-8")
    with pytest.raises(PolicyInvalid) as err:
        policy_wiring.load_active_bundle(tmp_path)
    assert err.value.code.startswith("E-POL-")


@pytest.mark.parametrize("files", [0, 2])
def test_zero_or_two_policy_files_refuse_to_start(tmp_path: Path, files: int) -> None:
    for i in range(files):
        (tmp_path / f"p{i}.yaml").write_text("x: 1", encoding="utf-8")
    with pytest.raises(PolicyInvalid):
        policy_wiring.load_active_bundle(tmp_path)


def _start(conn: sqlite3.Connection, clock: FakeClock) -> str:
    bundle, _label = build_scenario_a(1)
    case_id = seed_case_from_bundle(conn, clock, bundle)
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    return case_id


def test_scenario_a_runs_policy_pass_one_for_real_with_the_real_hash(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    policy = policy_wiring.load_active_bundle()
    case_id = _start(conn, clock)
    state = graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1",
        policy_bundle=policy,
    )
    assert state.status == CaseStatus.AWAITING_APPROVAL
    assert state.policy_hash == policy.policy_hash
    run = cases.get_run(conn, case_id, 1)
    assert run is not None and run.policy_hash == policy.policy_hash
    pre_rules = [r for r in policy.rules if r.stage == PolicyStage.PRE_STRUCTURING]
    assert len(pre_rules) == 11
    results = StoreCaseReader(conn, case_id=case_id, run_no=1).policy_results()
    assert sorted(r.rule_id for r in results) == sorted(r.rule_id for r in pre_rules)


def test_a_bundle_that_differs_from_the_pinned_hash_fails_the_run_closed(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """Failure mode 5: the run was pinned to another bundle (the policy file changed between a
    run's first claim and its requeue). The Policy agent fails with `POLICY_HASH_MISMATCH`, the
    run ends in `AGENT_FAILED` with the HARD objection, and no policy result is written."""
    policy = policy_wiring.load_active_bundle()
    case_id = _start(conn, clock)
    lifecycle.begin_run(conn, clock, case_id, 1, policy_hash="a" * 64, request_id="req-pin")
    state = graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1",
        policy_bundle=policy,
    )
    assert state.status == CaseStatus.AGENT_FAILED
    assert state.policy_hash == "a" * 64
    assert [e.code for e in state.errors] == ["POLICY_HASH_MISMATCH"]
    (objection,) = objections_repo.list_objections(conn, case_id, 1)
    assert objection.code == "AGENT_FAILED" and objection.status == ObjectionStatus.OPEN
    assert StoreCaseReader(conn, case_id=case_id, run_no=1).policy_results() == ()


def test_without_a_bundle_the_run_keeps_the_provisional_hash(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case_id = _start(conn, clock)
    state = graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1",
    )
    assert state.policy_hash == graph.PROVISIONAL_POLICY_HASH


def test_worker_passes_the_bundle_through_and_pins_its_hash(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    policy = policy_wiring.load_active_bundle()
    case_id = _start(conn, clock)
    assert worker.run_one_job(conn, clock, worker_id="w1", policy_bundle=policy)
    run = cases.get_run(conn, case_id, 1)
    assert run is not None and run.policy_hash == policy.policy_hash
    assert len(StoreCaseReader(conn, case_id=case_id, run_no=1).policy_results()) == 11
