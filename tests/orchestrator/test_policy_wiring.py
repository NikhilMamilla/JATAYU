"""W2-NK-03: the policy bundle is loaded once at worker start, its real hash is pinned on the run,
the Policy agent runs for real, and a hash mismatch fails closed (failure mode 5)."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle
from tests.orchestrator.scripted import scripted
from tests.store.policy_seed import ACTIVE_RULES
from tests.store.test_decisions import _PROPOSAL_HASH, _proposal

from saakshya.contracts.decision import DecisionKind, DecisionRequest
from saakshya.contracts.enums import AgentName, CaseStatus, ObjectionStatus, Role, RuleKind
from saakshya.kernel.policy import PolicyInvalid
from saakshya.kernel.policy.schema import PolicyStage
from saakshya.orchestrator import graph, policy_wiring, worker
from saakshya.orchestrator import lifecycle as orch_lifecycle
from saakshya.store import db, lifecycle
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.decisions import (
    OpenCriticalObjectionError,
    PolicyBlockedError,
    finalize_decision,
)
from saakshya.store.repos import cam_versions, cases, proposals, users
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


def test_scenario_a_runs_both_policy_passes_for_real_with_the_real_hash(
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
    assert len(pre_rules) == 12
    results = StoreCaseReader(conn, case_id=case_id, run_no=1).policy_results()
    # Pass 1 judged the 12 pre-structuring rules; pass 2 judged the proposal-stage rules on the
    # real Structuring proposal (step 8; before it, no proposal existed and they were UNKNOWN).
    assert sorted(r.rule_id for r in results) == sorted(r.rule_id for r in policy.rules)
    proposal_ids = {r.rule_id for r in policy.rules if r.stage == PolicyStage.PROPOSAL}
    assert {r.outcome for r in results if r.rule_id in proposal_ids} == {"PASS"}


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
    assert len(StoreCaseReader(conn, case_id=case_id, run_no=1).policy_results()) == len(
        policy.rules
    )


def test_start_and_run_with_a_bad_policy_file_refuses_before_any_write(
    conn: sqlite3.Connection, clock: FakeClock, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "bad.yaml").write_text("rules: [unclosed", encoding="utf-8")
    monkeypatch.setattr(policy_wiring, "POLICY_DIR", tmp_path)
    case = lifecycle.create_case(
        conn, clock, applicant_name="Bad Policy Co", created_by="user-1", request_id="req-1"
    )
    before = conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
    with pytest.raises(PolicyInvalid) as err:
        orch_lifecycle.start_and_run(conn, clock, case.case_id, request_id="req-2")
    assert err.value.code.startswith("E-POL-")
    assert cases.latest_run_no(conn, case.case_id) is None
    assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0] == before


def test_start_and_run_loads_the_real_bundle_by_default(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case_id = seed_case_from_bundle(conn, clock, build_scenario_a(1)[0])
    state = orch_lifecycle.start_and_run(conn, clock, case_id, request_id="req-1")
    assert state.policy_hash == policy_wiring.load_active_bundle().policy_hash


@pytest.mark.parametrize(
    "builder", [build_scenario_a, build_scenario_b, build_scenario_c], ids=["A", "B", "C"]
)
def test_scenarios_reach_the_gate_and_a_hard_policy_result_blocks_approve(
    conn: sqlite3.Connection,
    clock: FakeClock,
    builder: Callable[[int], Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Invariants only (no counts, so real agents landing later cannot break it): the run ends
    at the human gate with no agent error, one result per rule of both stages exists, and APPROVE
    is refused with E-DEC-006 exactly when some HARD result is FAIL or UNKNOWN."""
    policy = policy_wiring.load_active_bundle()
    # The proposal below is hand-built, so Structuring is a scripted no-op (step 8): the proposal-stage
    # rules stay UNKNOWN, as this test's invariant was written for.
    monkeypatch.setattr(
        graph,
        "make_structuring_run",
        lambda bundle, planner: scripted(AgentName.STRUCTURING, []),
    )
    case_id = seed_case_from_bundle(conn, clock, builder(1)[0])
    state = orch_lifecycle.start_and_run(conn, clock, case_id, request_id="req-1")
    assert state.status == CaseStatus.AWAITING_APPROVAL
    assert state.errors == ()
    results = StoreCaseReader(conn, case_id=case_id, run_no=1).policy_results()
    assert len(results) == len(policy.rules)
    hard_blocked = any(
        r.kind == RuleKind.HARD and r.outcome in ("FAIL", "UNKNOWN") for r in results
    )

    # The stub Structuring agent writes no proposal, so seed one as the decision check's
    # freshness step needs it; the officer then tries to APPROVE.
    with db.transaction(conn):
        users.insert_user(
            conn,
            user_id="officer-1",
            username="officer-1",
            password_hash="x",
            role=Role.OFFICER,
            at=clock.now(),
        )
        proposals.insert_proposal(conn, _proposal(case_id=case_id), at=clock.now())
    # Setup only (W2-SK-05): the CAM Writer is real, so the run already has its CAM; the request is
    # built against that CAM's hash instead of a seeded one. No assertion below is changed.
    real_cam = cam_versions.latest_cam_version(conn, case_id, 1)
    assert real_cam is not None
    case = cases.get_case(conn, case_id)
    assert case is not None
    request = DecisionRequest(
        case_id=case_id,
        kind=DecisionKind.APPROVE,
        case_version=case.case_version,
        run_no=1,
        proposal_hash=_PROPOSAL_HASH,
        cam_hash=real_cam.cam_hash,
        idempotency_key="idem-key-0000001",
    )
    # Since W2-NK-06 the real Challenger runs in the graph. For a HARD FAIL or UNKNOWN result it
    # raises an OPEN CHK_POLICY_HARD objection, and an open objection refuses APPROVE (E-DEC-002)
    # before the policy check (E-DEC-006) is reached. Both refusals mean "blocked by a HARD result",
    # so the invariant is unchanged: refused exactly when some HARD result is FAIL or UNKNOWN. The
    # policy refusal itself (E-DEC-006) is pinned in tests/orchestrator/test_hard_rule_not_overridable.py
    # and tests/store/test_decisions.py; here we also check the Challenger raised the objection.
    open_hard_objections = [
        o
        for o in StoreCaseReader(conn, case_id=case_id, run_no=1).objections()
        if o.code == "CHK_POLICY_HARD" and o.status == ObjectionStatus.OPEN
    ]
    assert bool(open_hard_objections) == hard_blocked
    refused = False
    try:
        finalize_decision(
            conn,
            clock,
            request,
            actor_user_id="officer-1",
            request_id="req-2",
            required_rule_ids=ACTIVE_RULES,
        )
    except (PolicyBlockedError, OpenCriticalObjectionError):
        refused = True
        last = conn.execute(
            "SELECT error_code FROM audit_log WHERE case_id = ? ORDER BY seq DESC LIMIT 1",
            (case_id,),
        ).fetchone()
        assert last["error_code"] in ("E-DEC-002", "E-DEC-006")
    assert refused == hard_blocked
