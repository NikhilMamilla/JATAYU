"""Generator 0.7.0: the applicant's sales credits name a buyer, with name variants. The label's
`credit_buyers` is the ground truth; a detector never produces it."""

from __future__ import annotations

from collections import defaultdict
from decimal import ROUND_CEILING, Decimal

import pytest
from synthetic.generator.payers import VARIANT_KINDS
from synthetic.labels import ScenarioLabel
from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c

from saakshya.contracts import Transaction
from saakshya.ingestion.normalize.party_key import party_key_v1

BUILDS = {"A": build_scenario_a, "B": build_scenario_b, "C": build_scenario_c}


def _applicant(name: str) -> tuple[dict[str, Transaction], ScenarioLabel]:
    bundle, label = BUILDS[name](1)
    return {t.ev_id: t for t in bundle.bank_statements[0].transactions}, label


@pytest.mark.parametrize("name", sorted(BUILDS))
def test_each_buyer_credit_prints_its_name_and_the_shared_party_key(name: str) -> None:
    rows, label = _applicant(name)
    assert label.credit_buyers
    for cb in label.credit_buyers:
        txn = rows[cb.ev_id]
        assert txn.direction == "CR" and cb.variant_kind in VARIANT_KINDS
        assert txn.counterparty_raw and txn.party_key == party_key_v1(txn.counterparty_raw)


def test_a_and_c_name_every_credit_and_b_names_only_the_buyers() -> None:
    for name in ("A", "C"):
        rows, label = _applicant(name)
        credits = {e for e, t in rows.items() if t.direction == "CR"}
        assert {cb.ev_id for cb in label.credit_buyers} == credits
    rows, label = _applicant("B")
    named = {cb.ev_id for cb in label.credit_buyers}
    cycle = [e for e in rows if "LEG3" in rows[e].narration]  # the cycle's credit is not a buyer
    assert len(label.credit_buyers) == 3 and not named & set(cycle)


def test_the_look_alike_buyers_are_two_buyers() -> None:
    _, label = _applicant("A")
    ids = {cb.buyer_id for cb in label.credit_buyers}
    assert {"BUYER-VELDORA-TEXTILES", "BUYER-VELDORA-TEXTURES"} <= ids


def test_true_top_share_of_a_and_c_is_in_the_agreed_band() -> None:
    for name in ("A", "C"):
        rows, label = _applicant(name)
        total = sum(t.amount_paise for t in rows.values() if t.direction == "CR")
        by: dict[str, int] = defaultdict(int)
        for cb in label.credit_buyers:
            by[cb.buyer_id] += rows[cb.ev_id].amount_paise
        share = (Decimal(max(by.values())) / Decimal(total)).quantize(
            Decimal("0.0001"), ROUND_CEILING
        )
        assert Decimal("0.35") <= share <= Decimal("0.45")
