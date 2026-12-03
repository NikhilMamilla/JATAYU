"""`StoreAgentWriter` contract checks: binds to one (case_id, run_no, agent), rejects a foreign
producer, rejects an unknown ev_id, and is idempotent."""

from __future__ import annotations

import sqlite3

import pytest
from tests.store.conftest import FakeClock

from saakshya.contracts.audit import AuditAction
from saakshya.contracts.cam import CamSentence, CamVersion
from saakshya.contracts.documents import Document
from saakshya.contracts.enums import (
    AgentName,
    BlockerClass,
    DocType,
    ExtractionSource,
    FactBasis,
    ObjectionStatus,
    RuleKind,
    Severity,
)
from saakshya.contracts.evidence import Evidence
from saakshya.contracts.findings import Finding
from saakshya.contracts.ids import make_ev_id
from saakshya.contracts.messages import AgentMessage
from saakshya.contracts.objections import Objection
from saakshya.contracts.policy import PolicyResult
from saakshya.contracts.proposal import LoanProposal
from saakshya.contracts.risk import RiskGrade
from saakshya.store import audit_chain, db
from saakshya.store.agent_writer import ForeignAgentError, StoreAgentWriter, UnknownEvidenceError
from saakshya.store.repos import (
    cam_versions,
    cases,
    documents,
    evidence,
    findings,
    messages,
    objections,
    policy_results,
    proposals,
)
from saakshya.store.repos.evidence import StoreEvidenceResolver

pytestmark = pytest.mark.unit

_CASE_ID = "CASE-WRITER01"
_SHA = "b" * 64
_EV_ID = make_ev_id(_SHA, "T", 1, 1)


def _writer(
    conn: sqlite3.Connection, clock: FakeClock, *, agent: AgentName, run_no: int = 1
) -> StoreAgentWriter:
    return StoreAgentWriter(
        conn, clock, StoreEvidenceResolver(conn), case_id=_CASE_ID, run_no=run_no, agent=agent
    )


@pytest.fixture(autouse=True)
def _seed_case_and_evidence(conn: sqlite3.Connection, clock: FakeClock) -> None:
    with db.transaction(conn):
        cases.insert_case(
            conn,
            case_id=_CASE_ID,
            applicant_name="Writer Co",
            created_by="user-1",
            synthetic=True,
            at=clock.now(),
        )
        documents.insert_document(
            conn,
            Document(
                doc_id="DOC-1",
                case_id=_CASE_ID,
                sha256=_SHA,
                doc_type=DocType.BANK_STATEMENT,
                page_count=1,
                size_bytes=1,
            ),
            at=clock.now(),
        )
        evidence.insert_evidence(
            conn,
            Evidence(
                ev_id=_EV_ID,
                case_id=_CASE_ID,
                doc_id="DOC-1",
                page=1,
                row=1,
                kind="T",
                extraction_source=ExtractionSource.PDF_TEXT,
                text_excerpt="row",
                created_run_no=1,
            ),
        )


def _finding(agent: AgentName, ev_ids: tuple[str, ...] = (_EV_ID,)) -> Finding:
    return Finding(
        finding_id="FINDING-W1",
        code="BALANCE_BREAK",
        severity=Severity.HIGH,
        basis=FactBasis.CONTRADICTION,
        agent=agent,
        run_no=1,
        summary="test",
        params={
            "break_kind": "ROW",
            "stated_paise": 100,
            "computed_paise": 200,
            "diff_paise": 100,
        },
        ev_ids=ev_ids,
    )


