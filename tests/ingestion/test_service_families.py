"""T-FAM-01..: a classified KYC record, Udyam certificate or bureau report is parsed by its own parser in the child,
converted with its evidence rows, written, and checkpointed (W3-HK-03 wiring). GST-3B is not here: its converter
needs a keyed GSTIN hash that does not exist yet (J2), so it still fails closed (T-CLW-06)."""

from __future__ import annotations

import pytest
from synthetic.renderers.bureau_report import render_bureau_report
from synthetic.renderers.kyc_pack import render_kyc_pack
from synthetic.renderers.udyam import render_udyam
from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c
from tests.ingestion.fakes import FakeStore
from tests.ingestion.test_service import Rig

from saakshya.contracts.enums import DocType

pytestmark = pytest.mark.unit

BUILDS = (("A", build_scenario_a), ("B", build_scenario_b), ("C", build_scenario_c))
KYC = [(n, m) for n, b in BUILDS for m in b(1)[0].kyc_packs]
UDYAM = [(n, m) for n, b in BUILDS for m in b(1)[0].udyam_records]
BUREAU = [(n, m) for n, b in BUILDS for m in b(1)[0].bureau_reports]
SKIP = {"field_ev_ids", "case_id", "doc_id", "subject", "ev_ids"}


def run_one(doc_type: DocType, pdf: bytes, store: FakeStore | None = None):  # type: ignore[no-untyped-def]
    rig = Rig([("DOC-F-001", pdf, doc_type)], store=store)
    return rig, rig.run()


@pytest.mark.parametrize(
    ("doc_type", "name", "model", "render"),
    [
        *[(DocType.KYC, n, m, render_kyc_pack) for n, m in KYC],
        *[(DocType.UDYAM, n, m, render_udyam) for n, m in UDYAM],
        *[(DocType.BUREAU_REPORT, n, m, render_bureau_report) for n, m in BUREAU],
    ],
    ids=lambda v: v if isinstance(v, str) else None,
)
def test_fam_01_each_generated_document_is_parsed_into_its_fixture(
    doc_type, name, model, render
) -> None:  # type: ignore[no-untyped-def]
    rig, report = run_one(doc_type, render(model).pdf)
    (profile,) = report.documents
    assert (profile.parse_status, profile.error_code) == ("PARSED", None)
    assert profile.classified_by == "RULE" and profile.classifier_confidence_pct >= 80
    (written,) = rig.store.parsed.values()
    assert written.model_dump(exclude=SKIP) == model.model_dump(exclude=SKIP)
    assert rig.store.evidence  # the page and field rows the ids point at
    assert rig.store.done == {"DOC-F-001": "PARSED"}
    assert rig.store.calls[-1] == "mark_document_done"  # the checkpoint is last


def test_fam_02_a_kyc_record_in_the_kyc_slot_is_claimed_to_be_the_applicants() -> None:
    _, model = KYC[0]
    rig, _ = run_one(DocType.KYC, render_kyc_pack(model).pdf)
    (written,) = rig.store.parsed.values()
    assert written.subject == "APPLICANT"  # the officer's word; Credit Risk compares name and PAN


def test_fam_03_the_same_document_ingested_twice_adds_no_row() -> None:
    _, model = UDYAM[0]
    pdf = render_udyam(model).pdf
    store = FakeStore()
    run_one(DocType.UDYAM, pdf, store)
    changes = store.changes
    run_one(DocType.UDYAM, pdf, store)
    assert store.changes == changes


def test_fam_04_a_document_of_another_family_in_the_slot_is_refused_not_parsed() -> None:
    _, model = KYC[0]
    rig, report = run_one(DocType.UDYAM, render_kyc_pack(model).pdf)
    (profile,) = report.documents
    assert (profile.parse_status, profile.error_code) == ("FAILED", "E-ING-004")
    assert rig.store.parsed == {} and rig.store.evidence == {}


def test_fam_05_a_family_parser_that_cannot_answer_fails_the_document_closed() -> None:
    _, model = BUREAU[0]
    pdf = render_bureau_report(model).pdf

    def broken(task, data, **kw):  # type: ignore[no-untyped-def]
        from tests.ingestion.upload.fakes import in_process_runner

        if task.endswith("parse_bureau_pdf"):
            from saakshya.ingestion.child.parent import ChildOutcome

            return ChildOutcome(result=None, error_code="E-ING-003", detail="x")
        return in_process_runner(task, data, **kw)

    rig = Rig([("DOC-F-001", pdf, DocType.BUREAU_REPORT)], runner=broken)
    (profile,) = rig.run().documents
    assert (profile.parse_status, profile.error_code) == ("FAILED", "E-ING-003")
    assert rig.store.parsed == {}


def test_fam_06_the_scan_still_runs_for_a_parsed_family_document() -> None:
    _, model = KYC[0]
    called: list[str] = []

    def spy(task, data, **kw):  # type: ignore[no-untyped-def]
        from tests.ingestion.upload.fakes import in_process_runner

        called.append(task.split(":")[1])
        return in_process_runner(task, data, **kw)

    Rig([("DOC-F-001", render_kyc_pack(model).pdf, DocType.KYC)], runner=spy).run()
    assert sorted(called) == [
        "classify_pdf",
        "parse_kyc_pdf",
        "scan_document",
    ]  # each once, side by side


@pytest.mark.parametrize(
    ("doc_type", "render", "model"),
    [
        (DocType.KYC, render_kyc_pack, KYC[0][1]),
        (DocType.UDYAM, render_udyam, UDYAM[0][1]),
        (DocType.BUREAU_REPORT, render_bureau_report, BUREAU[0][1]),
    ],
)
def test_fam_07_each_family_runs_in_the_real_limited_child(doc_type, render, model) -> None:  # type: ignore[no-untyped-def]
    from saakshya.ingestion.child.parent import run_in_child

    rig = Rig([("DOC-F-001", render(model).pdf, doc_type)], runner=run_in_child)
    (profile,) = rig.run().documents
    assert (profile.parse_status, profile.error_code) == ("PARSED", None)
    assert len(rig.store.parsed) == 1


def test_fam_08_a_value_the_parser_could_not_read_makes_the_document_partial_not_parsed() -> None:
    from synthetic.renderers.kyc_pack import Variant

    _, model = KYC[0]
    pdf = render_kyc_pack(
        model, Variant.ALTERED, field="date_of_birth_or_incorporation", text="32/13/2015"
    ).pdf
    rig, report = run_one(DocType.KYC, pdf)
    (profile,) = report.documents
    assert profile.parse_status == "PARTIAL" and profile.error_code is None
    assert rig.store.done == {"DOC-F-001": "PARTIAL"}
