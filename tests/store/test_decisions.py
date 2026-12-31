"""`finalize_decision`: the approval invariant. master.md 8.5's test list."""

from __future__ import annotations

import sqlite3
import tempfile
import threading
from pathlib import Path

import pytest
from tests.store.conftest import FakeClock
from tests.store.policy_seed import SEEDED_RULES, seed_passing_hard_result
from tests.store.sealed import sealed, stored_hashes

from saakshya.contracts.cam import CamSentence, CamVersion
from saakshya.contracts.decision import Decision, DecisionRequest
from saakshya.contracts.enums import (
    AgentName,
    BlockerClass,
    CaseStatus,
    DecisionKind,
    ObjectionStatus,
    Role,
    RuleKind,
    Severity,
)
from saakshya.contracts.ids import make_ev_id
from saakshya.contracts.objections import Objection
from saakshya.contracts.policy import PolicyResult
from saakshya.contracts.proposal import LoanProposal
from saakshya.contracts.risk import RiskGrade
from saakshya.store import db
from saakshya.store.agent_writer import StoreAgentWriter
from saakshya.store.decisions import (
    IdempotencyConflictError,
    OpenCriticalObjectionError,
    PolicyBlockedError,
    ReasonTextRequiredError,
    RoleNotAllowedError,
    StaleApprovalError,
    finalize_decision,
)
from saakshya.store.repos import cam_versions, cases, policy_results, proposals, users
from saakshya.store.repos import objections as objections_repo
from saakshya.store.repos.evidence import StoreEvidenceResolver

pytestmark = pytest.mark.unit

_CASE_ID = "CASE-DEC01"
_SHA = "c" * 64
_EV_ID = make_ev_id(_SHA, "T", 1, 1)


def _proposal(case_id: str = _CASE_ID, run_no: int = 1) -> LoanProposal:
    return sealed(
        LoanProposal(
            proposal_id="PROP-DEC1",
            case_id=case_id,
            run_no=run_no,
            amount_paise=10_00_000,
            tenure_months=12,
            emi_paise=90_000,
            rate_bps=1200,
            binding_constraint="REQUESTED",
            risk_grade=RiskGrade.B,
            sanctionable=True,
            rounding_unit_paise=1_00_000,
            proposal_hash="0" * 64,
        )
    )


def _cam_version(case_id: str = _CASE_ID, run_no: int = 1) -> CamVersion:
    sentence = CamSentence(
        sentence_id="SENT-DEC1",
        section="summary",
        claim_ids=("CLAIM-1",),
        template="x",
        rendered_text="x",
    )
    return sealed(
        CamVersion(
            cam_id="CAM-DEC1",
            case_id=case_id,
            run_no=run_no,
            version_no=1,
            sentences=(sentence,),
            deleted_count=0,
            cam_hash="0" * 64,
        )
    )


_PROPOSAL_HASH = _proposal().proposal_hash
_CAM_HASH = _cam_version().cam_hash


def _seed_ready_case(
    conn: sqlite3.Connection,
    clock: FakeClock,
    *,
    case_id: str = _CASE_ID,
    officer_id: str = "officer-1",
    role: Role = Role.OFFICER,
) -> None:
    with db.transaction(conn):
        cases.insert_case(
            conn,
            case_id=case_id,
            applicant_name="Dec Co",
            created_by="user-1",
            synthetic=True,
            at=clock.now(),
        )
        cases.update_case_status(
            conn,
            case_id=case_id,
            status=CaseStatus.AWAITING_APPROVAL,
            current_run_no=1,
            at=clock.now(),
        )
        proposals.insert_proposal(conn, _proposal(case_id=case_id), at=clock.now())
        cam_versions.insert_cam_version(conn, _cam_version(case_id=case_id), at=clock.now())
        seed_passing_hard_result(conn, case_id, 1, clock.now())
        users.insert_user(
            conn,
            user_id=officer_id,
            username=officer_id,
            password_hash="x",
            role=role,
            at=clock.now(),
        )


def _request(**overrides: object) -> DecisionRequest:
    fields: dict[str, object] = {
        "case_id": _CASE_ID,
        "kind": DecisionKind.APPROVE,
        "case_version": 2,
        "run_no": 1,
        "proposal_hash": _PROPOSAL_HASH,
        "cam_hash": _CAM_HASH,
        "idempotency_key": "idem-key-0000001",
    }
    fields.update(overrides)
    return DecisionRequest.model_validate(fields)