def test_write_finding_succeeds_for_matching_agent(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    writer = _writer(conn, clock, agent=AgentName.CASH_FLOW)
    writer.write_finding(_finding(AgentName.CASH_FLOW))
    (fetched,) = findings.list_findings(conn, _CASE_ID, 1)
    assert fetched.finding_id == "FINDING-W1"


def test_write_finding_rejects_foreign_agent(conn: sqlite3.Connection, clock: FakeClock) -> None:
    writer = _writer(conn, clock, agent=AgentName.FRAUD)
    with pytest.raises(ForeignAgentError):
        writer.write_finding(_finding(AgentName.CASH_FLOW))


def test_write_finding_rejects_unknown_ev_id(conn: sqlite3.Connection, clock: FakeClock) -> None:
    writer = _writer(conn, clock, agent=AgentName.CASH_FLOW)
    unknown_ev = make_ev_id(_SHA, "T", 2, 2)
    with pytest.raises(UnknownEvidenceError):
        writer.write_finding(_finding(AgentName.CASH_FLOW, ev_ids=(unknown_ev,)))


def test_write_finding_is_idempotent(conn: sqlite3.Connection, clock: FakeClock) -> None:
    writer = _writer(conn, clock, agent=AgentName.CASH_FLOW)
    writer.write_finding(_finding(AgentName.CASH_FLOW))
    writer.write_finding(_finding(AgentName.CASH_FLOW))
    assert len(findings.list_findings(conn, _CASE_ID, 1)) == 1


def test_write_message_rejects_foreign_sender(conn: sqlite3.Connection, clock: FakeClock) -> None:
    writer = _writer(conn, clock, agent=AgentName.FRAUD)
    message = AgentMessage(
        msg_id="MSG-W1",
        run_id="RUN-1",
        frm=AgentName.CASH_FLOW,
        to=AgentName.FRAUD,
        kind="FINDING",
        severity=Severity.INFO,
        code="NOTE",
        text="hi",
    )
    with pytest.raises(ForeignAgentError):
        writer.write_message(message)


def test_write_message_succeeds_for_matching_sender(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    writer = _writer(conn, clock, agent=AgentName.FRAUD)
    message = AgentMessage(
        msg_id="MSG-W2",
        run_id="RUN-1",
        frm=AgentName.FRAUD,
        to=AgentName.CASH_FLOW,
        kind="FINDING",
        severity=Severity.INFO,
        code="NOTE",
        text="hi",
    )
    writer.write_message(message)
    assert len(messages.list_messages(conn, _CASE_ID, 1)) == 1


def _objection(raised_by: AgentName) -> Objection:
    return Objection(
        objection_id="OBJ-W1",
        code="AGENT_FAILED",
        severity=Severity.MEDIUM,
        blocker_class=BlockerClass.OVERRIDABLE,
        owner_agent=AgentName.FRAUD,
        raised_by=raised_by,
        summary="test objection",
        status=ObjectionStatus.OPEN,
    )


def test_write_objection_succeeds_for_matching_raised_by(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    writer = _writer(conn, clock, agent=AgentName.CHALLENGER)
    writer.write_objection(_objection(AgentName.CHALLENGER))
    assert len(objections.list_objections(conn, _CASE_ID, 1)) == 1


def test_write_objection_rejects_foreign_raised_by(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    writer = _writer(conn, clock, agent=AgentName.CHALLENGER)
    with pytest.raises(ForeignAgentError):
        writer.write_objection(_objection(AgentName.FRAUD))


def _policy_result(
    rule_id: str = "RULE-1", ev_ids: tuple[str, ...] = (), outcome: str = "PASS"
) -> PolicyResult:
    return PolicyResult(
        rule_id=rule_id,
        outcome=outcome,
        kind=RuleKind.HARD,
        input_ev_ids=ev_ids,
        value_shown="1",
        threshold_shown="0",
        reason_code="PASS",
        clause_ref="POL-1.1",
        stage="PRE_STRUCTURING",
    )


def test_write_policy_results_succeeds_for_policy_writer(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    writer = _writer(conn, clock, agent=AgentName.POLICY)
    writer.write_policy_results((_policy_result("RULE-1", (_EV_ID,)), _policy_result("RULE-2")))
    assert len(policy_results.list_policy_results(conn, _CASE_ID, 1)) == 2


def test_write_policy_results_rejects_non_policy_writer(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    writer = _writer(conn, clock, agent=AgentName.FRAUD)
    with pytest.raises(ForeignAgentError):
        writer.write_policy_results((_policy_result(),))


def test_write_policy_results_rejects_unknown_ev_id(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    writer = _writer(conn, clock, agent=AgentName.POLICY)
    unknown_ev = make_ev_id(_SHA, "T", 9, 9)
    with pytest.raises(UnknownEvidenceError):
        writer.write_policy_results((_policy_result(ev_ids=(unknown_ev,)),))


def test_write_policy_results_rewrite_replaces_and_audits(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    writer = _writer(conn, clock, agent=AgentName.POLICY)
    writer.write_policy_results((_policy_result("RULE-1", outcome="PASS"),))
    writer.write_policy_results((_policy_result("RULE-1", outcome="FAIL"),))

    (fetched,) = policy_results.list_policy_results(conn, _CASE_ID, 1)
    assert fetched.outcome == "FAIL"

    events = audit_log_rows_for_action(conn, AuditAction.POLICY_RESULTS_REPLACED)
    assert len(events) == 1
    assert events[0]["subject_ref"] == "RULE-1"
    assert events[0]["error_code"] == "PASS"
    assert audit_chain.verify_chain(conn) is None


def test_write_policy_results_rewrite_leaves_other_rules_untouched(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    writer = _writer(conn, clock, agent=AgentName.POLICY)
    writer.write_policy_results((_policy_result("RULE-1"), _policy_result("RULE-2")))
    writer.write_policy_results((_policy_result("RULE-1", outcome="FAIL"),))

    results = {r.rule_id: r.outcome for r in policy_results.list_policy_results(conn, _CASE_ID, 1)}
    assert results == {"RULE-1": "FAIL", "RULE-2": "PASS"}


def test_write_policy_results_crash_and_retry_gives_retrys_results(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    writer = _writer(conn, clock, agent=AgentName.POLICY)
    try:
        with db.transaction(conn):
            policy_results.insert_policy_result(
                conn, _CASE_ID, 1, _policy_result("RULE-1", outcome="PASS"), at=clock.now()
            )
            raise RuntimeError("simulated crash before commit")
    except RuntimeError:
        pass

    writer.write_policy_results((_policy_result("RULE-1", outcome="FAIL"),))
    (fetched,) = policy_results.list_policy_results(conn, _CASE_ID, 1)
    assert fetched.outcome == "FAIL"


def test_write_policy_results_rolls_back_whole_batch_on_one_failure(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    writer = _writer(conn, clock, agent=AgentName.POLICY)
    writer.write_policy_results((_policy_result("RULE-1"),))

    with pytest.raises(sqlite3.IntegrityError):
        writer.write_policy_results((_policy_result("RULE-2"), _policy_result("RULE-2")))

    results = {r.rule_id: r.outcome for r in policy_results.list_policy_results(conn, _CASE_ID, 1)}
    assert results == {"RULE-1": "PASS"}


def audit_log_rows_for_action(conn: sqlite3.Connection, action: AuditAction) -> list[sqlite3.Row]:
    from saakshya.store.repos.audit_log import all_rows_in_order

    return [row for row in all_rows_in_order(conn) if row["action"] == action.value]


def _proposal() -> LoanProposal:
    return LoanProposal(
        proposal_id="PROP-1",
        case_id=_CASE_ID,
        run_no=1,
        amount_paise=10_00_00_00,
        tenure_months=12,
        emi_paise=1_00_000,
        rate_bps=1200,
        binding_constraint="REQUESTED",
        risk_grade=RiskGrade.B,
        sanctionable=True,
        rounding_unit_paise=1_00_000,
        proposal_hash="f" * 64,
    )


def test_write_proposal_succeeds_for_structuring_writer(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    writer = _writer(conn, clock, agent=AgentName.STRUCTURING)
    writer.write_proposal(_proposal())
    assert proposals.latest_proposal(conn, _CASE_ID, 1) == _proposal()


def test_write_proposal_rejects_non_structuring_writer(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    writer = _writer(conn, clock, agent=AgentName.FRAUD)
    with pytest.raises(ForeignAgentError):
        writer.write_proposal(_proposal())


def test_write_proposal_rejects_wrong_run(conn: sqlite3.Connection, clock: FakeClock) -> None:
    writer = _writer(conn, clock, agent=AgentName.STRUCTURING, run_no=2)
    with pytest.raises(Exception, match="case_id/run_no"):
        writer.write_proposal(_proposal())


def _cam_version(ev_ids: tuple[str, ...] = ()) -> CamVersion:
    sentence = CamSentence(
        sentence_id="SENT-1",
        section="summary",
        claim_ids=("CLAIM-1",),
        template="x",
        rendered_text="x",
        ev_ids=ev_ids,
    )
    return CamVersion(
        cam_id="CAM-1",
        case_id=_CASE_ID,
        run_no=1,
        version_no=1,
        sentences=(sentence,),
        deleted_count=0,
        cam_hash="a" * 64,
    )


def test_write_cam_version_succeeds_for_cam_writer(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    writer = _writer(conn, clock, agent=AgentName.CAM_WRITER)
    writer.write_cam_version(_cam_version((_EV_ID,)))
    assert cam_versions.latest_cam_version(conn, _CASE_ID, 1) == _cam_version((_EV_ID,))


def test_write_cam_version_rejects_non_cam_writer(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    writer = _writer(conn, clock, agent=AgentName.FRAUD)
    with pytest.raises(ForeignAgentError):
        writer.write_cam_version(_cam_version())


def test_write_cam_version_rejects_unknown_ev_id(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    writer = _writer(conn, clock, agent=AgentName.CAM_WRITER)
    unknown_ev = make_ev_id(_SHA, "T", 9, 9)
    with pytest.raises(UnknownEvidenceError):
        writer.write_cam_version(_cam_version((unknown_ev,)))
