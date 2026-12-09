"""T-POL-70..: the shipped synthetic policy is valid and behaves as documented."""

from __future__ import annotations

from decimal import Decimal

import pytest

from saakshya.kernel.policy import PolicyBundle, blocking, evaluate, load_policy_from_text
from saakshya.kernel.policy.schema import Outcome, PolicyStage, RuleKind

pytestmark = pytest.mark.unit

GOOD_FACTS: dict[str, object] = {
    "DSCR": Decimal("1.6"),
    "RISK_GRADE_AVAILABLE": True,
    "GST_BANK_MISMATCH_MEDIUM_PLUS": False,
    "BOUNCE_COUNT": 0,
    "KYC_MATCH": True,
    "UDYAM_VALID": True,
    "SECTOR_CODE": "TEXTILES",
    "BUSINESS_AGE_MONTHS": 60,
    "BUREAU_SCORE": 740,
    "BUREAU_AGE_DAYS": 20,
    "CASH_DEPOSIT_SHARE": Decimal("0.10"),
    "INFLOW_CONCENTRATION": Decimal("0.20"),
    "FRAUD_CRITICAL_COUNT": 0,
}

PROPOSAL_OK: dict[str, object] = {
    "PROPOSED_AMOUNT": 500_000_000,
    "PROPOSED_TENURE_MONTHS": 60,
    "DSCR_PROFORMA": Decimal("1.25"),
}


def test_t_pol_70_shipped_policy_loads_and_is_synthetic(shipped: PolicyBundle) -> None:
    assert shipped.synthetic is True
    assert shipped.policy_id == "SYN-LENDING-POLICY"
    kinds = {r.kind for r in shipped.rules}
    assert kinds == {RuleKind.HARD, RuleKind.SOFT}
    assert len(shipped.rules) == 15  # 14 plus POL-FRD-001 (W2-SK-12)


def test_t_pol_71_every_hard_rule_fails_closed(shipped: PolicyBundle) -> None:
    for rule in shipped.rules:
        if rule.kind is RuleKind.HARD:
            assert rule.on_unknown == "FAIL", rule.rule_id
        assert rule.clause_ref and rule.rationale


def test_t_pol_72_shipped_hash_is_pinned_and_stable(
    shipped: PolicyBundle, shipped_text: str
) -> None:
    assert load_policy_from_text(shipped_text).policy_hash == shipped.policy_hash
    assert (
        load_policy_from_text(shipped_text + "\n# trailing comment\n").policy_hash
        == shipped.policy_hash
    )


def test_t_pol_73_clean_case_has_no_blockers(shipped: PolicyBundle) -> None:
    pre = evaluate(shipped, GOOD_FACTS, stage=PolicyStage.PRE_STRUCTURING)
    assert blocking(pre) == []
    assert all(r.outcome is Outcome.PASS for r in pre)
    proposal = evaluate(shipped, PROPOSAL_OK, stage=PolicyStage.PROPOSAL)
    assert blocking(proposal) == []


def test_t_pol_74_empty_facts_block_on_every_hard_rule(shipped: PolicyBundle) -> None:
    results = evaluate(shipped, {})
    blockers = {r.rule_id for r in blocking(results)}
    assert blockers == {r.rule_id for r in shipped.rules if r.kind is RuleKind.HARD}


@pytest.mark.parametrize(
    ("fact", "value", "rule_id"),
    [
        ("RISK_GRADE_AVAILABLE", False, "POL-RSK-001"),
        ("BOUNCE_COUNT", 4, "POL-BNC-001"),
        ("KYC_MATCH", False, "POL-KYC-001"),
        ("UDYAM_VALID", False, "POL-UDY-001"),
        ("SECTOR_CODE", "GAMBLING", "POL-SEC-001"),
        ("BUSINESS_AGE_MONTHS", 23, "POL-VIN-001"),
        ("FRAUD_CRITICAL_COUNT", 1, "POL-FRD-001"),
    ],
)
def test_t_pol_75_each_hard_limit_blocks_at_the_boundary(
    shipped: PolicyBundle, fact: str, value: object, rule_id: str
) -> None:
    facts = {**GOOD_FACTS, fact: value}
    pre = evaluate(shipped, facts, stage=PolicyStage.PRE_STRUCTURING)
    assert [r.rule_id for r in blocking(pre)] == [rule_id]


def test_t_pol_76_proposal_limits_block_one_paise_or_month_over(shipped: PolicyBundle) -> None:
    over_amount = {**PROPOSAL_OK, "PROPOSED_AMOUNT": 500_000_001}
    over_tenure = {**PROPOSAL_OK, "PROPOSED_TENURE_MONTHS": 61}
    assert [
        r.rule_id for r in blocking(evaluate(shipped, over_amount, stage=PolicyStage.PROPOSAL))
    ] == ["POL-AMT-001"]
    assert [
        r.rule_id for r in blocking(evaluate(shipped, over_tenure, stage=PolicyStage.PROPOSAL))
    ] == ["POL-TEN-001"]


def test_t_pol_77_dscr_is_judged_on_the_proforma_fact_at_proposal_stage(
    shipped: PolicyBundle,
) -> None:
    def blockers(facts: dict[str, object]) -> list[str]:
        return [r.rule_id for r in blocking(evaluate(shipped, facts, stage=PolicyStage.PROPOSAL))]

    assert blockers(PROPOSAL_OK) == []  # exactly 1.25 passes (inclusive)
    assert blockers({**PROPOSAL_OK, "DSCR_PROFORMA": Decimal("1.2499")}) == ["POL-DSCR-001"]
    # the bank-proxy DSCR can never satisfy the rule: it is a different fact code
    proxy_only = {**PROPOSAL_OK, "DSCR_BANK_PROXY": Decimal("9.9")}
    del proxy_only["DSCR_PROFORMA"]
    assert blockers(proxy_only) == ["POL-DSCR-001"]
    assert blockers({**PROPOSAL_OK, "DSCR_PROFORMA": None}) == ["POL-DSCR-001"]  # INCONCLUSIVE


def test_t_pol_77b_gst_bank_mismatch_soft_rule_uses_a_yes_no_fact(shipped: PolicyBundle) -> None:
    def verdict(flag: object) -> Outcome:
        facts = {**GOOD_FACTS, "GST_BANK_MISMATCH_MEDIUM_PLUS": flag}
        return next(r for r in evaluate(shipped, facts) if r.rule_id == "POL-REC-001").outcome

    assert verdict(False) is Outcome.PASS
    assert verdict(True) is Outcome.FAIL
    assert verdict(None) is Outcome.UNKNOWN  # GST missing: a warning, Challenger raises the rest
    assert not hasattr(shipped, "parameters")  # the tolerance is never restated in policy


def test_t_pol_78_soft_failures_do_not_block(shipped: PolicyBundle) -> None:
    facts = {**GOOD_FACTS, "BUREAU_SCORE": 300, "CASH_DEPOSIT_SHARE": Decimal("0.9")}
    results = evaluate(shipped, facts, stage=PolicyStage.PRE_STRUCTURING)
    assert blocking(results) == []
    assert {r.rule_id for r in results if r.outcome is Outcome.FAIL} == {
        "POL-BUR-001",
        "POL-CSH-001",
    }


def test_t_pol_79_pricing_and_structuring_present(shipped: PolicyBundle) -> None:
    assert list(shipped.pricing) == ["A", "B", "C", "D", "E"]
    assert shipped.structuring.max_scenarios == 3
    assert shipped.structuring.tenure_options_months == (12, 24, 36, 48, 60)
    assert shipped.structuring.min_ticket_paise % shipped.structuring.rounding_unit_paise == 0
