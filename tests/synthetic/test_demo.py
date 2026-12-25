"""The live demo's data: the four sources of sales agree, and nothing the demo changes changes a decision."""

from __future__ import annotations

from pathlib import Path

import pytest
from synthetic.demo import PARTY_B, PARTY_C, demo_bundle, sample_pdfs
from synthetic.scenarios import build_scenario_a, build_scenario_b
from tests.orchestrator.conftest import seed_case_from_bundle

from saakshya.contracts.ids import parse_ev_id
from saakshya.orchestrator import main
from saakshya.store import db, lifecycle
from saakshya.store.clock import SystemClock
from saakshya.store.repos import (
    findings,
    objections,
    policy_results,
    proposals,
    risk_assessments,
)

pytestmark = pytest.mark.unit


def test_bank_gst_tax_return_and_financial_statements_say_the_same_sales() -> None:
    bundle = demo_bundle(build_scenario_a(1)[0], "Meruva Textiles")
    sales = bundle.financial_statements[0].revenue_from_operations_paise
    assert sales == 50_00_000_00
    assert bundle.itr_returns[0].gross_receipts_paise == sales
    assert bundle.gst_returns[0].taxable_outward_paise == sales
    received = sum(
        t.amount_paise for t in bundle.bank_statements[0].transactions if t.direction == "CR"
    )
    # The bank also receives the tax the customers pay, 18% on top of the sales.
    assert abs(received - sales * 118 / 100) < sales * 3 / 100


@pytest.mark.parametrize(
    ("build", "name"), [(build_scenario_a, "A One"), (build_scenario_b, "B One")]
)
def test_no_placeholder_name_or_planted_label_is_left(build, name: str) -> None:  # type: ignore[no-untyped-def]
    bundle = demo_bundle(build(1)[0], name)
    for records in (
        bundle.bank_statements,
        bundle.gst_returns,
        bundle.financial_statements,
        bundle.kyc_packs,
        bundle.udyam_records,
        bundle.bureau_reports,
        bundle.loan_applications,
    ):
        for record in records:
            assert "SYNTHETIC TRADERS" not in repr(record)
            assert "SYN-PARTY" not in repr(record) and "CYCLE" not in repr(record)
    assert not any("CYCLE" in (e.text_excerpt or "") for e in bundle.evidence)
    known = {e.ev_id for e in bundle.evidence}
    assert all(t.ev_id in known for s in bundle.bank_statements for t in s.transactions)


def _decisions(tmp_path: Path, build, demo: bool) -> tuple[object, ...]:  # type: ignore[no-untyped-def]
    clock = SystemClock()
    conn = db.connect_and_migrate(str(tmp_path / f"{demo}.db"))
    bundle = build(1)[0]
    if demo:
        bundle = demo_bundle(bundle, "Talari Traders")
    case_id = seed_case_from_bundle(conn, clock, bundle, case_id="CASE-DEMO-1")  # type: ignore[arg-type]
    lifecycle.start_run(conn, clock, case_id, request_id="req-demo")
    main.serve(conn, clock, main.prepare(), until_idle=True, worker_id="worker-demo")
    proposal = proposals.latest_proposal(conn, case_id, 1)
    risk = risk_assessments.get_risk_assessment(conn, case_id, 1)
    assert proposal is not None and risk is not None
    found = sorted((f.code, str(f.severity)) for f in findings.list_findings(conn, case_id, 1))
    rules = sorted(
        (r.rule_id, str(r.outcome)) for r in policy_results.list_policy_results(conn, case_id, 1)
    )
    raised = sorted(o.code for o in objections.list_objections(conn, case_id, 1))
    conn.close()
    return risk.grade, proposal.amount_paise, proposal.emi_paise, found, rules, raised


@pytest.mark.parametrize("build", [build_scenario_a, build_scenario_b])
def test_every_decision_is_the_one_the_scenario_gives(tmp_path: Path, build) -> None:  # type: ignore[no-untyped-def]
    assert _decisions(tmp_path, build, demo=True) == _decisions(tmp_path, build, demo=False)


def test_every_document_has_a_sample_and_the_circle_can_be_followed_in_it() -> None:
    import io

    import pdfplumber

    bundle = demo_bundle(build_scenario_b(1)[0], "Talari Traders")
    samples = sample_pdfs(bundle)
    assert set(samples) == {d.doc_id for d in bundle.documents}
    first = next(d.doc_id for d in bundle.documents if d.doc_type.value == "BANK_STATEMENT")
    with pdfplumber.open(io.BytesIO(samples[first])) as pdf:
        text = pdf.pages[0].extract_text()
    assert f"RTGS DR {PARTY_B}" in text and f"RTGS CR {PARTY_C}" in text
    assert text.count("2,50,000.00") == 2


def test_a_row_id_and_its_row_agree() -> None:
    bundle = demo_bundle(build_scenario_b(1)[0], "Talari Traders")
    rows = [e for e in bundle.evidence if e.kind == "T"]
    assert rows
    assert all(e.row == parse_ev_id(e.ev_id).row >= 1 for e in rows)
