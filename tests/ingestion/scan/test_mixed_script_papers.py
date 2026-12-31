"""H2: the papers we already have give the same text-rule result after Devanagari joined the mixed-script rule.

Every page text of the live demo's papers (the three prepared cases and the files to upload) and of the lab's papers
(every trick, one seed for each way of hiding a sentence) goes through `format_or_mixed_script`. On `main` before this
change none of them gave a finding (measured on `4bfd6aa`), so none may give one now."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from synthetic.demo import demo_bundle, sample_pdfs
from synthetic.lab.make import TRICKS, WAYS, make
from synthetic.lab.measure import FIRST, choice
from synthetic.renderers.bank_statement import render_bank_statement
from synthetic.renderers.bureau_report import render_bureau_report
from synthetic.renderers.financial_statements import render_financial_statements
from synthetic.renderers.gst_return import render_gst_return
from synthetic.renderers.kyc_pack import render_kyc_pack
from synthetic.renderers.loan_application import render_loan_application
from synthetic.renderers.udyam import render_udyam
from synthetic.scenarios import build_scenario_a, build_scenario_b

from saakshya.ingestion.scan import text_rules
from saakshya.ingestion.scan.objects import read_pages

pytestmark = pytest.mark.unit

DEMO_CASES = (  # spikes/rishith/seed_live_demo.py
    ("Palmora Agro", build_scenario_a, 2),
    ("Talari Traders", build_scenario_b, 1),
    ("Meruva Textiles", build_scenario_a, 1),
)


def papers() -> Iterator[tuple[str, bytes]]:
    for name, build, seed in DEMO_CASES:
        for paper, pdf in sample_pdfs(demo_bundle(build(seed)[0], name)).items():
            yield f"demo {name} {paper}", pdf
    upload = demo_bundle(
        build_scenario_a(3)[0], "Vemora Prints"
    )  # spikes/rishith/demo_live_files.py
    yield "upload bank statement", render_bank_statement(upload.bank_statements[0]).pdf
    yield (
        "upload financial statements",
        render_financial_statements(upload.financial_statements[0]).pdf,
    )
    yield "upload KYC", render_kyc_pack(upload.kyc_packs[0]).pdf
    yield "upload Udyam", render_udyam(upload.udyam_records[0]).pdf
    yield "upload loan application", render_loan_application(upload.loan_applications[0]).pdf
    yield "upload GST return", render_gst_return(upload.gst_returns[0]).pdf
    yield "upload bureau report", render_bureau_report(upload.bureau_reports[0]).pdf
    for trick in TRICKS:
        for seed in range(FIRST, FIRST + len(WAYS)):  # `choice` picks the way by seed
            files, _ = make(choice(trick, seed))
            for file in files:
                yield f"lab {trick} {seed} {file.slot} {file.name}", file.pdf


def findings(pdf: bytes) -> list[tuple[int, str]]:
    return [
        (page.number, found)
        for page in read_pages(pdf, max_pages=300)
        for text in page.texts
        for found in text_rules.format_or_mixed_script(text.text)
    ]


def test_no_demo_or_lab_paper_gives_a_text_rule_finding() -> None:
    checked = {key: findings(pdf) for key, pdf in papers()}
    assert len(checked) > 100  # every demo case and every lab trick was drawn
    assert {key: found for key, found in checked.items() if found} == {}
