"""Step 8 (W3-NK-01): the real Structuring planner is the graph's Structuring agent whenever a policy
bundle is wired. Scenarios A, B, C and B-single run through the real graph against the real store;
nothing is scripted. Nikhil. Synthetic data.

What this pins, per scenario: a sanctionable proposal and an OK `DSCR_PROFORMA` metric are stored, the HARD
rules are judged on that proposal, and the approval invariant decides: A and C have nothing open, B is blocked
by POL-FRD-001, B-single is blocked by the HARD `CHK_AGENT_INCONCLUSIVE` on `BANK_TO_GST_RATIO` (it has no GST
return, so Fraud cannot conclude; the single-account cycle itself is not seen). The failure path: a proposal
write that raises leaves the pro-forma metric, stores no proposal, and the case cannot be approved."""

from __future__ import annotations

import sqlite3

import pytest
from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle
from tests.policy.test_policy_agent import _bundle
from tests.store.policy_seed import ACTIVE_RULES

from saakshya.contracts.decision import DecisionKind, DecisionRequest
from saakshya.contracts.enums import (
    AgentName,
    BlockerClass,
    CaseStatus,
    MetricStatus,
    ObjectionStatus,
    Role,
    RuleKind,
)
from saakshya.orchestrator import graph
from saakshya.store import db, lifecycle
from saakshya.store.agent_writer import StoreAgentWriter
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.decisions import (
    OpenCriticalObjectionError,
    StaleApprovalError,
    finalize_decision,
)
from saakshya.store.repos import cam_versions, cases, policy_results, proposals, users
from saakshya.store.repos import metrics as metrics_repo

pytestmark = pytest.mark.unit

OFFICER = "officer-step8-1"

SCENARIOS = {
    "A": lambda: build_scenario_a(1)[0],
    "B": lambda: build_scenario_b(1, include_related_statements=True)[0],
    "C": lambda: build_scenario_c(1)[0],
    "B-single": lambda: build_scenario_b(1, include_related_statements=False)[0],
}


def _run(
    conn: sqlite3.Connection, clock: FakeClock, name: str, *, errors: tuple[str, ...] = ()
) -> str:
    case_id = seed_case_from_bundle(conn, clock, SCENARIOS[name]())
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    state = graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1",
        policy_bundle=_bundle(),
    )
    assert state.status == CaseStatus.AWAITING_APPROVAL
    assert tuple(e.code for e in state.errors) == errors
    with db.transaction(conn):
        users.insert_user(
            conn,
            user_id=OFFICER,
            username=OFFICER,
            password_hash="x",
            role=Role.OFFICER,
            at=clock.now(),
        )
    return case_id


def _answer_what_may_be_answered(conn: sqlite3.Connection, clock: FakeClock, case_id: str) -> None:
    for o in StoreCaseReader(conn, case_id=case_id, run_no=1).objections():
        if o.blocker_class == BlockerClass.OVERRIDABLE and o.status == ObjectionStatus.OPEN:
            lifecycle.answer_objection(
                conn,
                clock,
                objection_id=o.objection_id,
                answer_text="Explained.",
                answered_by=OFFICER,
                request_id=f"req-{o.objection_id}",
            )


def _approve(conn: sqlite3.Connection, clock: FakeClock, case_id: str, proposal_hash: str) -> None:
    cam = cam_versions.latest_cam_version(conn, case_id, 1)
    case = cases.get_case(conn, case_id)
    assert cam is not None and case is not None
    request = DecisionRequest(
        case_id=case_id,
        kind=DecisionKind.APPROVE,
        case_version=case.case_version,
        run_no=1,
        proposal_hash=proposal_hash,
        cam_hash=cam.cam_hash,
        idempotency_key="idem-step8-key-001",
        reason_text="Measured.",
    )
    finalize_decision(
        conn,
        clock,
        request,
        actor_user_id=OFFICER,
        request_id="req-final",
        required_rule_ids=ACTIVE_RULES,
    )


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_t_str_50_each_scenario_has_a_sanctionable_proposal_and_a_pro_forma_metric(
    conn: sqlite3.Connection, clock: FakeClock, name: str
) -> None:
    case_id = _run(conn, clock, name)
    proposal = proposals.latest_proposal(conn, case_id, 1)
    assert proposal is not None and proposal.sanctionable
    assert proposal.binding_constraint == "REQUESTED" and proposal.amount_paise == 200_000_000
    (proforma,) = [
        m for m in metrics_repo.list_metrics(conn, case_id, 1) if m.code == "DSCR_PROFORMA"
    ]
    assert proforma.status is MetricStatus.OK
    hard = {
        r.rule_id: r.outcome
        for r in policy_results.list_policy_results(conn, case_id, 1)
        if r.kind == RuleKind.HARD
    }
    failing = {rule for rule, outcome in hard.items() if outcome != "PASS"}
    # The proposal-stage rules judge the real proposal. B and B-single have only 3 months of bank
    # statements (April to June 2025), so POL-BNC-001 ("at most 3 returned cheques in 6 months")
    # cannot be checked: it is UNKNOWN, and a HARD rule that is unknown blocks (K1). A and C have 6
    # full months and still pass it.
    expected = {"B": {"POL-FRD-001", "POL-BNC-001"}, "B-single": {"POL-BNC-001"}}
    assert failing == expected.get(name, set())
    if name in expected:
        assert hard["POL-BNC-001"] == "UNKNOWN"  # could not be checked, not failed


