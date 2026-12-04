"""Scenario B's planted circular-trading cycle: present, labelled, and closes within 90 days
(CCR-003-004-decisions.md item 1). The single-account variant is explicitly not a pass."""

from __future__ import annotations

from datetime import date

from synthetic.scenarios import build_scenario_b


def test_cycle_closes_within_90_days() -> None:
    bundle, label = build_scenario_b(1, include_related_statements=True)
    assert label.expected_outcome == "BLOCKED"
    defect = label.planted_defects[0]
    assert defect.kind == "CIRCULAR_TRADING"
    assert len(defect.cycle_edges) == 3

    dates: list[date] = []
    for statement in bundle.bank_statements:
        for txn in statement.transactions:
            if txn.ev_id in defect.ev_ids:
                dates.append(txn.txn_date)
    assert len(dates) == 6
    assert (max(dates) - min(dates)).days <= 90


def test_cycle_amounts_match_each_leg() -> None:
    _, label = build_scenario_b(1, include_related_statements=True)
    defect = label.planted_defects[0]
    amounts = {edge.amount_paise for edge in defect.cycle_edges}
    assert amounts == {5_000_000}


def test_single_account_variant_is_not_assessable_not_a_pass() -> None:
    bundle, label = build_scenario_b(1, include_related_statements=False)
    assert label.expected_outcome == "MULTIHOP_NOT_ASSESSABLE"
    assert label.expected_outcome != "ELIGIBLE"
    assert len(bundle.bank_statements) == 1
