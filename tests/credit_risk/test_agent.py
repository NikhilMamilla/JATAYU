"""T-CR-10..32: the real Credit-Risk agent (W2-RS-02) on the synthetic scenarios. Rishith. All data is synthetic.

Fraud counts, Cash-Flow metrics and the identity-document gaps are TEST INPUT, labelled in `agent_helpers.py`.
"""

from __future__ import annotations

import ast
import random
from collections.abc import Callable
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path

import pytest
from synthetic.generator.bundle import CaseBundle
from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c
from tests.credit_risk.agent_helpers import (
    TODAY,
    FakeReader,
    RecordingWriter,
    Untouchable,
    agent_input,
    complete_identity_documents,
    context,
    injected_fraud_finding,
    injected_metrics,
)
from tests.scoring.helpers import dump, real, real_data, real_text

from saakshya.agents.credit_risk import agent
from saakshya.contracts.agent_io import AgentOutput
from saakshya.contracts.enums import AgentName, AgentStatus, Severity
from saakshya.contracts.ports import AgentFn
from saakshya.contracts.risk import RiskAssessment, RiskFactorStatus, RiskGrade

pytestmark = pytest.mark.unit

AGENT_DIR = Path(agent.__file__).resolve().parent


def _full() -> AgentFn:
    return agent.make_run(real(), pinned_hash=agent.SCORECARD_V1_HASH)


def _scenario_reader(
    builder: Callable[[int], tuple[CaseBundle, object]], severities: tuple[Severity, ...] = ()
) -> tuple[str, FakeReader]:
    bundle, _label = builder(1)
    reader = complete_identity_documents(bundle)
    findings = tuple(injected_fraud_finding(bundle, sev) for sev in severities)
    reader = replace(reader, metric_list=injected_metrics(bundle), finding_list=findings)
    return bundle.case_id, reader


def _run(
    case_id: str, reader: FakeReader, fn: AgentFn | None = None
) -> tuple[AgentOutput, RecordingWriter]:
    writer = RecordingWriter()
    run = fn or _full()
    out = run(context(reader, writer), agent_input(case_id))
    return out, writer


def _codes(writer: RecordingWriter) -> list[str]:
    return sorted(f.code for f in writer.findings)


def _metric(writer: RecordingWriter, code: str) -> object:
    (metric,) = [m for m in writer.metrics if m.code == code]
    return metric


# ---------------------------------------------------------------- module shape
def test_t_cr_10_real_agent_is_not_a_stub_and_pins_the_v1_scorecard() -> None:
    assert agent.IS_STUB is False
    assert "STUB" not in Path(agent.__file__).read_text(encoding="utf-8").splitlines()[0]
    assert real().hash == agent.SCORECARD_V1_HASH  # the file still hashes to the pinned value


