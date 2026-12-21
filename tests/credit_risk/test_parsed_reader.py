"""T-CR-54..61: Credit Risk on parsed documents (W3-RS-01). Rishith. All data is synthetic.

The documents are our own synthetic PDFs: rendered from the scenario fixtures, parsed by the four merged parsers and
converted to contract records. No real document layout is tested. The worker does not do this yet: the tests do.
Cash-Flow metrics and fraud findings are TEST INPUT, labelled in `agent_helpers.py`.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import replace
from typing import Any

import pytest
from synthetic.generator.bundle import CaseBundle
from synthetic.renderers import bureau_report, kyc_pack, loan_application, udyam
from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c
from tests.credit_risk.agent_helpers import (
    FakeReader,
    RecordingWriter,
    agent_input,
    context,
    injected_fraud_finding,
    injected_metrics,
)
from tests.scoring.helpers import real

from saakshya.agents.credit_risk import agent
from saakshya.agents.credit_risk.parsed_reader import (
    ERROR_OTHER_CASE,
    ParsedDocuments,
    ParsedDocumentsReader,
)
from saakshya.contracts.enums import AgentStatus, Severity
from saakshya.contracts.ports import CaseReader
from saakshya.contracts.risk import RiskAssessment, RiskGrade
from saakshya.ingestion.application_evidence import ApplicationIdentity, to_loan_application
from saakshya.ingestion.bureau_evidence import BureauIdentity, to_bureau_report
from saakshya.ingestion.kyc_evidence import KycIdentity, to_kyc_pack
from saakshya.ingestion.parsers.application.parse import parse_application
from saakshya.ingestion.parsers.bureau.parse import parse_bureau_report
from saakshya.ingestion.parsers.kyc.parse import parse_kyc
from saakshya.ingestion.parsers.udyam.parse import parse_udyam
from saakshya.ingestion.udyam_evidence import UdyamIdentity, to_udyam_record

pytestmark = pytest.mark.unit

Builder = Callable[[int], tuple[CaseBundle, object]]
SCENARIOS = pytest.mark.parametrize(
    ("builder", "severities"),
    [(build_scenario_a, ()), (build_scenario_b, (Severity.CRITICAL,)), (build_scenario_c, ())],
    ids=["A", "B", "C"],
)


def _sha(pdf: bytes) -> str:
    return hashlib.sha256(pdf).hexdigest()


def _parse_all(
    bundle: CaseBundle, *, bureau_pdf: bytes | None = None, application_pdf: bytes | None = None
) -> tuple[ParsedDocuments, set[str]]:
    """The bundle's identity documents as PDFs, parsed and converted. Also returns every evidence id written."""
    (kyc,) = bundle.kyc_packs
    (udy,) = bundle.udyam_records
    (bur,) = bundle.bureau_reports
    (app,) = bundle.loan_applications

    pdf = kyc_pack.render_kyc_pack(kyc).pdf
    kyc_report = parse_kyc(pdf).kyc
    assert kyc_report is not None
    k = to_kyc_pack(
        kyc_report, KycIdentity(bundle.case_id, "DOC-KYC-TEST", _sha(pdf), 1, kyc.subject)
    )
    pdf = udyam.render_udyam(udy).pdf
    udyam_report = parse_udyam(pdf).udyam
    assert udyam_report is not None
    u = to_udyam_record(udyam_report, UdyamIdentity(udy.case_id, udy.doc_id, _sha(pdf), 1))
    pdf = bureau_pdf or bureau_report.render_bureau_report(bur).pdf
    bureau_summary = parse_bureau_report(pdf).bureau
    assert bureau_summary is not None
    b = to_bureau_report(bureau_summary, BureauIdentity(bur.case_id, bur.doc_id, _sha(pdf), 1))
    pdf = application_pdf or loan_application.render_loan_application(app).pdf
    application_report = parse_application(pdf).application
    assert application_report is not None
    a = to_loan_application(
        application_report, ApplicationIdentity(app.case_id, app.doc_id, _sha(pdf), 1)
    )
    assert k.pack is not None and u.record is not None
    assert b.report is not None and a.application is not None
    documents = ParsedDocuments(
        kyc_packs=(k.pack,),
        udyam_records=(u.record,),
        bureau_reports=(b.report,),
        loan_applications=(a.application,),
    )
    return documents, {e.ev_id for c in (k, u, b, a) for e in c.evidence}


