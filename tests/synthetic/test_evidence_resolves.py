"""Every evidence id any generated object cites resolves to a real `Evidence` row in the same
case (W1-08 acceptance criterion)."""

from __future__ import annotations

from synthetic.generator.bundle import CaseBundle
from synthetic.labels import ScenarioLabel


def test_every_cited_ev_id_resolves(built_case: tuple[CaseBundle, ScenarioLabel]) -> None:
    bundle, _ = built_case
    cited = bundle.all_cited_ev_ids()
    available = bundle.all_evidence_ids()
    assert cited <= available, f"cited but missing: {cited - available}"


def test_every_label_ev_id_resolves(built_case: tuple[CaseBundle, ScenarioLabel]) -> None:
    bundle, label = built_case
    available = bundle.all_evidence_ids()
    label_ev_ids: set[str] = set()
    for defect in label.planted_defects:
        label_ev_ids.update(defect.ev_ids)
        for edge in defect.cycle_edges:
            label_ev_ids.add(edge.debit_ev_id)
            label_ev_ids.add(edge.credit_ev_id)
    for finding in label.expected_findings:
        label_ev_ids.update(finding.ev_ids)
    assert label_ev_ids <= available, f"label cites missing ev_ids: {label_ev_ids - available}"


def test_b_gst_bank_mismatch_ids_resolve_to_the_return_and_a_credits() -> None:
    from synthetic.scenarios import build_scenario_b

    bundle, label = build_scenario_b(1)
    (finding,) = [f for f in label.expected_findings if f.code == "GST_BANK_MISMATCH"]
    kinds = {e.ev_id: e.doc_id for e in bundle.evidence}
    assert set(finding.ev_ids) <= set(kinds)
    assert {kinds[e].rsplit("-DOC-", 1)[1] for e in finding.ev_ids} == {"GST", "BANK-A"}