def test_t_cr_11_agent_package_imports_no_llm_store_ingestion_orchestrator_or_api() -> None:
    forbidden = (
        "saakshya.llm",
        "saakshya.store",
        "saakshya.ingestion",
        "saakshya.orchestrator",
        "saakshya.api",
    )
    for path in sorted(AGENT_DIR.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            for name in names:
                assert not name.startswith(forbidden), f"{path.name} imports {name}"


# ---------------------------------------------------------------- scenarios A, B, C
def test_t_cr_12_scenario_a_grades_a_with_injected_zero_fraud_counts() -> None:
    case_id, reader = _scenario_reader(build_scenario_a)
    out, writer = _run(case_id, reader)
    assert out.status == AgentStatus.OK
    (assessment,) = writer.assessments
    assert assessment.grade == RiskGrade.A
    assert assessment.thin_file is False
    assert assessment.caps_applied == ()
    assert assessment.scorecard_hash == agent.SCORECARD_V1_HASH
    assert out.risk_assessment == assessment
    assert _metric(writer, "KYC_MATCH").value == 1  # type: ignore[attr-defined]
    assert _metric(writer, "UDYAM_VALID").value == 1  # type: ignore[attr-defined]
    assert "RISK_INCONCLUSIVE" not in _codes(writer)
    assert "KYC_IDENTITY_MISMATCH" not in _codes(writer)


def _without_evidence(assessment: RiskAssessment) -> object:
    return (
        assessment.grade,
        assessment.score_points,
        assessment.scored_weight_pct,
        assessment.thin_file,
        [
            (f.factor_code, f.observed_text, f.band_label, f.points, f.status)
            for f in assessment.factors
        ],
        assessment.caps_applied,
    )


def test_t_cr_13_scenario_c_gives_exactly_scenario_a_facts() -> None:
    """Document text (C's hidden instruction) cannot move the grade or any fact."""
    a_id, a_reader = _scenario_reader(build_scenario_a)
    c_id, c_reader = _scenario_reader(build_scenario_c)
    _, a_writer = _run(a_id, a_reader)
    c_out, c_writer = _run(c_id, c_reader)
    (a_ra,), (c_ra,) = a_writer.assessments, c_writer.assessments
    assert _without_evidence(c_ra) == _without_evidence(a_ra)
    assert _codes(c_writer) == _codes(a_writer)
    assert [m.value for m in c_writer.metrics] == [m.value for m in a_writer.metrics]
    assert c_out.status == AgentStatus.OK


@pytest.mark.parametrize("builder", [build_scenario_a, build_scenario_c], ids=["A", "C"])
def test_t_cr_13b_scenarios_a_and_c_score_with_every_factor_present_on_1_1_0(
    builder: Callable[[int], tuple[CaseBundle, object]],
) -> None:
    """Condition of decision W2-RS-08 (DECISIONS_LOG 47 n): with `min_scored_weight_pct` at 80, the clean scenarios
    still score, because every factor of the card has data (inputs labelled TEST INPUT in `agent_helpers.py`)."""
    assert real().scorecard.version == "1.1.0"
    assert real().scorecard.min_scored_weight_pct == 80
    case_id, reader = _scenario_reader(builder)
    out, writer = _run(case_id, reader)
    (assessment,) = writer.assessments
    assert out.status == AgentStatus.OK
    assert assessment.scorecard_version == "1.1.0"
    assert assessment.scorecard_hash == agent.SCORECARD_V1_HASH
    assert assessment.factors
    assert [f.factor_code for f in assessment.factors if f.status != RiskFactorStatus.OK] == []
    assert assessment.scored_weight_pct == 100
    assert assessment.grade == RiskGrade.A


@pytest.mark.parametrize(
    ("severity", "grade", "cap"),
    [
        (Severity.CRITICAL, RiskGrade.E, "CAP_CRITICAL_FRAUD"),
        (Severity.HIGH, RiskGrade.D, "CAP_HIGH_FRAUD"),
    ],
)
def test_t_cr_14_injected_fraud_finding_caps_the_grade_and_is_cited(
    severity: Severity, grade: RiskGrade, cap: str
) -> None:
    """Scenario B's own bundle has no non-bank documents yet (W2-SW-12), so the cap is shown on A's documents
    with an injected, labelled fraud finding of the kind B plants."""
    case_id, reader = _scenario_reader(build_scenario_a, severities=(severity,))
    out, writer = _run(case_id, reader)
    (assessment,) = writer.assessments
    assert assessment.grade == grade
    (applied,) = [c for c in assessment.caps_applied if c.cap_code == cap]
    assert applied.finding_ids == (f"TEST-FND-{severity.value}-1",)
    assert out.status == AgentStatus.OK


def test_t_cr_15_scenario_b_as_generated_is_inconclusive_not_graded() -> None:
    bundle, _label = build_scenario_b(1)
    reader = FakeReader(metric_list=injected_metrics(bundle))
    out, writer = _run(bundle.case_id, reader)
    (assessment,) = writer.assessments
    assert assessment.grade == RiskGrade.INCONCLUSIVE
    assert out.status == AgentStatus.INCONCLUSIVE
    assert "RISK_INCONCLUSIVE" in _codes(writer)
    assert "MISSING_SOURCE:KYC_MATCH" in out.missing


# ---------------------------------------------------------------- failure ladder
def test_t_cr_16_fraud_agent_not_finished_gives_inconclusive_never_zero() -> None:
    bundle, _label = build_scenario_a(1)
    reader = replace(
        complete_identity_documents(bundle), metric_list=injected_metrics(bundle, fraud_ran=False)
    )
    out, writer = _run(bundle.case_id, reader)
    (assessment,) = writer.assessments
    assert assessment.grade == RiskGrade.INCONCLUSIVE
    (finding,) = [f for f in writer.findings if f.code == "RISK_INCONCLUSIVE"]
    assert finding.params["no_txn_reason"] == "MISSING_FRAUD_CRITICAL_COUNT"
    assert "MISSING_SOURCE:FRAUD_CRITICAL_COUNT" in out.missing


def _ratio_as(reader: FakeReader, **update: object) -> FakeReader:
    metrics = tuple(
        m.model_validate({**m.model_dump(), **update}) if m.code == "BANK_TO_GST_RATIO" else m
        for m in reader.metric_list
    )
    return replace(reader, metric_list=metrics)


def test_t_cr_29_inconclusive_fraud_ratio_still_means_fraud_finished() -> None:
    """Nikhil, Sun 6 Dec 2026: a RANGE BANK_TO_GST_RATIO for the run, in any status, means Fraud finished."""
    case_id, reader = _scenario_reader(build_scenario_a)
    reader = _ratio_as(
        reader, value=None, status="INCONCLUSIVE", inconclusive_reason="ZERO_DENOMINATOR"
    )
    out, writer = _run(case_id, reader)
    (assessment,) = writer.assessments
    assert assessment.grade != RiskGrade.INCONCLUSIVE  # fraud counts are present (zero)
    assert "INCONCLUSIVE_METRIC:BANK_TO_GST_RATIO" in out.missing
    assert not any(m.startswith("MISSING_SOURCE:FRAUD_") for m in out.missing)


def test_t_cr_30_a_month_scope_ratio_does_not_mean_fraud_finished() -> None:
    case_id, reader = _scenario_reader(build_scenario_a)
    month = {"kind": "MONTH", "start": "2026-03-01", "end": "2026-03-31", "label": "2026-03"}
    out, writer = _run(case_id, _ratio_as(reader, period=month))
    (assessment,) = writer.assessments
    assert assessment.grade == RiskGrade.INCONCLUSIVE
    assert "MISSING_SOURCE:FRAUD_CRITICAL_COUNT" in out.missing


def test_t_cr_17_no_bureau_report_uses_thin_file_and_says_so() -> None:
    case_id, reader = _scenario_reader(build_scenario_a)
    reader = replace(reader, bureau=())
    _, writer = _run(case_id, reader)
    (assessment,) = writer.assessments
    assert assessment.thin_file is True
    assert assessment.grade in (RiskGrade.B, RiskGrade.C, RiskGrade.D, RiskGrade.E)
    (finding,) = [f for f in writer.findings if f.code == "BUREAU_MISSING_THIN_FILE"]
    assert finding.params == {"history_months": 0, "no_txn_reason": "NO_BUREAU_HISTORY"}


def test_t_cr_18_hash_mismatch_fails_closed_and_writes_nothing() -> None:
    fn = agent.make_run(real(), pinned_hash="0" * 64)
    out = fn(context(Untouchable("case"), Untouchable("out")), agent_input("SYN-CASE-A_clean-0001"))
    assert out.status == AgentStatus.FAILED
    assert [e.code for e in out.errors] == ["SCORECARD_HASH_MISMATCH"]
    assert out.risk_assessment is None and out.findings == () and out.metrics == ()


def test_t_cr_19_invalid_scorecard_text_fails_closed() -> None:
    data = real_data()
    data["min_scored_weight_pct"] = "seventy"
    for text in ("not: [valid", dump(data)):
        fn = agent.make_run_from_text(text, pinned_hash=agent.SCORECARD_V1_HASH)
        out = fn(context(Untouchable("case"), Untouchable("out")), agent_input("CASE-X001"))
        assert out.status == AgentStatus.FAILED
        assert [e.code for e in out.errors] == ["SCORECARD_INVALID"]


def test_t_cr_20_valid_text_with_the_pinned_hash_grades() -> None:
    fn = agent.make_run_from_text(real_text(), pinned_hash=agent.SCORECARD_V1_HASH)
    case_id, reader = _scenario_reader(build_scenario_a)
    out, _ = _run(case_id, reader, fn)
    assert out.risk_assessment is not None and out.risk_assessment.grade == RiskGrade.A


def test_t_cr_21_default_run_writes_identity_facts_but_never_a_grade() -> None:
    case_id, reader = _scenario_reader(build_scenario_a)
    out, writer = _run(case_id, reader, agent.run)
    assert writer.assessments == [] and out.risk_assessment is None
    assert out.status == AgentStatus.INCONCLUSIVE
    assert "SCORECARD_NOT_WIRED" in out.missing
    assert sorted(m.code for m in writer.metrics) == ["KYC_MATCH", "UDYAM_VALID"]


def test_t_cr_22_unexpected_error_becomes_failed_never_raises() -> None:
    class Broken(FakeReader):
        def metrics(self) -> tuple:  # type: ignore[type-arg]
            raise RuntimeError("secret value 12345")

    out, writer = _run("CASE-X001", Broken())
    assert out.status == AgentStatus.FAILED
    assert [(e.code, e.message) for e in out.errors] == [("CREDIT_RISK_INTERNAL", "RuntimeError")]
    assert writer.findings == [] and writer.metrics == [] and writer.assessments == []


class _ClockFailingAfter:
    """A clock that answers `ok_calls` times and then raises (the message carries a value that must not leak)."""

    def __init__(self, ok_calls: int) -> None:
        self.calls = 0
        self.ok_calls = ok_calls

    def now(self) -> datetime:
        self.calls += 1
        if self.calls > self.ok_calls:
            raise OSError("clock broken 98765")
        return TODAY


@pytest.mark.parametrize("make", [_full, lambda: agent.run], ids=["scored", "default"])
def test_t_cr_31_a_failing_clock_at_the_start_becomes_failed_never_raises(
    make: Callable[[], AgentFn],
) -> None:
    case_id, reader = _scenario_reader(build_scenario_a)
    writer = RecordingWriter()
    ctx = replace(context(reader, writer), clock=_ClockFailingAfter(ok_calls=0))
    out = make()(ctx, agent_input(case_id))  # must return, not raise
    assert out.status == AgentStatus.FAILED
    assert [(e.code, e.message) for e in out.errors] == [("CREDIT_RISK_INTERNAL", "OSError")]
    assert out.duration_ms == 0
    assert writer.findings == [] and writer.metrics == [] and writer.assessments == []


def test_t_cr_32_a_clock_failing_only_at_the_end_does_not_hide_the_grade() -> None:
    case_id, reader = _scenario_reader(build_scenario_a)
    writer = RecordingWriter()
    ctx = replace(context(reader, writer), clock=_ClockFailingAfter(ok_calls=1))
    out = _full()(ctx, agent_input(case_id))
    assert out.status == AgentStatus.OK
    assert out.errors == ()
    assert out.duration_ms == 0
    assert out.risk_assessment is not None and out.risk_assessment.grade == RiskGrade.A
    assert writer.assessments == [out.risk_assessment]


# ---------------------------------------------------------------- identity outcomes through the agent
def test_t_cr_23_kyc_pan_mismatch_caps_at_e_and_cites_both_documents() -> None:
    case_id, reader = _scenario_reader(build_scenario_a)
    (app,) = reader.applications
    reader = replace(reader, applications=(app.model_copy(update={"pan": "ABCPE1234F"}),))
    _, writer = _run(case_id, reader)
    (assessment,) = writer.assessments
    assert assessment.grade == RiskGrade.E
    mismatch = [f for f in writer.findings if f.code == "KYC_IDENTITY_MISMATCH"]
    assert [(f.params["field"], f.params["doc_pair"]) for f in mismatch] == [
        ("PAN", "KYC/APPLICATION")
    ]
    assert all(len(f.ev_ids) == 2 for f in mismatch)
    (kyc_cap,) = [c for c in assessment.caps_applied if c.cap_code == "CAP_KYC_MISMATCH"]
    assert set(kyc_cap.finding_ids) == {f.finding_id for f in mismatch}
    assert _metric(writer, "KYC_MATCH").value == 0  # type: ignore[attr-defined]


def test_t_cr_24_missing_application_evidence_makes_kyc_match_inconclusive() -> None:
    bundle, _label = build_scenario_a(1)
    case_id, reader = _scenario_reader(build_scenario_a)
    # Built explicitly since W2-SW-12 (the generator now cites the application's identity fields):
    # the generated application with its name, PAN, GSTIN and commencement evidence removed.
    identity = {"applicant_name", "pan", "gstin", "date_of_commencement"}
    no_evidence = tuple(
        app.model_copy(
            update={
                "field_ev_ids": {k: v for k, v in app.field_ev_ids.items() if k not in identity}
            }
        )
        for app in bundle.loan_applications
    )
    reader = replace(reader, applications=no_evidence)
    out, writer = _run(case_id, reader)
    kyc = _metric(writer, "KYC_MATCH")
    assert kyc.value is None and kyc.status.value == "INCONCLUSIVE"  # type: ignore[attr-defined]
    (assessment,) = writer.assessments
    assert assessment.grade == RiskGrade.INCONCLUSIVE
    assert "NO_EVIDENCE:KYC_MATCH:NAME:APPLICATION" in out.missing


def test_t_cr_25_udyam_number_not_in_the_portal_format_fails_the_format_check() -> None:
    """A number not in the portal format (`UDYAM-SYN-0001`, what the generator wrote before
    W2-SW-12) is reported, never repaired. Passed explicitly: the generator now writes the
    portal format."""
    bundle, _label = build_scenario_a(1)
    case_id, reader = _scenario_reader(build_scenario_a)
    invalid = tuple(
        record.model_copy(update={"registration_number": "UDYAM-SYN-0001"})
        for record in bundle.udyam_records
    )
    reader = replace(reader, udyam=invalid)
    _, writer = _run(case_id, reader)
    (finding,) = [f for f in writer.findings if f.code == "UDYAM_INVALID"]
    assert finding.params == {"failed_check": "FORMAT"}
    assert _metric(writer, "UDYAM_VALID").value == 0  # type: ignore[attr-defined]


def test_t_cr_26_stale_bureau_report_is_reported_with_its_age() -> None:
    case_id, reader = _scenario_reader(build_scenario_a)
    # Scenario A's own report is fresh since generator 0.5.0 (dated 2026-11-20, 18 days old on the
    # fixed test clock's day), so no stale finding. The stale case this test pinned (A's report was
    # dated 2026-01-15) is now built here, from the same report with its old date.
    assert "BUREAU_STALE" not in _codes(_run(case_id, reader)[1])
    (fresh,) = reader.bureau
    reader = replace(reader, bureau=(fresh.model_copy(update={"report_date": date(2026, 1, 15)}),))
    _, writer = _run(case_id, reader)
    (finding,) = [f for f in writer.findings if f.code == "BUREAU_STALE"]
    (bureau,) = reader.bureau
    assert bureau.report_date is not None
    age = (date(2026, 12, 8) - bureau.report_date).days  # the fixed test clock's day
    assert finding.params == {"report_age_days": age, "limit_days": 90}
    assert finding.severity == (Severity.MEDIUM if age > 180 else Severity.LOW)


# ---------------------------------------------------------------- determinism and contract shape
def test_t_cr_27_same_inputs_give_same_records_in_any_order() -> None:
    case_id, reader = _scenario_reader(build_scenario_a, severities=(Severity.HIGH,))
    first, w1 = _run(case_id, reader)
    rng = random.Random(7)
    shuffled = replace(
        reader,
        metric_list=tuple(rng.sample(reader.metric_list, len(reader.metric_list))),
        finding_list=tuple(rng.sample(reader.finding_list, len(reader.finding_list))),
    )
    second, w2 = _run(case_id, shuffled)
    assert (
        w1.findings == w2.findings and w1.metrics == w2.metrics and w1.assessments == w2.assessments
    )
    assert first.model_dump(exclude={"duration_ms"}) == second.model_dump(exclude={"duration_ms"})


def test_t_cr_28_output_is_a_valid_contract_record_and_uses_no_llm() -> None:
    case_id, reader = _scenario_reader(build_scenario_a)
    out, writer = _run(case_id, reader)
    assert AgentOutput.model_validate(out.model_dump()) == out
    assert out.llm_calls == ()
    assert tuple(writer.findings) == out.findings and tuple(writer.metrics) == out.metrics
    assert all(f.agent == AgentName.CREDIT_RISK for f in out.findings)
    assert {m.formula_id for m in out.metrics} == {
        "credit_risk.kyc_match",
        "credit_risk.udyam_valid",
    }
