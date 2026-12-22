"""T-CLW-01..: the service classifies every document from its visible text before it parses anything (W3-HK-03
wiring). A document that is not confidently the type the officer chose, or any type this service cannot read yet, fails
closed with E-ING-004 and nothing is parsed or written for it except its profile, its scan signals and its checkpoint."""

from __future__ import annotations

from pathlib import Path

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


def _l2_pdf(tmp_path: Path, seed: int = 0) -> bytes:
    """A statement in spike S4's layout L2 (unruled, landscape, one Dr/Cr column): it parses, but the classifier
    scores it under 80 as a bank statement."""
    from tests.ingestion.parsers.test_bank_profiles import BASE, LAYOUTS, S4

    path = tmp_path / "l2.pdf"
    S4.render(path, BASE[seed], LAYOUTS["L2"])
    return path.read_bytes()


def test_clw_08_a_bank_statement_in_layout_l2_is_ingested_although_it_scores_under_80(
    tmp_path: Path,
) -> None:
    from saakshya.ingestion.classify.rules import ACCEPT_SCORE, classify_text
    from saakshya.ingestion.scan.visible_text import visible_pages

    pdf = _l2_pdf(tmp_path)
    found = classify_text(visible_pages(pdf, max_pages=20))
    assert found.best is DocType.BANK_STATEMENT and found.confidence_pct < ACCEPT_SCORE
    rig = Rig([bank("DOC-L2-001", pdf)])
    (profile,) = rig.run().documents
    assert (profile.parse_status, profile.error_code) == ("PARSED", None)
    assert (
        profile.classified_by == "RULE"
        and profile.classifier_confidence_pct == found.confidence_pct
    )
    assert rig.store.statements  # the rows are written, so the parser's balance checks ran


def test_clw_09_the_low_score_rule_is_only_for_a_bank_statement_in_the_bank_slot(
    tmp_path: Path,
) -> None:
    """The same L2 file in any other slot fails closed: the officer must have said it is a bank statement."""
    rig = Rig([("DOC-L2-001", _l2_pdf(tmp_path), DocType.UDYAM)])
    (profile,) = rig.run().documents
    assert (profile.parse_status, profile.error_code) == ("FAILED", "E-ING-004")
    assert rig.store.statements == {}


def test_clw_10_a_bank_guess_still_has_to_pass_the_parsers_balance_checks() -> None:
    """A page that only carries the title is guessed as a bank statement at 40, goes to the parser and is refused."""
    rig = Rig([bank("DOC-A-TITLE", make_pdf(pages=1, text="Statement of Account"))])
    (profile,) = rig.run().documents
    assert (profile.parse_status, profile.error_code) == ("FAILED", "E-ING-004")
    assert profile.classifier_confidence_pct == 40
    assert rig.store.statements == {} and rig.store.evidence == {}


def test_clw_11_another_type_as_the_best_guess_in_the_bank_slot_is_refused_at_any_score() -> None:
    from synthetic.renderers.udyam import render_udyam

    rig = Rig([bank("DOC-A-UDY", render_udyam(BUNDLE.udyam_records[0]).pdf)])
    (profile,) = rig.run().documents
    assert (profile.parse_status, profile.error_code) == ("FAILED", "E-ING-004")
    assert rig.store.statements == {} and rig.store.parsed == {}


@pytest.mark.parametrize("guess", [DocType.UNKNOWN, DocType.KYC, DocType.GST_RETURN_3B])
def test_clw_12_a_statement_the_parser_could_read_is_still_refused_if_the_guess_is_not_a_bank_statement(
    monkeypatch: pytest.MonkeyPatch, guess: DocType
) -> None:
    """Pins the guess condition on a file the bank parser would accept: the classifier is made to guess `guess`."""
    from saakshya.ingestion import service as service_module
    from saakshya.ingestion.classify.rules import Classification

    def fake(_pages: object) -> Classification:
        return Classification(guess, None, 90, 90, {}, accepted=guess is not DocType.UNKNOWN)

    monkeypatch.setattr(service_module, "classify_text", fake)
    rig = Rig([bank("DOC-A-001", statement_pdf())])
    (profile,) = rig.run().documents
    assert (profile.parse_status, profile.error_code) == ("FAILED", "E-ING-004")
    assert rig.store.statements == {}