def _seeded(bundle: CaseBundle, severities: tuple[Severity, ...] = ()) -> FakeReader:
    """What the agent reads today: the bundle's own records, unchanged."""
    return FakeReader(
        kyc=tuple(bundle.kyc_packs),
        udyam=tuple(bundle.udyam_records),
        bureau=tuple(bundle.bureau_reports),
        applications=tuple(bundle.loan_applications),
        metric_list=injected_metrics(bundle),
        finding_list=tuple(injected_fraud_finding(bundle, s) for s in severities),
    )


def _on_parsed(bundle: CaseBundle, base: FakeReader, parsed: ParsedDocuments) -> CaseReader:
    return ParsedDocumentsReader(base, parsed, case_id=bundle.case_id)  # type: ignore[arg-type]


def _run(bundle: CaseBundle, reader: object) -> tuple[RiskAssessment, RecordingWriter, AgentStatus]:
    writer = RecordingWriter()
    run = agent.make_run(real(), pinned_hash=agent.SCORECARD_V1_HASH)
    out = run(context(reader, writer), agent_input(bundle.case_id))
    (assessment,) = writer.assessments
    return assessment, writer, out.status


def _grade_facts(assessment: RiskAssessment) -> object:
    """Everything the grade says except which evidence rows it cites and the finding ids of its caps."""
    return (
        assessment.grade,
        assessment.score_points,
        assessment.scored_weight_pct,
        assessment.thin_file,
        [
            (f.factor_code, f.observed_text, f.band_label, f.points, f.status)
            for f in assessment.factors
        ],
        [c.cap_code for c in assessment.caps_applied],
    )


def _finding_facts(writer: RecordingWriter) -> list[tuple[str, str]]:
    return sorted((f.code, f.summary) for f in writer.findings)


@SCENARIOS
def test_t_cr_54_parsed_documents_give_the_seeded_grade_factor_by_factor(
    builder: Builder, severities: tuple[Severity, ...]
) -> None:
    bundle, _ = builder(1)
    base = _seeded(bundle, severities)
    parsed, _ = _parse_all(bundle)
    seeded_result, seeded_writer, seeded_status = _run(bundle, base)
    got, writer, status = _run(bundle, _on_parsed(bundle, base, parsed))
    assert _grade_facts(got) == _grade_facts(seeded_result)
    assert _finding_facts(writer) == _finding_facts(seeded_writer)
    assert [(m.code, m.value, m.status) for m in writer.metrics] == [
        (m.code, m.value, m.status) for m in seeded_writer.metrics
    ]
    assert status == seeded_status
    if severities:
        assert got.grade == RiskGrade.E  # a critical fraud finding still caps B
    else:
        assert got.grade == RiskGrade.A


@SCENARIOS
def test_t_cr_55_every_identity_fact_cites_a_row_of_a_parsed_document(
    builder: Builder, severities: tuple[Severity, ...]
) -> None:
    bundle, _ = builder(1)
    parsed, rows = _parse_all(bundle)
    # The base reader has no identity documents here, so a citation can only come from the parsed ones.
    base = replace(_seeded(bundle, severities), kyc=(), udyam=(), bureau=(), applications=())
    _, writer, _ = _run(bundle, _on_parsed(bundle, base, parsed))
    metrics = {m.code: m for m in writer.metrics}
    for code in ("KYC_MATCH", "UDYAM_VALID"):
        assert metrics[code].input_ev_ids
        assert set(metrics[code].input_ev_ids) <= rows
    bureau = parsed.bureau_reports
    assert bureau is not None
    assert set(bureau[0].field_ev_ids.values()) <= rows


def test_t_cr_56_a_refused_bureau_report_gives_the_thin_file_card_not_the_seeded_report() -> None:
    bundle, _ = build_scenario_a(1)
    base = _seeded(bundle)
    parsed, _ = _parse_all(bundle)
    no_report_today, _, _ = _run(bundle, replace(base, bureau=()))
    refused, writer, _ = _run(bundle, _on_parsed(bundle, base, replace(parsed, bureau_reports=())))
    assert refused.thin_file is True
    assert _grade_facts(refused) == _grade_facts(no_report_today)
    assert "BUREAU_MISSING_THIN_FILE" in [f.code for f in writer.findings]