@pytest.mark.parametrize("name", ["A", "C"])
def test_t_str_51_a_and_c_have_nothing_open_and_an_approve_with_the_stored_hashes_succeeds(
    conn: sqlite3.Connection, clock: FakeClock, name: str
) -> None:
    case_id = _run(conn, clock, name)
    _answer_what_may_be_answered(conn, clock, case_id)
    proposal = proposals.latest_proposal(conn, case_id, 1)
    assert proposal is not None
    _approve(conn, clock, case_id, proposal.proposal_hash)
    last = lifecycle.get_status(conn, case_id)
    assert last is not None and last.status == CaseStatus.APPROVED


def test_t_str_52_b_stays_blocked_by_the_circular_trading_rule(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case_id = _run(conn, clock, "B")
    _answer_what_may_be_answered(conn, clock, case_id)
    proposal = proposals.latest_proposal(conn, case_id, 1)
    assert proposal is not None
    with pytest.raises(OpenCriticalObjectionError):  # E-DEC-002
        _approve(conn, clock, case_id, proposal.proposal_hash)
    frd = next(
        r
        for r in policy_results.list_policy_results(conn, case_id, 1)
        if r.rule_id == "POL-FRD-001"
    )
    assert (frd.kind, frd.outcome) == (RuleKind.HARD, "FAIL")


def test_t_str_53_b_single_approve_is_refused_by_the_hard_agent_inconclusive_objection(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case_id = _run(conn, clock, "B-single")
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    (inconclusive,) = [o for o in reader.objections() if o.code == "CHK_AGENT_INCONCLUSIVE"]
    assert inconclusive.blocker_class == BlockerClass.HARD
    assert inconclusive.status == ObjectionStatus.OPEN
    assert inconclusive.owner_agent == AgentName.FRAUD
    assert "BANK_TO_GST_RATIO" in inconclusive.summary  # the single-account cycle is not seen
    _answer_what_may_be_answered(conn, clock, case_id)
    proposal = proposals.latest_proposal(conn, case_id, 1)
    assert proposal is not None
    with pytest.raises(OpenCriticalObjectionError):  # E-DEC-002
        _approve(conn, clock, case_id, proposal.proposal_hash)
    assert conn.execute("SELECT COUNT(*) FROM decisions").fetchone()[0] == 0


def test_t_str_54_a_proposal_write_that_raises_keeps_the_metric_and_the_case_cannot_be_approved(
    conn: sqlite3.Connection, clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(self: StoreAgentWriter, proposal: object) -> None:
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(StoreAgentWriter, "write_proposal", boom)
    # INCONCLUSIVE does not stop the run; the agent's error is carried in the run state
    case_id = _run(conn, clock, "A", errors=("STRUCTURING_FAILED",))
    assert proposals.latest_proposal(conn, case_id, 1) is None
    assert [
        m.status for m in metrics_repo.list_metrics(conn, case_id, 1) if m.code == "DSCR_PROFORMA"
    ] == [MetricStatus.OK]
    with pytest.raises(StaleApprovalError):  # E-DEC-001: there is no proposal to bind to
        _approve(conn, clock, case_id, "a" * 64)
    assert conn.execute("SELECT COUNT(*) FROM decisions").fetchone()[0] == 0
