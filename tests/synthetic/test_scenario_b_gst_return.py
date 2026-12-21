"""W2-SW-13: scenario B as generated carries one quarterly GSTR-3B for its statement quarter, so
the Fraud re-check loop fires on B with no hand-added return (the loop itself: T-FRA-51).

Written exception to "do not edit the generator" (board W2-SW-13, Nikhil, 7 Dec 2026): a new
document and its evidence rows only; nothing of B's statements moves; B-single, A and C unchanged.

Hand values: taxable 20,000,000 + CGST 1,800,000 + SGST 1,800,000 = invoice value 23,600,000
paise. A's credits on B are 29,002,022 (the cycle's 5,000,000 included): 1863 bp above GST, OUTSIDE
the 1000 bp tolerance; without the cycle's credit 24,002,022, 167 bp, within.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from synthetic.generator.version import GENERATOR_VERSION
from synthetic.labels import ScenarioLabel
from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c

from saakshya.contracts.enums import DocType
from saakshya.contracts.ids import parse_ev_id

LABEL_B = Path(__file__).resolve().parents[2] / "synthetic" / "labels" / "B_circular_1.json"
GST_DOC = "SYN-CASE-B_circular-0001-DOC-GST"
APPLICANT_DOCS = [
    f"SYN-CASE-B_circular-0001-DOC-{x}" for x in ("ITR", "FS", "KYC", "UDYAM", "BUREAU", "LOANAPP")
]
BANK_DOCS = [f"SYN-CASE-B_circular-0001-DOC-BANK-{x}" for x in "ABC"]


def test_b_has_one_filed_quarterly_return_for_its_statement_quarter() -> None:
    bundle, _ = build_scenario_b(1)
    (gst,) = bundle.gst_returns
    applicant = bundle.bank_statements[0]
    assert (gst.period.kind, gst.period.label) == ("QUARTER", "FY2025-26-Q1")
    assert (gst.period.start, gst.period.end) == (date(2025, 4, 1), date(2025, 6, 30))
    assert (gst.period.start, gst.period.end) == (applicant.period_start, applicant.period_end)
    assert (gst.form, gst.filing_frequency, gst.filing_status) == ("GSTR3B", "QUARTERLY", "FILED")
    assert (gst.taxable_outward_paise, gst.igst_paise, gst.cgst_paise, gst.sgst_paise) == (
        20_000_000,
        0,
        1_800_000,
        1_800_000,
    )
    credits = sum(t.amount_paise for t in applicant.transactions if t.direction == "CR")
    assert credits == 29_002_022  # 1863 bp above the 23,600,000 invoice value
    # its own document, last in the bundle, and every field cites an F row of that document
    # 0.6.0 (3c): the applicant's own documents follow the return; the first four are as before
    assert [d.doc_id for d in bundle.documents] == [*BANK_DOCS, GST_DOC, *APPLICANT_DOCS]
    doc = bundle.documents[len(BANK_DOCS)]
    assert doc.doc_type is DocType.GST_RETURN_3B
    rows = {e.ev_id: e for e in bundle.evidence}
    assert sorted(gst.field_ev_ids) == [
        "cgst_paise",
        "igst_paise",
        "sgst_paise",
        "taxable_outward_paise",
    ]
    for ev_id in gst.field_ev_ids.values():
        assert rows[ev_id].doc_id == doc.doc_id and parse_ev_id(ev_id).kind == "F"


def test_nothing_of_bs_statements_moved() -> None:
    bundle, label = build_scenario_b(1)
    committed = ScenarioLabel.model_validate_json(LABEL_B.read_text(encoding="utf-8"))
    # the committed label (generator 0.2.0) still names the same cycle rows, ids and amounts
    assert label.planted_defects == committed.planted_defects
    assert label.expected_findings == committed.expected_findings
    assert label.expected_outcome == committed.expected_outcome == "BLOCKED"
    # every evidence row is a statement's, the return's, or one of the applicant's own documents (0.6.0)
    assert {e.doc_id for e in bundle.evidence} == {*BANK_DOCS, GST_DOC, *APPLICANT_DOCS}


def test_b_single_a_and_c_get_no_new_return() -> None:
    single, label = build_scenario_b(1, include_related_statements=False)
    assert single.gst_returns == [] and label.expected_outcome == "MULTIHOP_NOT_ASSESSABLE"
    for build in (build_scenario_a, build_scenario_c):
        (gst,) = build(1)[0].gst_returns  # their one FY return, as before
        assert gst.period.kind == "FY"


def test_generator_version_is_bumped() -> None:
    # 0.5.0 (8 Dec 2026): the bureau report date of scenarios A and C moved to 2026-11-20 so that
    # POL-BUR-002 passes at the demo dates. B's quarterly GST return is unchanged since 0.4.0.
    # 0.6.0 (15 Dec 2026): the Udyam record of A and C carries a NIC 2008 code; B's output is unchanged.
    # 0.6.1 (15 Dec 2026): B's label also expects GST_BANK_MISMATCH, HIGH; no row, amount or id moves.
    # 0.7.0 (16 Dec 2026): the applicant's sales credits name a payer; no evidence id of B moves.
    assert GENERATOR_VERSION == "0.7.0"
    assert build_scenario_b(1)[0].generator_version == GENERATOR_VERSION


def test_b_label_expects_gst_bank_mismatch_high() -> None:
    bundle, label = build_scenario_b(1)
    (finding,) = [f for f in label.expected_findings if f.code == "GST_BANK_MISMATCH"]
    assert finding.min_severity == "HIGH"
    (gst,) = bundle.gst_returns
    stmt_a = bundle.bank_statements[0]  # applicant A's statement is added first
    credits = [t for t in stmt_a.transactions if t.direction == "CR"]
    # the ids are the return's four fields and A's credits, from the plant and not from a finding
    assert set(finding.ev_ids) == {*gst.field_ev_ids.values(), *(t.ev_id for t in credits)}
    invoice_value = 23_600_000  # taxable 20,000,000 + CGST 1,800,000 + SGST 1,800,000
    bank = sum(t.amount_paise for t in credits)
    diff_bp = (
        (bank - invoice_value) * 10_000 // bank
    )  # measured on the larger side, as the rule does
    assert bank == 29_002_022 and 1860 <= diff_bp <= 1865  # outside the 1000 bp tolerance, MEDIUM
    # the cycle's own credit sits on those credits, which makes it HIGH
    assert any(e in finding.ev_ids for e in label.planted_defects[0].ev_ids)
    single = build_scenario_b(1, include_related_statements=False)[1]
    assert not [f for f in single.expected_findings if f.code == "GST_BANK_MISMATCH"]