def test_t_cr_57_a_kind_that_was_not_parsed_is_read_from_the_base_and_kinds_never_mix() -> None:
    bundle, _ = build_scenario_a(1)
    base = _seeded(bundle)
    parsed, _ = _parse_all(bundle)
    only_bureau = ParsedDocuments(bureau_reports=parsed.bureau_reports)
    reader = ParsedDocumentsReader(base, only_bureau, case_id=bundle.case_id)  # type: ignore[arg-type]
    assert reader.sources == {
        "KYC": "BASE",
        "UDYAM": "BASE",
        "BUREAU": "PARSED",
        "LOAN_APPLICATION": "BASE",
    }
    assert reader.bureau_reports() == parsed.bureau_reports != base.bureau
    assert reader.kyc_packs() == base.kyc
    assert reader.udyam_records() == base.udyam
    assert reader.loan_applications() == base.applications

    everything_refused = ParsedDocuments((), (), (), ())
    reader = ParsedDocumentsReader(base, everything_refused, case_id=bundle.case_id)  # type: ignore[arg-type]
    assert set(reader.sources.values()) == {"PARSED"}
    for read in (
        reader.kyc_packs,
        reader.udyam_records,
        reader.bureau_reports,
        reader.loan_applications,
    ):
        assert read() == ()


def test_t_cr_58_a_field_the_document_does_not_print_is_missing_never_the_seeded_value() -> None:
    bundle, _ = build_scenario_a(1)
    base = _seeded(bundle)
    pdf = bureau_report.render_bureau_report(
        bundle.bureau_reports[0], bureau_report.Variant.DELETED, field="utilisation_bp"
    ).pdf
    parsed, _ = _parse_all(bundle, bureau_pdf=pdf)
    writer = RecordingWriter()
    run = agent.make_run(real(), pinned_hash=agent.SCORECARD_V1_HASH)
    out = run(context(_on_parsed(bundle, base, parsed), writer), agent_input(bundle.case_id))
    assert "MISSING_FIELD:BUREAU_UTILISATION_BP" in out.missing


def test_t_cr_59_a_different_pan_on_the_parsed_application_still_caps_at_e() -> None:
    bundle, _ = build_scenario_a(1)
    base = _seeded(bundle)
    altered = bundle.loan_applications[0].model_copy(update={"pan": "ABCPE1234F"})
    pdf = loan_application.render_loan_application(altered).pdf
    parsed, rows = _parse_all(bundle, application_pdf=pdf)
    assessment, writer, _ = _run(bundle, _on_parsed(bundle, base, parsed))
    assert assessment.grade == RiskGrade.E
    assert "CAP_KYC_MISMATCH" in [c.cap_code for c in assessment.caps_applied]
    mismatches = [f for f in writer.findings if f.code == "KYC_IDENTITY_MISMATCH"]
    assert mismatches
    assert all(set(f.ev_ids) <= rows for f in mismatches)


@pytest.mark.parametrize("kind", ["udyam_records", "bureau_reports", "loan_applications"])
def test_t_cr_60_a_record_of_another_case_is_refused(kind: str) -> None:
    bundle, _ = build_scenario_a(1)
    parsed, _ = _parse_all(bundle)
    (record,) = getattr(parsed, kind)
    foreign: dict[str, Any] = {kind: (record.model_copy(update={"case_id": "CASE-OTHER-1"}),)}
    with pytest.raises(ValueError, match=ERROR_OTHER_CASE):
        _on_parsed(bundle, _seeded(bundle), replace(parsed, **foreign))


def test_t_cr_61_every_other_read_is_the_base_readers_own() -> None:
    class Base:
        """Answers every read with its own name, so a wrong delegation shows."""

        def __getattr__(self, name: str) -> Callable[..., tuple[object, ...]]:
            return lambda *args: (name, *args)

    reader: Any = ParsedDocumentsReader(Base(), ParsedDocuments(), case_id="CASE-X-1")  # type: ignore[arg-type]
    reads = [n for n in vars(CaseReader) if not n.startswith("_")]
    assert len(reads) >= 18
    for name in reads:
        args = ("CASE-X-1", 1) if name == "get_risk_assessment" else ()
        assert getattr(reader, name)(*args) == (name, *args)
