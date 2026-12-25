"""T-FIN-01..: a classified financial-statements document is parsed by its own parser in the child, converted with its
evidence rows, written, and checkpointed (W3-HK-03 wiring, the same way as KYC, Udyam and bureau). Nothing in it needs a
key, an officer-stated value or a contract change: the period, the audit status and every amount are read from the
document, and the case, document, hash and run number come from the upload."""

from __future__ import annotations

import pytest
from synthetic.renderers.financial_statements import Variant, render_financial_statements
from synthetic.renderers.kyc_pack import render_kyc_pack
from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c
from tests.ingestion.fakes import FakeStore
from tests.ingestion.test_service import Rig

from saakshya.contracts.enums import DocType

pytestmark = pytest.mark.unit

BUILDS = (("A", build_scenario_a), ("B", build_scenario_b), ("C", build_scenario_c))
FINANCIALS = [(n, m) for n, b in BUILDS for m in b(1)[0].financial_statements]
KYC = build_scenario_a(1)[0].kyc_packs[0]
SKIP = {"field_ev_ids", "case_id", "doc_id", "ev_ids"}


def run_one(pdf: bytes, store: FakeStore | None = None):  # type: ignore[no-untyped-def]
    rig = Rig([("DOC-F-001", pdf, DocType.FINANCIAL_STATEMENTS)], store=store)
    return rig, rig.run()


@pytest.mark.parametrize(("name", "model"), FINANCIALS, ids=[n for n, _ in FINANCIALS])
def test_fin_01_each_generated_statement_is_parsed_into_its_fixture(name, model) -> None:  # type: ignore[no-untyped-def]
    rig, report = run_one(render_financial_statements(model).pdf)
    (profile,) = report.documents
    assert (profile.parse_status, profile.error_code) == ("PARSED", None)
    assert profile.classified_by == "RULE" and profile.classifier_confidence_pct >= 80
    (written,) = rig.store.parsed.values()
    assert written.model_dump(exclude=SKIP) == model.model_dump(exclude=SKIP)
    assert rig.store.evidence  # the page and field rows the ids point at
    assert rig.store.done == {"DOC-F-001": "PARSED"}
    assert rig.store.calls[-1] == "mark_document_done"  # the checkpoint is last


def test_fin_02_the_same_document_ingested_twice_adds_no_row() -> None:
    pdf = render_financial_statements(FINANCIALS[0][1]).pdf
    store = FakeStore()
    run_one(pdf, store)
    changes = store.changes
    run_one(pdf, store)
    assert store.changes == changes


def test_fin_03_a_document_of_another_family_in_the_slot_is_refused_not_parsed() -> None:
    rig, report = run_one(render_kyc_pack(KYC).pdf)
    (profile,) = report.documents
    assert (profile.parse_status, profile.error_code) == ("FAILED", "E-ING-004")
    assert rig.store.parsed == {} and rig.store.evidence == {}


def test_fin_04_statements_in_another_slot_are_refused_not_parsed_as_statements() -> None:
    pdf = render_financial_statements(FINANCIALS[0][1]).pdf
    rig = Rig([("DOC-F-001", pdf, DocType.KYC)])
    (profile,) = rig.run().documents
    assert (profile.parse_status, profile.error_code) == ("FAILED", "E-ING-004")
    assert rig.store.parsed == {}


def test_fin_05_the_scan_still_runs_for_a_parsed_statement() -> None:
    called: list[str] = []

    def spy(task, data, **kw):  # type: ignore[no-untyped-def]
        from tests.ingestion.upload.fakes import in_process_runner

        called.append(task.split(":")[1])
        return in_process_runner(task, data, **kw)

    pdf = render_financial_statements(FINANCIALS[0][1]).pdf
    Rig([("DOC-F-001", pdf, DocType.FINANCIAL_STATEMENTS)], runner=spy).run()
    assert sorted(called) == [
        "classify_pdf",
        "parse_financials_pdf",
        "scan_document",
    ]  # each once, side by side


def test_fin_06_a_statement_that_cannot_be_parsed_fails_the_document_closed() -> None:
    pdf = render_financial_statements(FINANCIALS[0][1]).pdf

    def broken(task, data, **kw):  # type: ignore[no-untyped-def]
        from tests.ingestion.upload.fakes import in_process_runner

        if task.endswith("parse_financials_pdf"):
            from saakshya.ingestion.child.parent import ChildOutcome

            return ChildOutcome(result=None, error_code="E-ING-003", detail="x")
        return in_process_runner(task, data, **kw)

    rig = Rig([("DOC-F-001", pdf, DocType.FINANCIAL_STATEMENTS)], runner=broken)
    (profile,) = rig.run().documents
    assert (profile.parse_status, profile.error_code) == ("FAILED", "E-ING-003")
    assert rig.store.parsed == {}


def test_fin_07_statements_run_in_the_real_limited_child() -> None:
    from saakshya.ingestion.child.parent import run_in_child

    pdf = render_financial_statements(FINANCIALS[0][1]).pdf
    rig = Rig([("DOC-F-001", pdf, DocType.FINANCIAL_STATEMENTS)], runner=run_in_child)
    (profile,) = rig.run().documents
    assert (profile.parse_status, profile.error_code) == ("PARSED", None)
    assert len(rig.store.parsed) == 1


def test_fin_08_a_profit_that_does_not_add_up_is_kept_as_printed_and_the_document_is_partial() -> (
    None
):
    model = FINANCIALS[0][1]
    pdf = render_financial_statements(
        model, variant=Variant.TAMPERED, field="profit_after_tax_paise"
    ).pdf
    rig, report = run_one(pdf)
    (profile,) = report.documents
    assert profile.parse_status == "PARTIAL" and profile.error_code is None
    (written,) = rig.store.parsed.values()
    assert (
        written.profit_after_tax_paise == model.profit_after_tax_paise + 1_000_000
    )  # as printed, never repaired
    assert rig.store.done == {"DOC-F-001": "PARTIAL"}


def test_fin_09_a_statement_with_a_required_line_deleted_fails_closed_and_writes_nothing() -> None:
    pdf = render_financial_statements(
        FINANCIALS[0][1], variant=Variant.DELETED, field="revenue_from_operations_paise"
    ).pdf
    rig, report = run_one(pdf)
    (profile,) = report.documents
    assert profile.parse_status == "FAILED" and profile.error_code == "E-ING-010"
    assert rig.store.parsed == {} and rig.store.evidence == {}
