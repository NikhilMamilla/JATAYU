"""`StoreAgentWriter` contract checks: binds to one (case_id, run_no, agent), rejects a foreign
producer, rejects an unknown ev_id, and is idempotent."""

from __future__ import annotations

import hashlib
import sqlite3

import pytest
from tests.store.conftest import FakeClock

from saakshya.contracts.audit import AuditAction
from saakshya.contracts.cam import CamSentence, CamVersion
from saakshya.contracts.documents import Document
from saakshya.contracts.enums import (
    AgentName,
    BlockerClass,
    CaseStatus,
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
from saakshya.contracts.metrics import Metric, MetricStatus, Period
from saakshya.contracts.objections import Objection
from saakshya.contracts.policy import PolicyResult
from saakshya.contracts.proposal import LoanProposal
from saakshya.contracts.risk import RiskAssessment, RiskFactorResult, RiskFactorStatus, RiskGrade
from saakshya.store import audit_chain, db
from saakshya.store.agent_writer import (
    ForeignAgentError,
    StoreAgentWriter,
    UnknownEvidenceError,
    record_subject_ref,
)
from saakshya.store.lifecycle import StaleRunError
from saakshya.store.repos import (
    cam_versions,
    cases,
    documents,
    evidence,
    findings,
    messages,
    metrics,
    objections,
    policy_results,
    proposals,
    risk_assessments,
)
from saakshya.store.repos.evidence import StoreEvidenceResolver
from saakshya.store.write_errors import ConflictingWriteError

pytestmark = pytest.mark.unit

_CASE_ID = "CASE-WRITER01"
_SHA = "b" * 64
_EV_ID = make_ev_id(_SHA, "T", 1, 1)


def _make_running(
    conn: sqlite3.Connection, clock: FakeClock, status: CaseStatus = CaseStatus.RUNNING
) -> None:
    """Put run 1 of the test case into `status` (default RUNNING, the only state a replace
    is allowed in); the run row is RUNNING either way, so only the case status varies."""
    with db.transaction(conn):
        cases.insert_run(
            conn,
            run_id="RUN-W1",
            case_id=_CASE_ID,
            run_no=1,
            status="RUNNING",
            policy_hash=None,
            at=clock.now(),
        )
        cases.update_case_status(
            conn, case_id=_CASE_ID, status=status, current_run_no=1, at=clock.now()
        )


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
    _make_running(conn, clock)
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


def test_write_policy_results_identical_rewrite_writes_and_logs_nothing(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """Hardening 43: rows equal to the stored ones are a replay, not a replacement."""
    _make_running(conn, clock)
    writer = _writer(conn, clock, agent=AgentName.POLICY)
    rows = (_policy_result("RULE-1", outcome="PASS"), _policy_result("RULE-2", outcome="FAIL"))
    writer.write_policy_results(rows)
    before = audit_log_rows_for_action(conn, AuditAction.POLICY_RESULTS_REPLACED)
    chain_end = conn.execute("SELECT max(seq) FROM audit_log").fetchone()[0]

    writer.write_policy_results(rows)

    assert before == []
    assert audit_log_rows_for_action(conn, AuditAction.POLICY_RESULTS_REPLACED) == []
    assert conn.execute("SELECT max(seq) FROM audit_log").fetchone()[0] == chain_end
    stored = {r.rule_id: r.outcome for r in policy_results.list_policy_results(conn, _CASE_ID, 1)}
    assert stored == {"RULE-1": "PASS", "RULE-2": "FAIL"}


def test_write_policy_results_mixed_rewrite_replaces_and_logs_only_the_changed_rule(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _make_running(conn, clock)
    writer = _writer(conn, clock, agent=AgentName.POLICY)
    writer.write_policy_results((_policy_result("RULE-1"), _policy_result("RULE-2")))

    writer.write_policy_results(
        (_policy_result("RULE-1"), _policy_result("RULE-2", outcome="FAIL"))
    )

    events = audit_log_rows_for_action(conn, AuditAction.POLICY_RESULTS_REPLACED)
    assert [(e["subject_ref"], e["error_code"]) for e in events] == [("RULE-2", "PASS")]
    stored = {r.rule_id: r.outcome for r in policy_results.list_policy_results(conn, _CASE_ID, 1)}
    assert stored == {"RULE-1": "PASS", "RULE-2": "FAIL"}
    assert audit_chain.verify_chain(conn) is None


def test_write_policy_results_same_outcome_different_evidence_ids_is_replaced_and_logged(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """Hardening 43: only a byte-equal row is a replay; the outcome alone is not the comparison."""
    _make_running(conn, clock)
    writer = _writer(conn, clock, agent=AgentName.POLICY)
    writer.write_policy_results((_policy_result("RULE-1", (), outcome="PASS"),))

    writer.write_policy_results((_policy_result("RULE-1", (_EV_ID,), outcome="PASS"),))

    (stored,) = policy_results.list_policy_results(conn, _CASE_ID, 1)
    assert stored.input_ev_ids == (_EV_ID,)
    (event,) = audit_log_rows_for_action(conn, AuditAction.POLICY_RESULTS_REPLACED)
    assert (event["subject_ref"], event["error_code"]) == ("RULE-1", "PASS")
    assert audit_chain.verify_chain(conn) is None


def test_write_policy_results_same_outcome_different_value_is_replaced_and_logged(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _make_running(conn, clock)
    writer = _writer(conn, clock, agent=AgentName.POLICY)
    first = _policy_result("RULE-1", outcome="PASS")
    writer.write_policy_results((first,))

    writer.write_policy_results((first.model_copy(update={"value_shown": "2"}),))

    (stored,) = policy_results.list_policy_results(conn, _CASE_ID, 1)
    assert (stored.outcome, stored.value_shown) == ("PASS", "2")
    (event,) = audit_log_rows_for_action(conn, AuditAction.POLICY_RESULTS_REPLACED)
    assert (event["subject_ref"], event["error_code"]) == ("RULE-1", "PASS")


def test_write_policy_results_differing_rewrite_is_refused_when_run_not_running(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """The replace guard still blocks a rewrite that differs, and nothing is half written."""
    _make_running(conn, clock, CaseStatus.AWAITING_APPROVAL)
    writer = _writer(conn, clock, agent=AgentName.POLICY)
    writer.write_policy_results((_policy_result("RULE-1"), _policy_result("RULE-2")))

    with pytest.raises(StaleRunError):
        writer.write_policy_results(
            (_policy_result("RULE-1"), _policy_result("RULE-2", outcome="FAIL"))
        )

    stored = {r.rule_id: r.outcome for r in policy_results.list_policy_results(conn, _CASE_ID, 1)}
    assert stored == {"RULE-1": "PASS", "RULE-2": "PASS"}
    assert audit_log_rows_for_action(conn, AuditAction.POLICY_RESULTS_REPLACED) == []


def test_write_policy_results_rewrite_leaves_other_rules_untouched(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _make_running(conn, clock)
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


# ---- 4 Dec 2026 (contracts 0.2.6): second-write rules per table -----------------------------


def _replaced_events(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return audit_log_rows_for_action(conn, AuditAction.RECORD_REPLACED)


def _metric(value: int = 100, metric_id: str = "METRIC-1", code: str = "TOTAL_INFLOW") -> Metric:
    return Metric(
        metric_id=metric_id,
        code=code,
        value=value,
        unit="PAISE",
        formula_id="fin.total_inflow",
        formula_version=1,
        input_ev_ids=(_EV_ID,),
        period=Period(kind="MONTH", start="2026-04-01", end="2026-04-30", label="2026-04"),
        status=MetricStatus.OK,
        agent=AgentName.CASH_FLOW,
        run_no=1,
    )


def _risk(points: int = 20) -> RiskAssessment:
    factor = RiskFactorResult(
        factor_code="BUREAU_SCORE",
        fact_code="BUREAU_SCORE",
        observed_text="720",
        band_label="GOOD",
        points=points,
        max_points=20,
        status=RiskFactorStatus.OK,
        ev_ids=(_EV_ID,),
    )
    return RiskAssessment(
        case_id=_CASE_ID,
        run_no=1,
        agent=AgentName.CREDIT_RISK,
        grade=RiskGrade.B,
        score_points=points,
        max_points=20,
        scored_weight_pct=100,
        thin_file=False,
        scorecard_id="standard",
        scorecard_version="1.0.0",
        scorecard_hash="b" * 64,
        factors=(factor,),
        basis=FactBasis.CALCULATED,
    )


def test_metric_first_write_then_identical_rewrite_is_noop(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    writer = _writer(conn, clock, agent=AgentName.CASH_FLOW)
    writer.write_metric(_metric())
    writer.write_metric(_metric())
    assert metrics.list_metrics(conn, _CASE_ID, 1) == (_metric(),)
    assert _replaced_events(conn) == []


def test_metric_rewrite_replaces_audits_and_leaves_other_metrics(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _make_running(conn, clock)
    writer = _writer(conn, clock, agent=AgentName.CASH_FLOW)
    other = _metric(7, "METRIC-2", "TOTAL_OUTFLOW")
    writer.write_metric(_metric(100))
    writer.write_metric(other)
    old_hash = hashlib.sha256(_metric(100).model_dump_json().encode()).hexdigest()
    writer.write_metric(_metric(250))

    by_id = {m.metric_id: m for m in metrics.list_metrics(conn, _CASE_ID, 1)}
    assert by_id["METRIC-1"].value == 250
    assert by_id["METRIC-2"] == other
    (event,) = _replaced_events(conn)
    assert event["subject_ref"] == "metrics:METRIC-1"
    assert event["error_code"] == old_hash
    assert event["case_id"] == _CASE_ID and event["run_no"] == 1
    assert audit_chain.verify_chain(conn) is None


def test_metric_replace_refused_when_run_not_running(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _make_running(conn, clock, CaseStatus.AWAITING_APPROVAL)
    writer = _writer(conn, clock, agent=AgentName.CASH_FLOW)
    writer.write_metric(_metric(100))  # a first write is not a replace
    with pytest.raises(StaleRunError):
        writer.write_metric(_metric(250))
    assert metrics.list_metrics(conn, _CASE_ID, 1)[0].value == 100
    assert _replaced_events(conn) == []


def test_metric_replace_rolls_back_with_its_audit_event(
    conn: sqlite3.Connection, clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    _make_running(conn, clock)
    writer = _writer(conn, clock, agent=AgentName.CASH_FLOW)
    writer.write_metric(_metric(100))

    def boom(*_a: object, **_k: object) -> None:
        raise RuntimeError("audit failed")

    monkeypatch.setattr(audit_chain, "append_event", boom)
    with pytest.raises(RuntimeError):
        writer.write_metric(_metric(250))
    assert metrics.list_metrics(conn, _CASE_ID, 1)[0].value == 100


def test_risk_assessment_rewrite_replaces_and_audits(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _make_running(conn, clock)
    writer = _writer(conn, clock, agent=AgentName.CREDIT_RISK)
    writer.write_risk_assessment(_risk(20))
    writer.write_risk_assessment(_risk(20))  # identical: no-op
    assert _replaced_events(conn) == []
    writer.write_risk_assessment(_risk(10))
    assert risk_assessments.get_risk_assessment(conn, _CASE_ID, 1) == _risk(10)
    (event,) = _replaced_events(conn)
    assert event["subject_ref"] == "risk_assessments"
    assert audit_chain.verify_chain(conn) is None


def test_risk_assessment_replace_refused_when_not_running(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _make_running(conn, clock, CaseStatus.APPROVED)
    writer = _writer(conn, clock, agent=AgentName.CREDIT_RISK)
    writer.write_risk_assessment(_risk(20))
    with pytest.raises(StaleRunError):
        writer.write_risk_assessment(_risk(10))
    assert risk_assessments.get_risk_assessment(conn, _CASE_ID, 1) == _risk(20)


def test_proposal_rewrite_replaces_and_audits_with_old_hash(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _make_running(conn, clock)
    writer = _writer(conn, clock, agent=AgentName.STRUCTURING)
    writer.write_proposal(_proposal())
    writer.write_proposal(_proposal())  # identical: no-op
    assert _replaced_events(conn) == []
    rewritten = _proposal().model_copy(
        update={"amount_paise": 5_00_00_000, "proposal_hash": "e" * 64}
    )
    writer.write_proposal(rewritten)
    assert proposals.latest_proposal(conn, _CASE_ID, 1) == rewritten
    assert len(proposals.list_proposals(conn, _CASE_ID, 1)) == 1
    (event,) = _replaced_events(conn)
    assert event["subject_ref"] == "proposals:PROP-1"
    assert event["error_code"] == "f" * 64
    assert audit_chain.verify_chain(conn) is None


def test_proposal_replace_refused_when_not_running(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _make_running(conn, clock, CaseStatus.AGENT_FAILED)
    writer = _writer(conn, clock, agent=AgentName.STRUCTURING)
    writer.write_proposal(_proposal())
    with pytest.raises(StaleRunError):
        writer.write_proposal(_proposal().model_copy(update={"proposal_hash": "e" * 64}))
    assert proposals.latest_proposal(conn, _CASE_ID, 1) == _proposal()


def test_latest_proposal_tie_break_is_deterministic(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    same_instant = clock.now()
    with db.transaction(conn):
        for pid in ("PROP-A", "PROP-C", "PROP-B"):
            proposals.insert_proposal(
                conn, _proposal().model_copy(update={"proposal_id": pid}), at=same_instant
            )
    latest = proposals.latest_proposal(conn, _CASE_ID, 1)
    assert latest is not None and latest.proposal_id == "PROP-C"
    ids = [p.proposal_id for p in proposals.list_proposals(conn, _CASE_ID, 1)]
    assert ids == ["PROP-A", "PROP-B", "PROP-C"]


def test_cam_version_same_hash_is_noop_different_hash_raises(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _make_running(conn, clock)
    writer = _writer(conn, clock, agent=AgentName.CAM_WRITER)
    writer.write_cam_version(_cam_version())
    writer.write_cam_version(_cam_version())
    with pytest.raises(ConflictingWriteError):
        writer.write_cam_version(_cam_version().model_copy(update={"cam_hash": "c" * 64}))
    assert cam_versions.list_cam_versions(conn, _CASE_ID, 1) == (_cam_version(),)
    assert _replaced_events(conn) == []
    # a rewrite as the next version_no is a plain insert; the highest version_no is current
    v2 = _cam_version().model_copy(
        update={"cam_id": "CAM-2", "version_no": 2, "cam_hash": "c" * 64}
    )
    writer.write_cam_version(v2)
    assert cam_versions.latest_cam_version(conn, _CASE_ID, 1) == v2


def test_objection_identical_reraise_and_text_only_difference_are_noops(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    writer = _writer(conn, clock, agent=AgentName.CHALLENGER)
    first = _objection(AgentName.CHALLENGER)
    writer.write_objection(first)
    writer.write_objection(first)
    writer.write_objection(first.model_copy(update={"summary": "different words only"}))
    (stored,) = objections.list_objections(conn, _CASE_ID, 1)
    assert stored == first


def test_objection_material_difference_raises_and_never_replaces(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    writer = _writer(conn, clock, agent=AgentName.CHALLENGER)
    first = _objection(AgentName.CHALLENGER)
    writer.write_objection(first)
    with pytest.raises(ConflictingWriteError):
        writer.write_objection(first.model_copy(update={"severity": Severity.HIGH}))
    assert objections.list_objections(conn, _CASE_ID, 1) == (first,)


def test_objection_cleared_then_open_raises(conn: sqlite3.Connection, clock: FakeClock) -> None:
    writer = _writer(conn, clock, agent=AgentName.CHALLENGER)
    open_obj = _objection(AgentName.CHALLENGER)
    writer.write_objection(open_obj)
    cleared = open_obj.model_copy(
        update={
            "status": ObjectionStatus.CLEARED,
            "answer_text": "explained",
            "answered_by": "user-1",
            "answered_at": clock.now(),
        }
    )
    with db.transaction(conn):
        objections.replace_objection(conn, cleared, at=clock.now())
    with pytest.raises(ConflictingWriteError):
        writer.write_objection(open_obj)
    assert objections.get_objection(conn, open_obj.objection_id) == cleared


def test_finding_changed_rewrite_replaces_and_audits(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _make_running(conn, clock)
    writer = _writer(conn, clock, agent=AgentName.CASH_FLOW)
    writer.write_finding(_finding(AgentName.CASH_FLOW))
    old_hash = hashlib.sha256(_finding(AgentName.CASH_FLOW).model_dump_json().encode()).hexdigest()
    changed = _finding(AgentName.CASH_FLOW).model_copy(update={"severity": Severity.LOW})
    writer.write_finding(changed)
    (stored,) = findings.list_findings(conn, _CASE_ID, 1)
    assert stored == changed
    row = conn.execute("SELECT severity FROM findings").fetchone()
    assert row["severity"] == "LOW"
    (event,) = _replaced_events(conn)
    assert event["subject_ref"] == "findings:FINDING-W1"
    assert event["error_code"] == old_hash
    assert audit_chain.verify_chain(conn) is None


def test_same_finding_batch_twice_writes_zero_audit_events(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """A deterministic writer never triggers RECORD_REPLACED: an unexpected one exposes a
    non-deterministic rewrite (Sathwik's requested store-level check)."""
    _make_running(conn, clock)
    writer = _writer(conn, clock, agent=AgentName.CASH_FLOW)
    batch = (
        _finding(AgentName.CASH_FLOW),
        _finding(AgentName.CASH_FLOW).model_copy(update={"finding_id": "FINDING-W2"}),
    )
    for _ in range(2):
        for finding in batch:
            writer.write_finding(finding)
    assert len(findings.list_findings(conn, _CASE_ID, 1)) == 2
    assert _replaced_events(conn) == []


def test_finding_replace_refused_when_run_not_running(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _make_running(conn, clock, CaseStatus.AWAITING_APPROVAL)
    writer = _writer(conn, clock, agent=AgentName.CASH_FLOW)
    writer.write_finding(_finding(AgentName.CASH_FLOW))
    changed = _finding(AgentName.CASH_FLOW).model_copy(update={"severity": Severity.LOW})
    with pytest.raises(StaleRunError):
        writer.write_finding(changed)
    (stored,) = findings.list_findings(conn, _CASE_ID, 1)
    assert stored == _finding(AgentName.CASH_FLOW)
    assert _replaced_events(conn) == []


def test_policy_result_replace_refused_when_not_running(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _make_running(conn, clock, CaseStatus.AWAITING_APPROVAL)
    writer = _writer(conn, clock, agent=AgentName.POLICY)
    writer.write_policy_results((_policy_result("RULE-1", outcome="PASS"),))
    with pytest.raises(StaleRunError):
        writer.write_policy_results((_policy_result("RULE-1", outcome="FAIL"),))
    (kept,) = policy_results.list_policy_results(conn, _CASE_ID, 1)
    assert kept.outcome == "PASS"


def test_empty_policy_batch_is_a_noop(conn: sqlite3.Connection, clock: FakeClock) -> None:
    _writer(conn, clock, agent=AgentName.POLICY).write_policy_results(())
    assert policy_results.list_policy_results(conn, _CASE_ID, 1) == ()


def test_record_subject_ref_never_exceeds_64_and_keeps_table_name() -> None:
    assert record_subject_ref("metrics", "MET-1") == "metrics:MET-1"
    assert record_subject_ref("risk_assessments") == "risk_assessments"
    long_ref = record_subject_ref("risk_assessments", "X" * 80)
    assert len(long_ref) == 64 and long_ref.startswith("risk_assessments:XXXX")


def test_objection_open_to_superseded_replaces_and_audits(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _make_running(conn, clock)
    writer = _writer(conn, clock, agent=AgentName.CHALLENGER)
    first = _objection(AgentName.CHALLENGER)
    writer.write_objection(first)
    superseded = first.model_copy(update={"status": ObjectionStatus.SUPERSEDED})
    writer.write_objection(superseded)
    writer.write_objection(superseded)  # identical rewrite: no second event
    assert objections.list_objections(conn, _CASE_ID, 1) == (superseded,)
    old_hash = hashlib.sha256(first.model_dump_json().encode()).hexdigest()
    (event,) = _replaced_events(conn)
    assert event["subject_ref"] == "objections:OBJ-W1"
    assert event["error_code"] == old_hash
    assert audit_chain.verify_chain(conn) is None


def test_objection_supersede_refused_when_run_not_running(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _make_running(conn, clock, CaseStatus.AWAITING_APPROVAL)
    writer = _writer(conn, clock, agent=AgentName.CHALLENGER)
    first = _objection(AgentName.CHALLENGER)
    writer.write_objection(first)
    with pytest.raises(StaleRunError):
        writer.write_objection(first.model_copy(update={"status": ObjectionStatus.SUPERSEDED}))
    assert objections.list_objections(conn, _CASE_ID, 1) == (first,)
    assert _replaced_events(conn) == []


def test_objection_supersede_with_another_material_change_raises(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _make_running(conn, clock)
    writer = _writer(conn, clock, agent=AgentName.CHALLENGER)
    first = _objection(AgentName.CHALLENGER)
    writer.write_objection(first)
    with pytest.raises(ConflictingWriteError):
        writer.write_objection(
            first.model_copy(
                update={"status": ObjectionStatus.SUPERSEDED, "severity": Severity.HIGH}
            )
        )
    assert objections.list_objections(conn, _CASE_ID, 1) == (first,)


def test_objection_cleared_is_never_superseded_or_overwritten(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _make_running(conn, clock)
    writer = _writer(conn, clock, agent=AgentName.CHALLENGER)
    open_obj = _objection(AgentName.CHALLENGER)
    writer.write_objection(open_obj)
    cleared = open_obj.model_copy(
        update={
            "status": ObjectionStatus.CLEARED,
            "answer_text": "explained",
            "answered_by": "user-1",
            "answered_at": clock.now(),
        }
    )
    with db.transaction(conn):
        objections.replace_objection(conn, cleared, at=clock.now())
    for attempt in (ObjectionStatus.SUPERSEDED, ObjectionStatus.OPEN):
        with pytest.raises(ConflictingWriteError):
            writer.write_objection(open_obj.model_copy(update={"status": attempt}))
    assert objections.get_objection(conn, open_obj.objection_id) == cleared
    assert _replaced_events(conn) == []


def test_objection_superseded_then_reraised_open_raises(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _make_running(conn, clock)
    writer = _writer(conn, clock, agent=AgentName.CHALLENGER)
    first = _objection(AgentName.CHALLENGER)
    writer.write_objection(first)
    writer.write_objection(first.model_copy(update={"status": ObjectionStatus.SUPERSEDED}))
    with pytest.raises(ConflictingWriteError):
        writer.write_objection(first)


def test_withdrawn_finding_is_replaced_by_a_superseded_row_with_one_audit_event(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _make_running(conn, clock)
    writer = _writer(conn, clock, agent=AgentName.CASH_FLOW)
    original = _finding(AgentName.CASH_FLOW)
    writer.write_finding(original)
    withdrawn = original.model_copy(update={"status": ObjectionStatus.SUPERSEDED})
    writer.write_finding(withdrawn)
    writer.write_finding(withdrawn)
    assert findings.list_findings(conn, _CASE_ID, 1) == (withdrawn,)
    (event,) = _replaced_events(conn)
    assert event["subject_ref"] == "findings:FINDING-W1"
