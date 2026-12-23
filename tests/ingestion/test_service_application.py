"""T-APW-01..: a classified loan application is parsed by its own parser in the child, converted with its evidence rows,
written, and checkpointed (W3-HK-03 wiring, the same way as KYC, Udyam, bureau and financial statements). Nothing in it
needs a key, an officer-stated value or a contract change: every value is read from the form, and the case, document,
hash and run number come from the upload."""

from __future__ import annotations

import pytest
from synthetic.renderers.kyc_pack import render_kyc_pack
from synthetic.renderers.loan_application import Variant, render_loan_application
from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c
from tests.ingestion.fakes import FakeStore
from tests.ingestion.test_service import Rig

from saakshya.contracts.enums import DocType

pytestmark = pytest.mark.unit

BUILDS = (("A", build_scenario_a), ("B", build_scenario_b), ("C", build_scenario_c))
APPLICATIONS = [(n, m) for n, b in BUILDS for m in b(1)[0].loan_applications]
KYC = build_scenario_a(1)[0].kyc_packs[0]
SKIP = {"field_ev_ids", "case_id", "doc_id", "ev_ids"}


def run_one(pdf: bytes, store: FakeStore | None = None):  # type: ignore[no-untyped-def]
    rig = Rig([("DOC-F-001", pdf, DocType.LOAN_APPLICATION)], store=store)
    return rig, rig.run()


@pytest.mark.parametrize(("name", "model"), APPLICATIONS, ids=[n for n, _ in APPLICATIONS])
def test_apw_01_each_generated_application_is_parsed_into_its_fixture(name, model) -> None:  # type: ignore[no-untyped-def]
    rig, report = run_one(render_loan_application(model).pdf)
    (profile,) = report.documents
    assert (profile.parse_status, profile.error_code) == ("PARSED", None)
    assert profile.classified_by == "RULE" and profile.classifier_confidence_pct >= 80
    (written,) = rig.store.parsed.values()
    assert written.model_dump(exclude=SKIP) == model.model_dump(exclude=SKIP)
    assert rig.store.evidence
    assert rig.store.done == {"DOC-F-001": "PARSED"}
    assert rig.store.calls[-1] == "mark_document_done"  # the checkpoint is last


def test_apw_02_the_same_document_ingested_twice_adds_no_row() -> None:
    pdf = render_loan_application(APPLICATIONS[0][1]).pdf
    store = FakeStore()
    run_one(pdf, store)
    changes = store.changes
    run_one(pdf, store)
    assert store.changes == changes


def test_apw_03_a_document_of_another_family_in_the_slot_is_refused_not_parsed() -> None:
    rig, report = run_one(render_kyc_pack(KYC).pdf)
    (profile,) = report.documents
    assert (profile.parse_status, profile.error_code) == ("FAILED", "E-ING-004")
    assert rig.store.parsed == {} and rig.store.evidence == {}


def test_apw_04_an_application_in_another_slot_is_refused_not_parsed_as_an_application() -> None:
    pdf = render_loan_application(APPLICATIONS[0][1]).pdf
    rig = Rig([("DOC-F-001", pdf, DocType.KYC)])
    (profile,) = rig.run().documents
    assert (profile.parse_status, profile.error_code) == ("FAILED", "E-ING-004")
    assert rig.store.parsed == {}


def test_apw_05_the_scan_still_runs_for_a_parsed_application() -> None:
    called: list[str] = []

    def spy(task, data, **kw):  # type: ignore[no-untyped-def]
        from tests.ingestion.upload.fakes import in_process_runner

        called.append(task.split(":")[1])
        return in_process_runner(task, data, **kw)

    pdf = render_loan_application(APPLICATIONS[0][1]).pdf
    Rig([("DOC-F-001", pdf, DocType.LOAN_APPLICATION)], runner=spy).run()
    assert called == ["classify_pdf", "scan_document", "parse_application_pdf"]


def test_apw_06_an_application_that_cannot_be_parsed_fails_the_document_closed() -> None:
    pdf = render_loan_application(APPLICATIONS[0][1]).pdf

    def broken(task, data, **kw):  # type: ignore[no-untyped-def]
        from tests.ingestion.upload.fakes import in_process_runner

        if task.endswith("parse_application_pdf"):
            from saakshya.ingestion.child.parent import ChildOutcome

            return ChildOutcome(result=None, error_code="E-ING-003", detail="x")
        return in_process_runner(task, data, **kw)

    rig = Rig([("DOC-F-001", pdf, DocType.LOAN_APPLICATION)], runner=broken)
    (profile,) = rig.run().documents
    assert (profile.parse_status, profile.error_code) == ("FAILED", "E-ING-003")
    assert rig.store.parsed == {}


def test_apw_07_an_application_runs_in_the_real_limited_child() -> None:
    from saakshya.ingestion.child.parent import run_in_child

    pdf = render_loan_application(APPLICATIONS[0][1]).pdf
    rig = Rig([("DOC-F-001", pdf, DocType.LOAN_APPLICATION)], runner=run_in_child)
    (profile,) = rig.run().documents
    assert (profile.parse_status, profile.error_code) == ("PARSED", None)
    assert len(rig.store.parsed) == 1


@pytest.mark.parametrize("field", ["requested_amount_paise", "tenure_months", "purpose"])
def test_apw_08_a_required_line_deleted_fails_closed_and_writes_nothing(field: str) -> None:
    # the form loses a cue line, so the classifier scores it under 80 and refuses it before the parser runs (E-ING-004);
    # the parser's own refusal of a missing required value (E-ING-010) is T-APE-0x in test_application_evidence
    pdf = render_loan_application(APPLICATIONS[0][1], Variant.DELETED, field=field).pdf
    rig, report = run_one(pdf)
    (profile,) = report.documents
    assert (profile.parse_status, profile.error_code) == ("FAILED", "E-ING-004")
    assert profile.classifier_confidence_pct < 80
    assert rig.store.parsed == {} and rig.store.evidence == {}


def test_apw_09_a_value_the_parser_could_not_read_makes_the_document_partial_not_parsed() -> None:
    pdf = render_loan_application(
        APPLICATIONS[0][1], Variant.ALTERED, field="date_of_commencement", text="32/13/2015"
    ).pdf
    rig, report = run_one(pdf)
    (profile,) = report.documents
    assert profile.parse_status == "PARTIAL" and profile.error_code is None
    assert rig.store.done == {"DOC-F-001": "PARTIAL"}