def test_success_path_approves_and_sanctions_the_ledger(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _seed_ready_case(conn, clock)
    decision = finalize_decision(
        conn,
        clock,
        _request(),
        actor_user_id="officer-1",
        request_id="req-1",
        required_rule_ids=SEEDED_RULES,
    )
    assert decision.kind == DecisionKind.APPROVE
    case = cases.get_case(conn, _CASE_ID)
    assert case is not None
    assert case.status == CaseStatus.APPROVED
    ledger_row = conn.execute(
        "SELECT status FROM ledger_drafts WHERE case_id = ?", (_CASE_ID,)
    ).fetchone()
    assert ledger_row["status"] == "SANCTIONED"


def test_wrong_role_is_rejected(conn: sqlite3.Connection, clock: FakeClock) -> None:
    _seed_ready_case(conn, clock, officer_id="analyst-1", role=Role.ANALYST)
    with pytest.raises(RoleNotAllowedError):
        finalize_decision(
            conn,
            clock,
            _request(),
            actor_user_id="analyst-1",
            request_id="req-1",
            required_rule_ids=SEEDED_RULES,
        )
    events = conn.execute(
        "SELECT error_code FROM audit_log WHERE case_id = ? ORDER BY seq DESC LIMIT 1", (_CASE_ID,)
    ).fetchone()
    assert events["error_code"] == "E-DEC-003"


@pytest.mark.parametrize("kind", list(DecisionKind))
def test_a_disabled_officer_is_refused_and_nothing_is_stored(
    conn: sqlite3.Connection, clock: FakeClock, kind: DecisionKind
) -> None:
    _seed_ready_case(conn, clock)
    conn.execute("UPDATE users SET active = 0 WHERE user_id = 'officer-1'")
    with pytest.raises(RoleNotAllowedError):
        finalize_decision(
            conn,
            clock,
            _request(kind=kind, reason_text="SYNTHETIC reason"),
            actor_user_id="officer-1",
            request_id="req-1",
            required_rule_ids=SEEDED_RULES,
        )
    case = cases.get_case(conn, _CASE_ID)
    assert case is not None and case.status == CaseStatus.AWAITING_APPROVAL
    assert conn.execute("SELECT COUNT(*) FROM decisions").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM ledger_drafts").fetchone()[0] == 0
    events = conn.execute("SELECT action, error_code, actor_user_id FROM audit_log").fetchall()
    assert [tuple(e) for e in events] == [("DECISION_REFUSED", "E-DEC-003", "officer-1")]


def test_an_officer_disabled_after_the_decision_gets_no_replay(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _seed_ready_case(conn, clock)
    finalize_decision(
        conn,
        clock,
        _request(),
        actor_user_id="officer-1",
        request_id="req-1",
        required_rule_ids=SEEDED_RULES,
    )
    conn.execute("UPDATE users SET active = 0 WHERE user_id = 'officer-1'")
    with pytest.raises(RoleNotAllowedError):
        finalize_decision(
            conn,
            clock,
            _request(),
            actor_user_id="officer-1",
            request_id="req-2",
            required_rule_ids=SEEDED_RULES,
        )
    assert conn.execute("SELECT COUNT(*) FROM decisions").fetchone()[0] == 1


def test_stale_case_version_is_rejected(conn: sqlite3.Connection, clock: FakeClock) -> None:
    _seed_ready_case(conn, clock)
    with pytest.raises(StaleApprovalError):
        finalize_decision(
            conn,
            clock,
            _request(case_version=99),
            actor_user_id="officer-1",
            request_id="req-1",
            required_rule_ids=SEEDED_RULES,
        )


def test_stale_proposal_hash_is_rejected(conn: sqlite3.Connection, clock: FakeClock) -> None:
    _seed_ready_case(conn, clock)
    with pytest.raises(StaleApprovalError):
        finalize_decision(
            conn,
            clock,
            _request(proposal_hash="f" * 64),
            actor_user_id="officer-1",
            request_id="req-1",
            required_rule_ids=SEEDED_RULES,
        )


def test_stale_cam_hash_is_rejected(conn: sqlite3.Connection, clock: FakeClock) -> None:
    _seed_ready_case(conn, clock)
    with pytest.raises(StaleApprovalError):
        finalize_decision(
            conn,
            clock,
            _request(cam_hash="f" * 64),
            actor_user_id="officer-1",
            request_id="req-1",
            required_rule_ids=SEEDED_RULES,
        )


def test_wrong_status_is_rejected(conn: sqlite3.Connection, clock: FakeClock) -> None:
    _seed_ready_case(conn, clock)
    with db.transaction(conn):
        cases.update_case_status(
            conn, case_id=_CASE_ID, status=CaseStatus.RUNNING, current_run_no=1, at=clock.now()
        )
    with pytest.raises(StaleApprovalError):
        finalize_decision(
            conn,
            clock,
            _request(case_version=3),
            actor_user_id="officer-1",
            request_id="req-1",
            required_rule_ids=SEEDED_RULES,
        )


def test_open_critical_objection_blocks_approval(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _seed_ready_case(conn, clock)
    objection = Objection(
        objection_id="OBJ-DEC1",
        code="AGENT_FAILED",
        severity=Severity.CRITICAL,
        blocker_class=BlockerClass.HARD,
        owner_agent=AgentName.FRAUD,
        raised_by=AgentName.CHALLENGER,
        summary="critical",
        status=ObjectionStatus.OPEN,
    )
    with db.transaction(conn):
        objections_repo.insert_objection(conn, _CASE_ID, 1, objection, at=clock.now())
    with pytest.raises(OpenCriticalObjectionError):
        finalize_decision(
            conn,
            clock,
            _request(),
            actor_user_id="officer-1",
            request_id="req-1",
            required_rule_ids=SEEDED_RULES,
        )
    events = conn.execute(
        "SELECT error_code FROM audit_log WHERE case_id = ? ORDER BY seq DESC LIMIT 1", (_CASE_ID,)
    ).fetchone()
    assert events["error_code"] == "E-DEC-002"


def _llm_objection(obj_id: str, status: ObjectionStatus = ObjectionStatus.OPEN) -> Objection:
    return Objection(
        objection_id=obj_id,
        code="AGENT_FAILED",
        severity=Severity.LOW,
        blocker_class=BlockerClass.OVERRIDABLE,
        owner_agent=AgentName.FRAUD,
        raised_by=AgentName.CHALLENGER,
        origin="LLM",
        basis="INFERRED",
        summary="advisory",
        status=status,
    )


def _rule_objection(obj_id: str) -> Objection:
    return Objection(
        objection_id=obj_id,
        code="AGENT_FAILED",
        severity=Severity.CRITICAL,
        blocker_class=BlockerClass.HARD,
        owner_agent=AgentName.FRAUD,
        raised_by=AgentName.CHALLENGER,
        summary="critical",
        status=ObjectionStatus.OPEN,
    )


def test_case_with_only_llm_origin_open_objection_approves(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """D5: an LLM-origin objection is advisory and never blocks approval."""
    _seed_ready_case(conn, clock)
    with db.transaction(conn):
        objections_repo.insert_objection(
            conn, _CASE_ID, 1, _llm_objection("OBJ-LLM1"), at=clock.now()
        )
    decision = finalize_decision(
        conn,
        clock,
        _request(),
        actor_user_id="officer-1",
        request_id="req-1",
        required_rule_ids=SEEDED_RULES,
    )
    assert decision.kind == DecisionKind.APPROVE


def test_case_with_rule_origin_hard_objection_is_refused(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _seed_ready_case(conn, clock)
    with db.transaction(conn):
        objections_repo.insert_objection(
            conn, _CASE_ID, 1, _rule_objection("OBJ-RULE1"), at=clock.now()
        )
    with pytest.raises(OpenCriticalObjectionError):
        finalize_decision(
            conn,
            clock,
            _request(),
            actor_user_id="officer-1",
            request_id="req-1",
            required_rule_ids=SEEDED_RULES,
        )


def test_case_with_both_llm_and_rule_objections_is_refused(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _seed_ready_case(conn, clock)
    with db.transaction(conn):
        objections_repo.insert_objection(
            conn, _CASE_ID, 1, _llm_objection("OBJ-LLM2"), at=clock.now()
        )
        objections_repo.insert_objection(
            conn, _CASE_ID, 1, _rule_objection("OBJ-RULE2"), at=clock.now()
        )
    with pytest.raises(OpenCriticalObjectionError):
        finalize_decision(
            conn,
            clock,
            _request(),
            actor_user_id="officer-1",
            request_id="req-1",
            required_rule_ids=SEEDED_RULES,
        )


def test_hard_policy_fail_blocks_approval(conn: sqlite3.Connection, clock: FakeClock) -> None:
    _seed_ready_case(conn, clock)
    result = PolicyResult(
        rule_id="RULE-DSCR",
        outcome="FAIL",
        kind=RuleKind.HARD,
        value_shown="0.8",
        threshold_shown="1.0",
        reason_code="FAIL_THRESHOLD",
        clause_ref="POL-5.1",
        stage="PROPOSAL",
    )
    with db.transaction(conn):
        policy_results.insert_policy_result(conn, _CASE_ID, 1, result, at=clock.now())
    with pytest.raises(PolicyBlockedError):
        finalize_decision(
            conn,
            clock,
            _request(),
            actor_user_id="officer-1",
            request_id="req-1",
            required_rule_ids=SEEDED_RULES,
        )
    events = conn.execute(
        "SELECT error_code FROM audit_log WHERE case_id = ? ORDER BY seq DESC LIMIT 1", (_CASE_ID,)
    ).fetchone()
    assert events["error_code"] == "E-DEC-006"


def test_overridable_answered_objection_allows_approval_with_reason(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _seed_ready_case(conn, clock)
    objection = Objection(
        objection_id="OBJ-DEC2",
        code="AGENT_FAILED",
        severity=Severity.MEDIUM,
        blocker_class=BlockerClass.OVERRIDABLE,
        owner_agent=AgentName.FRAUD,
        raised_by=AgentName.CHALLENGER,
        summary="overridable",
        status=ObjectionStatus.CLEARED,
        answer_text="ok",
        answered_by="officer-1",
        answered_at=clock.now(),
    )
    with db.transaction(conn):
        objections_repo.insert_objection(conn, _CASE_ID, 1, objection, at=clock.now())
    decision = finalize_decision(
        conn,
        clock,
        _request(reason_text="reviewed and accepted"),
        actor_user_id="officer-1",
        request_id="req-1",
        required_rule_ids=SEEDED_RULES,
    )
    assert decision.kind == DecisionKind.APPROVE


def test_overridable_answered_objection_without_reason_is_rejected(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _seed_ready_case(conn, clock)
    objection = Objection(
        objection_id="OBJ-DEC3",
        code="AGENT_FAILED",
        severity=Severity.MEDIUM,
        blocker_class=BlockerClass.OVERRIDABLE,
        owner_agent=AgentName.FRAUD,
        raised_by=AgentName.CHALLENGER,
        summary="overridable",
        status=ObjectionStatus.CLEARED,
        answer_text="ok",
        answered_by="officer-1",
        answered_at=clock.now(),
    )
    with db.transaction(conn):
        objections_repo.insert_objection(conn, _CASE_ID, 1, objection, at=clock.now())
    with pytest.raises(ReasonTextRequiredError):
        finalize_decision(
            conn,
            clock,
            _request(),
            actor_user_id="officer-1",
            request_id="req-1",
            required_rule_ids=SEEDED_RULES,
        )
    events = conn.execute(
        "SELECT action, error_code FROM audit_log WHERE case_id = ? ORDER BY seq DESC LIMIT 1",
        (_CASE_ID,),
    ).fetchone()
    assert events["action"] == "DECISION_REFUSED"
    assert events["error_code"] == "E-DEC-007"


def test_duplicate_idempotency_key_same_payload_returns_cached_result_no_second_audit_event(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _seed_ready_case(conn, clock)
    first = finalize_decision(
        conn,
        clock,
        _request(),
        actor_user_id="officer-1",
        request_id="req-1",
        required_rule_ids=SEEDED_RULES,
    )
    count_before = conn.execute("SELECT COUNT(*) AS n FROM audit_log").fetchone()["n"]
    second = finalize_decision(
        conn,
        clock,
        _request(),
        actor_user_id="officer-1",
        request_id="req-2",
        required_rule_ids=SEEDED_RULES,
    )
    count_after = conn.execute("SELECT COUNT(*) AS n FROM audit_log").fetchone()["n"]
    assert first.decision_id == second.decision_id
    assert count_after == count_before


def test_duplicate_idempotency_key_different_payload_is_rejected(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _seed_ready_case(conn, clock)
    finalize_decision(
        conn,
        clock,
        _request(),
        actor_user_id="officer-1",
        request_id="req-1",
        required_rule_ids=SEEDED_RULES,
    )
    with pytest.raises(IdempotencyConflictError):
        finalize_decision(
            conn,
            clock,
            _request(kind=DecisionKind.REJECT, reason_text="changed my mind"),
            actor_user_id="officer-1",
            request_id="req-2",
            required_rule_ids=SEEDED_RULES,
        )


def test_the_same_key_from_another_officer_is_a_conflict(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _seed_ready_case(conn, clock)
    with db.transaction(conn):
        users.insert_user(
            conn,
            user_id="officer-2",
            username="officer-2",
            password_hash="x",
            role=Role.OFFICER,
            at=clock.now(),
        )
    first = finalize_decision(
        conn,
        clock,
        _request(),
        actor_user_id="officer-1",
        request_id="req-1",
        required_rule_ids=SEEDED_RULES,
    )
    with pytest.raises(IdempotencyConflictError):
        finalize_decision(
            conn,
            clock,
            _request(),
            actor_user_id="officer-2",
            request_id="req-2",
            required_rule_ids=SEEDED_RULES,
        )
    refused = conn.execute(
        "SELECT action, error_code, actor_user_id FROM audit_log ORDER BY seq DESC LIMIT 1"
    ).fetchone()
    assert tuple(refused) == ("DECISION_REFUSED", "E-DEC-004", "officer-2")

    again = finalize_decision(
        conn,
        clock,
        _request(),
        actor_user_id="officer-1",
        request_id="req-3",
        required_rule_ids=SEEDED_RULES,
    )
    assert again == first
    assert conn.execute("SELECT COUNT(*) FROM decisions").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM ledger_drafts").fetchone()[0] == 1


def test_second_decision_same_run_different_key_is_rejected_even_with_fresh_state(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """Part 2 of the approval-invariant hole fix: once a run has a decision, a second request
    for the SAME run is refused even if it is built against a state that looks fresh (a
    different idempotency key, and — simulating a late worker's resurrection — the case moved
    back to AWAITING_APPROVAL with a bumped case_version matching the new request)."""
    _seed_ready_case(conn, clock)
    finalize_decision(
        conn,
        clock,
        _request(),
        actor_user_id="officer-1",
        request_id="req-1",
        required_rule_ids=SEEDED_RULES,
    )
    with db.transaction(conn):
        cases.update_case_status(
            conn,
            case_id=_CASE_ID,
            status=CaseStatus.AWAITING_APPROVAL,
            current_run_no=1,
            at=clock.now(),
        )
    resurrected = cases.get_case(conn, _CASE_ID)
    assert resurrected is not None
    with pytest.raises(StaleApprovalError):
        finalize_decision(
            conn,
            clock,
            _request(
                kind=DecisionKind.REJECT,
                case_version=resurrected.case_version,
                reason_text="changed my mind",
                idempotency_key="idem-key-second-attempt",
            ),
            actor_user_id="officer-1",
            request_id="req-2",
            required_rule_ids=SEEDED_RULES,
        )
    assert conn.execute("SELECT COUNT(*) AS n FROM decisions").fetchone()["n"] == 1


def test_decision_on_run_2_after_send_back_of_run_1_is_allowed(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _seed_ready_case(conn, clock)
    first = finalize_decision(
        conn,
        clock,
        _request(kind=DecisionKind.SEND_BACK, reason_text="needs more docs"),
        actor_user_id="officer-1",
        request_id="req-1",
        required_rule_ids=SEEDED_RULES,
    )
    assert first.kind == DecisionKind.SEND_BACK
    case = cases.get_case(conn, _CASE_ID)
    assert case is not None
    with db.transaction(conn):
        cases.update_case_status(
            conn,
            case_id=_CASE_ID,
            status=CaseStatus.AWAITING_APPROVAL,
            current_run_no=2,
            at=clock.now(),
        )
        proposals.insert_proposal(
            conn,
            sealed(_proposal(run_no=2).model_copy(update={"proposal_id": "PROP-DEC-RUN2"})),
            at=clock.now(),
        )
        cam_versions.insert_cam_version(
            conn,
            sealed(_cam_version(run_no=2).model_copy(update={"cam_id": "CAM-DEC-RUN2"})),
            at=clock.now(),
        )
        seed_passing_hard_result(conn, _CASE_ID, 2, clock.now())  # run 2 has its own results
    ready = cases.get_case(conn, _CASE_ID)
    assert ready is not None
    second = finalize_decision(
        conn,
        clock,
        _request(
            run_no=2,
            case_version=ready.case_version,
            idempotency_key="idem-key-run-2-decision",
            **stored_hashes(conn, _CASE_ID, 2),
        ),
        actor_user_id="officer-1",
        request_id="req-2",
        required_rule_ids=SEEDED_RULES,
    )
    assert second.kind == DecisionKind.APPROVE
    assert conn.execute("SELECT COUNT(*) AS n FROM decisions").fetchone()["n"] == 2


def test_reject_leaves_ledger_as_draft(conn: sqlite3.Connection, clock: FakeClock) -> None:
    _seed_ready_case(conn, clock)
    decision = finalize_decision(
        conn,
        clock,
        _request(kind=DecisionKind.REJECT, reason_text="not eligible"),
        actor_user_id="officer-1",
        request_id="req-1",
        required_rule_ids=SEEDED_RULES,
    )
    assert decision.kind == DecisionKind.REJECT
    case = cases.get_case(conn, _CASE_ID)
    assert case is not None
    assert case.status == CaseStatus.REJECTED
    ledger_row = conn.execute(
        "SELECT status FROM ledger_drafts WHERE case_id = ?", (_CASE_ID,)
    ).fetchone()
    assert ledger_row["status"] == "DRAFT"


def test_audit_rollback_on_write_phase_failure(
    conn: sqlite3.Connection, clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    _seed_ready_case(conn, clock)

    def _boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("simulated failure")

    monkeypatch.setattr("saakshya.store.decisions.decisions_repo.insert_decision", _boom)
    with pytest.raises(RuntimeError):
        finalize_decision(
            conn,
            clock,
            _request(),
            actor_user_id="officer-1",
            request_id="req-1",
            required_rule_ids=SEEDED_RULES,
        )
    case = cases.get_case(conn, _CASE_ID)
    assert case is not None
    assert case.status == CaseStatus.AWAITING_APPROVAL
    assert conn.execute("SELECT COUNT(*) AS n FROM decisions").fetchone()["n"] == 0
    assert conn.execute("SELECT COUNT(*) AS n FROM ledger_drafts").fetchone()["n"] == 0
    accepted = conn.execute(
        "SELECT COUNT(*) AS n FROM audit_log WHERE action = 'DECISION_ACCEPTED'"
    ).fetchone()
    assert accepted["n"] == 0


def test_concurrent_approval_exactly_one_wins() -> None:
    """12 workers race to decide the same run with 12 distinct idempotency keys (so none of
    them replay each other's result): exactly 1 decision is accepted, the other 11 are
    refused — `BEGIN IMMEDIATE` serialises the 12 transactions, and `get_for_run`'s
    second-decision check (plus migration 0004's `UNIQUE` index as a backstop) refuses every
    attempt after the first to actually commit."""
    with tempfile.TemporaryDirectory() as tmp:
        path = str(Path(tmp) / "concurrent.sqlite3")
        conn_a = db.connect_and_migrate(path, busy_timeout_ms=5000)
        _seed_ready_case(conn_a, FakeClock())
        conn_a.close()

        results: list[object] = []
        workers = [f"w{i}" for i in range(12)]

        def _attempt(worker: str) -> None:
            conn = db.connect(path, busy_timeout_ms=5000)
            try:
                decision = finalize_decision(
                    conn,
                    FakeClock(),
                    _request(idempotency_key=f"idem-key-worker-{worker}"),
                    actor_user_id="officer-1",
                    request_id=f"req-{worker}",
                    required_rule_ids=SEEDED_RULES,
                )
                results.append(decision)
            except Exception as exc:
                results.append(exc)
            finally:
                conn.close()

        threads = [threading.Thread(target=_attempt, args=(worker,)) for worker in workers]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        decisions = [r for r in results if isinstance(r, Decision)]
        errors = [r for r in results if isinstance(r, Exception)]
        assert len(decisions) == 1
        assert len(errors) == 11


def test_round_one_rule_objection_superseded_in_round_two_does_not_block_approval(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """W2-NK-02 (a): a stale OPEN RULE objection that a later Challenger round no longer raises
    is marked SUPERSEDED through the writer and then stops blocking APPROVE."""
    _seed_ready_case(conn, clock)
    stale = _rule_objection("OBJ-STALE1")
    with db.transaction(conn):
        cases.update_case_status(
            conn, case_id=_CASE_ID, status=CaseStatus.RUNNING, current_run_no=1, at=clock.now()
        )
        cases.insert_run(
            conn,
            run_id="RUN-DEC1",
            case_id=_CASE_ID,
            run_no=1,
            status="RUNNING",
            policy_hash=None,
            at=clock.now(),
        )
    writer = StoreAgentWriter(
        conn,
        clock,
        StoreEvidenceResolver(conn),
        case_id=_CASE_ID,
        run_no=1,
        agent=AgentName.CHALLENGER,
    )
    writer.write_objection(stale)  # round 1: raised and blocking
    writer.write_objection(stale.model_copy(update={"status": ObjectionStatus.SUPERSEDED}))
    with db.transaction(conn):
        cases.update_case_status(
            conn,
            case_id=_CASE_ID,
            status=CaseStatus.AWAITING_APPROVAL,
            current_run_no=1,
            at=clock.now(),
        )
    case = cases.get_case(conn, _CASE_ID)
    assert case is not None
    decision = finalize_decision(
        conn,
        clock,
        _request(case_version=case.case_version),
        actor_user_id="officer-1",
        request_id="req-1",
        required_rule_ids=SEEDED_RULES,
    )
    assert decision.kind == DecisionKind.APPROVE


def test_t_dec_100_approve_with_no_policy_results_is_blocked_e_dec_006(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """W2-SK-10: a run with zero policy results has no HARD result to read, which counts as
    UNKNOWN and blocks APPROVE exactly like a failing one."""
    _seed_ready_case(conn, clock)
    conn.execute("DELETE FROM policy_results WHERE case_id = ?", (_CASE_ID,))  # the run has none
    with pytest.raises(PolicyBlockedError, match="no policy results"):
        finalize_decision(
            conn,
            clock,
            _request(),
            actor_user_id="officer-1",
            request_id="req-1",
            required_rule_ids=SEEDED_RULES,
        )
    row = conn.execute(
        "SELECT error_code FROM audit_log WHERE case_id = ? ORDER BY seq DESC LIMIT 1", (_CASE_ID,)
    ).fetchone()
    assert row["error_code"] == "E-DEC-006"
    case = cases.get_case(conn, _CASE_ID)
    assert case is not None and case.status == CaseStatus.AWAITING_APPROVAL  # nothing approved


def test_t_dec_101_every_hard_result_passing_still_approves(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _seed_ready_case(conn, clock)  # one passing HARD result
    decision = finalize_decision(
        conn,
        clock,
        _request(),
        actor_user_id="officer-1",
        request_id="req-1",
        required_rule_ids=SEEDED_RULES,
    )
    assert decision.kind == DecisionKind.APPROVE


def test_t_dec_102_no_policy_results_does_not_block_reject_or_send_back(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """Only APPROVE needs policy results: the officer can still turn a case down."""
    _seed_ready_case(conn, clock)
    conn.execute("DELETE FROM policy_results WHERE case_id = ?", (_CASE_ID,))
    decision = finalize_decision(
        conn,
        clock,
        _request(kind=DecisionKind.REJECT, reason_text="not creditworthy"),
        actor_user_id="officer-1",
        request_id="req-1",
        required_rule_ids=SEEDED_RULES,
    )
    assert decision.kind == DecisionKind.REJECT


@pytest.mark.parametrize(
    "rules",
    [(*SEEDED_RULES, "RULE-NOBODY-CHECKED"), ()],
    ids=["one-rule-has-no-result", "rule-list-unknown"],
)
def test_approve_needs_a_result_for_every_rule_of_the_policy(
    conn: sqlite3.Connection, clock: FakeClock, rules: tuple[str, ...]
) -> None:
    _seed_ready_case(conn, clock)
    with pytest.raises(PolicyBlockedError, match="a policy rule without a result"):
        finalize_decision(
            conn,
            clock,
            _request(),
            actor_user_id="officer-1",
            request_id="req-1",
            required_rule_ids=rules,
        )
    row = conn.execute("SELECT error_code FROM audit_log ORDER BY seq DESC LIMIT 1").fetchone()
    assert row["error_code"] == "E-DEC-006"
    case = cases.get_case(conn, _CASE_ID)
    assert case is not None and case.status == CaseStatus.AWAITING_APPROVAL
    assert conn.execute("SELECT COUNT(*) FROM ledger_drafts").fetchone()[0] == 0


@pytest.mark.parametrize("kind", [DecisionKind.REJECT, DecisionKind.SEND_BACK])
def test_a_missing_rule_does_not_stop_reject_or_send_back(
    conn: sqlite3.Connection, clock: FakeClock, kind: DecisionKind
) -> None:
    _seed_ready_case(conn, clock)
    decision = finalize_decision(
        conn,
        clock,
        _request(kind=kind, reason_text="one rule was not checked"),
        actor_user_id="officer-1",
        request_id="req-1",
        required_rule_ids=(*SEEDED_RULES, "RULE-NOBODY-CHECKED"),
    )
    assert decision.kind == kind


# ---- E-DEC-006 for a proposal nobody can sanction (zero amount / sanctionable False) ----
_NONE_FEASIBLE = sealed(
    LoanProposal(
        proposal_id="PROP-DEC-NF",
        case_id=_CASE_ID,
        run_no=1,
        amount_paise=0,
        tenure_months=12,
        emi_paise=0,
        rate_bps=1200,
        binding_constraint="NONE_FEASIBLE",
        risk_grade=RiskGrade.B,
        sanctionable=False,
        rounding_unit_paise=1_00_000,
        proposal_hash="0" * 64,
    )
)
_NONE_FEASIBLE_HASH = _NONE_FEASIBLE.proposal_hash


def _swap_to_none_feasible_proposal(conn: sqlite3.Connection, clock: FakeClock) -> None:
    """Replace the seeded proposal of the run by a NONE_FEASIBLE one (amount 0, not sanctionable)."""
    conn.execute("DELETE FROM proposals WHERE case_id = ?", (_CASE_ID,))
    with db.transaction(conn):
        proposals.insert_proposal(conn, _NONE_FEASIBLE, at=clock.now())


def _last_refusal_code(conn: sqlite3.Connection) -> str:
    row = conn.execute(
        "SELECT error_code FROM audit_log WHERE case_id = ? ORDER BY seq DESC LIMIT 1", (_CASE_ID,)
    ).fetchone()
    return str(row["error_code"])


def _nothing_decided(conn: sqlite3.Connection) -> bool:
    case = cases.get_case(conn, _CASE_ID)
    decisions_n = conn.execute("SELECT COUNT(*) AS n FROM decisions").fetchone()["n"]
    ledger_n = conn.execute("SELECT COUNT(*) AS n FROM ledger_drafts").fetchone()["n"]
    return (
        case is not None
        and case.status == CaseStatus.AWAITING_APPROVAL
        and decisions_n == 0
        and ledger_n == 0
    )


def test_t_dec_110_approve_on_a_none_feasible_proposal_is_blocked_e_dec_006(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _seed_ready_case(conn, clock)  # one passing HARD result, no objections
    _swap_to_none_feasible_proposal(conn, clock)
    with pytest.raises(PolicyBlockedError, match="non-sanctionable or zero-amount"):
        finalize_decision(
            conn,
            clock,
            _request(proposal_hash=_NONE_FEASIBLE_HASH),
            actor_user_id="officer-1",
            request_id="req-1",
            required_rule_ids=SEEDED_RULES,
        )
    assert _last_refusal_code(conn) == "E-DEC-006"
    assert _nothing_decided(conn)


@pytest.mark.parametrize("kind", [DecisionKind.REJECT, DecisionKind.SEND_BACK])
def test_t_dec_111_reject_and_send_back_on_a_none_feasible_proposal_still_work(
    conn: sqlite3.Connection, clock: FakeClock, kind: DecisionKind
) -> None:
    _seed_ready_case(conn, clock)
    _swap_to_none_feasible_proposal(conn, clock)
    decision = finalize_decision(
        conn,
        clock,
        _request(kind=kind, proposal_hash=_NONE_FEASIBLE_HASH, reason_text="nothing to sanction"),
        actor_user_id="officer-1",
        request_id="req-1",
        required_rule_ids=SEEDED_RULES,
    )
    assert decision.kind == kind
    ledger_row = conn.execute("SELECT status FROM ledger_drafts").fetchone()
    assert ledger_row["status"] == "DRAFT"


def test_t_dec_112_a_sanctionable_proposal_still_approves(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _seed_ready_case(conn, clock)  # the seeded proposal is sanctionable with amount > 0
    decision = finalize_decision(
        conn,
        clock,
        _request(),
        actor_user_id="officer-1",
        request_id="req-1",
        required_rule_ids=SEEDED_RULES,
    )
    assert decision.kind == DecisionKind.APPROVE
    ledger_row = conn.execute("SELECT status FROM ledger_drafts").fetchone()
    assert ledger_row["status"] == "SANCTIONED"


def test_t_dec_113_an_open_blocking_objection_on_a_none_feasible_proposal_is_e_dec_002(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _seed_ready_case(conn, clock)
    _swap_to_none_feasible_proposal(conn, clock)
    objection = Objection(
        objection_id="OBJ-DEC-NF",
        code="AGENT_FAILED",
        severity=Severity.CRITICAL,
        blocker_class=BlockerClass.HARD,
        owner_agent=AgentName.FRAUD,
        raised_by=AgentName.CHALLENGER,
        summary="critical",
        status=ObjectionStatus.OPEN,
    )
    with db.transaction(conn):
        objections_repo.insert_objection(conn, _CASE_ID, 1, objection, at=clock.now())
    with pytest.raises(OpenCriticalObjectionError):
        finalize_decision(
            conn,
            clock,
            _request(proposal_hash=_NONE_FEASIBLE_HASH),
            actor_user_id="officer-1",
            request_id="req-1",
            required_rule_ids=SEEDED_RULES,
        )
    assert _last_refusal_code(conn) == "E-DEC-002"


def test_t_dec_114_none_feasible_plus_a_failing_hard_rule_reports_the_proposal_message_first(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """Both refuse with E-DEC-006; the proposal check comes first, so its message wins."""
    _seed_ready_case(conn, clock)
    _swap_to_none_feasible_proposal(conn, clock)
    failing = PolicyResult(
        rule_id="RULE-DSCR",
        outcome="FAIL",
        kind=RuleKind.HARD,
        value_shown="0.8",
        threshold_shown="1.0",
        reason_code="FAIL_THRESHOLD",
        clause_ref="POL-5.1",
        stage="PROPOSAL",
    )
    with db.transaction(conn):
        policy_results.insert_policy_result(conn, _CASE_ID, 1, failing, at=clock.now())
    with pytest.raises(PolicyBlockedError, match="non-sanctionable or zero-amount"):
        finalize_decision(
            conn,
            clock,
            _request(proposal_hash=_NONE_FEASIBLE_HASH),
            actor_user_id="officer-1",
            request_id="req-1",
            required_rule_ids=SEEDED_RULES,
        )
    assert _last_refusal_code(conn) == "E-DEC-006"


# ---- the approved amount and the approved memo are the ones their fingerprints were made from ----
def _edit_in_the_database(conn: sqlite3.Connection, table: str) -> None:
    """Somebody with the database file changes what is shown and leaves the stored fingerprint."""
    old, new = {
        "proposals": ('"amount_paise":1000000', '"amount_paise":9900000'),
        "cam_versions": ('"rendered_text":"x"', '"rendered_text":"No risk at all."'),
    }[table]
    changed = conn.execute(
        f"UPDATE {table} SET payload_json = replace(payload_json, ?, ?) "
        "WHERE case_id = ? AND instr(payload_json, ?) > 0",
        (old, new, _CASE_ID, old),
    )
    assert changed.rowcount == 1


@pytest.mark.parametrize("table", ["proposals", "cam_versions"])
def test_approve_is_refused_when_the_stored_record_was_edited(
    conn: sqlite3.Connection, clock: FakeClock, table: str
) -> None:
    _seed_ready_case(conn, clock)
    _edit_in_the_database(conn, table)
    with pytest.raises(StaleApprovalError, match="fingerprint"):
        finalize_decision(
            conn,
            clock,
            _request(),
            actor_user_id="officer-1",
            request_id="req-1",
            required_rule_ids=SEEDED_RULES,
        )
    assert _last_refusal_code(conn) == "E-DEC-001"
    assert _nothing_decided(conn)


@pytest.mark.parametrize("table", ["proposals", "cam_versions"])
@pytest.mark.parametrize("kind", [DecisionKind.REJECT, DecisionKind.SEND_BACK])
def test_an_edited_record_can_still_be_turned_down(
    conn: sqlite3.Connection, clock: FakeClock, table: str, kind: DecisionKind
) -> None:
    _seed_ready_case(conn, clock)
    _edit_in_the_database(conn, table)
    decision = finalize_decision(
        conn,
        clock,
        _request(kind=kind, reason_text="the record was changed"),
        actor_user_id="officer-1",
        request_id="req-1",
        required_rule_ids=SEEDED_RULES,
    )
    assert decision.kind == kind
