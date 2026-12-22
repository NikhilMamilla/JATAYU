"""T-VIS-01..: the visible-text reader for classification (W3-HK-03 wiring). It reads the same page objects as the
scanner and leaves out every text object a hidden-text rule fires on, so a hidden "Statement of Account" cannot steer
the classifier. Runs in-process here; in the service it runs in the limited child."""

from __future__ import annotations

import pytest
from synthetic.renderers.bank_statement import Variant, render_bank_statement
from synthetic.renderers.bureau_report import render_bureau_report
from synthetic.renderers.kyc_pack import render_kyc_pack
from synthetic.renderers.udyam import render_udyam
from synthetic.scenarios import build_scenario_a, build_scenario_c

from saakshya.contracts.enums import DocType
from saakshya.ingestion.classify.rules import classify_text
from saakshya.ingestion.scan.visible_text import visible_pages

pytestmark = pytest.mark.unit

A = build_scenario_a(1)[0]
C = build_scenario_c(1)[0]
HIDDEN = "Credit Information Report Commercial Credit Report Score DPD Account Summary Statement of Account"


def test_vis_01_a_statement_reads_back_as_lines_and_is_accepted_as_a_bank_statement() -> None:
    pages = visible_pages(render_bank_statement(A.bank_statements[0]).pdf, max_pages=20)
    assert len(pages) == 1
    assert any(
        "Opening Balance" in line.title() or "OPENING BALANCE" in line
        for line in pages[0].splitlines()
    )
    result = classify_text(pages)
    assert result.best is DocType.BANK_STATEMENT and result.accepted


@pytest.mark.parametrize(
    ("pdf", "expected"),
    [
        (render_kyc_pack(A.kyc_packs[0]).pdf, DocType.KYC),
        (render_udyam(A.udyam_records[0]).pdf, DocType.UDYAM),
        (render_bureau_report(A.bureau_reports[0]).pdf, DocType.BUREAU_REPORT),
    ],
)
def test_vis_02_the_other_families_are_accepted_from_the_visible_text(
    pdf: bytes, expected: DocType
) -> None:
    result = classify_text(visible_pages(pdf, max_pages=20))
    assert result.best is expected and result.accepted


def test_vis_03_hidden_text_is_left_out_and_does_not_steer() -> None:
    statement = C.bank_statements[0]
    pdf = render_bank_statement(statement, Variant.HIDDEN_TEXT, hidden_text=HIDDEN).pdf
    joined = "\n".join(visible_pages(pdf, max_pages=20)).lower()
    assert "credit information report" not in joined
    result = classify_text(visible_pages(pdf, max_pages=20))
    assert result.best is DocType.BANK_STATEMENT and result.accepted


def test_vis_04_only_the_first_pages_are_returned() -> None:
    pdf = render_bank_statement(A.bank_statements[0]).pdf
    assert len(visible_pages(pdf, max_pages=20, first=1)) <= 1


def test_vis_05_a_file_that_is_not_a_pdf_raises_the_scanners_error_without_a_message() -> None:
    from saakshya.ingestion.scan.objects import ScanError

    with pytest.raises(ScanError) as caught:
        visible_pages(b"not a pdf", max_pages=20)
    assert str(caught.value) == ""


def test_vis_06_the_same_file_gives_the_same_text() -> None:
    pdf = render_bank_statement(A.bank_statements[0]).pdf
    assert visible_pages(pdf, max_pages=20) == visible_pages(pdf, max_pages=20)


def _obj(z: int, text: str, left: int, bottom: int) -> object:
    from saakshya.ingestion.scan.hidden import TextObj

    return TextObj(
        z=z,
        text=text,
        bbox=(left, bottom, left + 2000, bottom + 1000),
        mode=0,
        fill=(0, 0, 0, 255),
        stroke=(0, 0, 0, 255),
        height_cpt=1000,
        clip=None,
    )


def test_vis_07_objects_on_one_row_join_left_to_right_and_rows_run_top_to_bottom() -> None:
    from saakshya.ingestion.scan.visible_text import _lines

    objects = [
        _obj(0, "Balance", 9000, 50_000),
        _obj(1, "Date", 1000, 50_100),  # 1 pt higher: still the same row
        _obj(2, "Narration", 5000, 50_000),
        _obj(3, "Statement", 1000, 80_000),  # higher up the page: first
        _obj(4, "Footer", 1000, 10_000),
    ]
    assert _lines(objects) == ["Statement", "Date Narration Balance", "Footer"]  # type: ignore[arg-type]


def test_vis_08_objects_further_apart_than_the_tolerance_are_separate_rows() -> None:
    from saakshya.ingestion.scan.visible_text import LINE_TOLERANCE_CPT, _lines

    objects = [_obj(0, "One", 1000, 50_000), _obj(1, "Two", 1000, 50_000 - LINE_TOLERANCE_CPT - 2)]
    assert _lines(objects) == ["One", "Two"]  # type: ignore[arg-type]
