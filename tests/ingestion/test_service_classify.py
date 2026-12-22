"""T-CLW-01..: the service classifies every document from its visible text before it parses anything (W3-HK-03
wiring). A document that is not confidently the type the officer chose, or any type this service cannot read yet, fails
closed with E-ING-004 and nothing is parsed or written for it except its profile, its scan signals and its checkpoint."""

from __future__ import annotations

import pytest
from synthetic.renderers.bank_statement import Variant, render_bank_statement
from synthetic.renderers.gst_return import render_gst_return
from synthetic.renderers.kyc_pack import render_kyc_pack
from synthetic.scenarios import build_scenario_a, build_scenario_c
from tests.ingestion.conftest import make_pdf
from tests.ingestion.test_service import Rig, bank, statement_pdf

from saakshya.contracts.enums import DocType

pytestmark = pytest.mark.unit

BUNDLE = build_scenario_a(1)[0]
HIDDEN_WORDS = "Credit Information Report Commercial Credit Report Score DPD Account Summary"


def test_clw_01_a_classified_statement_records_the_rule_and_its_score() -> None:
    rig = Rig([bank("DOC-A-001", statement_pdf())])
    (profile,) = rig.run().documents
    assert profile.parse_status == "PARSED"
    assert profile.classified_by == "RULE" and 80 <= profile.classifier_confidence_pct <= 100


def test_clw_02_another_type_in_the_bank_slot_is_refused_and_never_parsed_as_a_statement() -> None:
    kyc = render_kyc_pack(BUNDLE.kyc_packs[0]).pdf
    rig = Rig([bank("DOC-A-KYC", kyc)])
    report = rig.run()
    (profile,) = report.documents
    assert (profile.parse_status, profile.error_code) == ("FAILED", "E-ING-004")
    assert profile.classified_by == "RULE" and profile.classifier_confidence_pct >= 80
    assert rig.store.statements == {} and rig.store.evidence == {}
    assert rig.store.done == {"DOC-A-KYC": "FAILED"}
    assert [(i.code, i.params["stage"], i.params["error_code"]) for i in report.quality] == [
        ("EXTRACTION_FAILED", "TEXT", "E-ING-004")
    ]


def test_clw_03_a_document_with_no_cue_fails_closed_with_no_confidence() -> None:
    rig = Rig([bank("DOC-A-BLANK", make_pdf(pages=2))])
    (profile,) = rig.run().documents
    assert (profile.parse_status, profile.error_code) == ("FAILED", "E-ING-004")
    assert profile.classifier_confidence_pct == 0
    assert rig.store.statements == {}


def test_clw_04_hidden_words_do_not_change_the_class_and_the_signal_is_still_raised() -> None:
    statement = build_scenario_c(1)[0].bank_statements[0]
    pdf = render_bank_statement(statement, Variant.HIDDEN_TEXT, hidden_text=HIDDEN_WORDS).pdf
    rig = Rig([bank("DOC-C-001", pdf)], contexts=None)
    report = rig.run()
    (profile,) = report.documents
    assert profile.parse_status in {"PARSED", "PARTIAL"} and profile.classified_by == "RULE"
    assert report.signals  # the scanner still reports the hidden text


def test_clw_05_a_refused_document_still_gets_its_scan_signals() -> None:
    statement = build_scenario_c(1)[0].bank_statements[0]
    pdf = render_bank_statement(statement, Variant.HIDDEN_TEXT, hidden_text=HIDDEN_WORDS).pdf
    rig = Rig([("DOC-C-GST", pdf, DocType.GST_RETURN_3B)])
    report = rig.run()
    (profile,) = report.documents
    assert (profile.parse_status, profile.error_code) == ("FAILED", "E-ING-004")
    assert report.signals and rig.store.signals


def test_clw_06_a_type_with_no_parser_yet_fails_closed_after_it_is_classified() -> None:
    gst = render_gst_return(BUNDLE.gst_returns[0]).pdf
    rig = Rig([("DOC-A-GST", gst, DocType.GST_RETURN_3B)])
    (profile,) = rig.run().documents
    assert (profile.parse_status, profile.error_code) == ("FAILED", "E-ING-004")
    assert profile.classified_by == "RULE" and profile.classifier_confidence_pct >= 80


def test_clw_07_the_overlap_refusal_still_applies_to_a_classified_statement() -> None:
    rig = Rig([bank("DOC-A-001", statement_pdf()), bank("DOC-A-002", statement_pdf())])
    results = [(p.doc_id, p.parse_status, p.error_code) for p in rig.run().documents]
    assert results == [("DOC-A-001", "PARSED", None), ("DOC-A-002", "FAILED", "E-ING-012")]
