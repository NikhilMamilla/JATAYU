"""Round-trip and invalid-example tests for policy.py (CCR-002 item 3)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from saakshya.contracts.enums import RuleKind
from saakshya.contracts.policy import (
    PolicyBundle,
    PolicyPricing,
    PolicyResult,
    PolicyRule,
    PolicyStructuring,
)
from saakshya.contracts.risk import RiskGrade

pytestmark = pytest.mark.unit

_HASH = "e" * 64


def _rule(**overrides: object) -> PolicyRule:
    fields: dict[str, object] = {
        "rule_id": "POL-DSCR-001",
        "version": 1,
        "kind": RuleKind.HARD,
        "description": "DSCR must be >= 1.25",
        "fact_code": "DSCR_PROFORMA",
        "operator": "GTE",
        "threshold": "1.25",
        "stage": "PROPOSAL",
        "on_unknown": "FAIL",
        "severity_on_fail": "CRITICAL",
        "clause_ref": "POL-5.1",
        "rationale": "Cash flow must cover debt service with a margin.",
    }
    fields.update(overrides)
    return PolicyRule.model_validate(fields)


def test_policy_rule_round_trip() -> None:
    original = _rule()
    restored = PolicyRule.model_validate_json(original.model_dump_json())
    assert restored == original


def test_policy_rule_defaults_to_pre_structuring_stage() -> None:
    fields = {
        "rule_id": "POL-KYC-001",
        "version": 1,
        "kind": RuleKind.HARD,
        "description": "KYC must match",
        "fact_code": "KYC_MATCH",
        "operator": "IS_TRUE",
        "on_unknown": "FAIL",
        "severity_on_fail": "CRITICAL",
        "clause_ref": "POL-3.1",
        "rationale": "Identity must be confirmed.",
    }
    rule = PolicyRule.model_validate(fields)
    assert rule.stage == "PRE_STRUCTURING"


def test_policy_rule_rejects_bad_rule_id_pattern() -> None:
    with pytest.raises(ValidationError):
        _rule(rule_id="not valid")


def test_policy_rule_rejects_bad_clause_ref() -> None:
    with pytest.raises(ValidationError):
        _rule(clause_ref="NOT-A-CLAUSE")


def test_policy_rule_hard_with_on_unknown_warn_rejected() -> None:
    with pytest.raises(ValidationError, match="on_unknown"):
        _rule(kind=RuleKind.HARD, on_unknown="WARN")


def test_policy_rule_soft_with_on_unknown_warn_accepted() -> None:
    rule = _rule(kind=RuleKind.SOFT, on_unknown="WARN")
    assert rule.on_unknown == "WARN"


def test_policy_rule_rejects_float_threshold() -> None:
    with pytest.raises(ValidationError):
        _rule(threshold=1.25)


def test_policy_rule_accepts_tuple_threshold_for_not_in() -> None:
    rule = _rule(operator="NOT_IN", threshold=("ARMS", "CRYPTO"))
    assert rule.threshold == ("ARMS", "CRYPTO")


def test_policy_rule_rejects_bool_version() -> None:
    with pytest.raises(ValidationError):
        _rule(version=True)


def _result(**overrides: object) -> PolicyResult:
    fields: dict[str, object] = {
        "rule_id": "POL-DSCR-001",
        "outcome": "PASS",
        "kind": RuleKind.HARD,
        "value_shown": "1.41",
        "threshold_shown": "1.25",
        "reason_code": "PASS",
        "clause_ref": "POL-5.1",
        "stage": "PROPOSAL",
    }
    fields.update(overrides)
    return PolicyResult.model_validate(fields)


def test_policy_result_round_trip() -> None:
    original = _result()
    restored = PolicyResult.model_validate_json(original.model_dump_json())
    assert restored == original


def test_policy_result_rejects_unknown_outcome() -> None:
    with pytest.raises(ValidationError):
        _result(outcome="MAYBE")


def test_policy_result_has_no_observed_text_field() -> None:
    assert "observed_text" not in _result().model_dump()


def test_policy_result_rejects_unknown_reason_code() -> None:
    with pytest.raises(ValidationError):
        _result(reason_code="SOMETHING_ELSE")


def _pricing(**overrides: dict[RiskGrade, int]) -> PolicyPricing:
    rate_bps = {
        RiskGrade.A: 900,
        RiskGrade.B: 1100,
        RiskGrade.C: 1300,
        RiskGrade.D: 1600,
        RiskGrade.E: 2000,
    }
    rate_bps.update(overrides.get("rate_bps", {}))
    return PolicyPricing(rate_bps=rate_bps)


def test_policy_pricing_round_trip() -> None:
    original = _pricing()
    restored = PolicyPricing.model_validate_json(original.model_dump_json())
    assert restored == original
    assert original.rate_bps_for(RiskGrade.B) == 1100


def test_policy_pricing_requires_all_five_grades() -> None:
    with pytest.raises(ValidationError):
        PolicyPricing(rate_bps={RiskGrade.A: 900, RiskGrade.B: 1100})


def test_policy_pricing_rejects_bool_rate() -> None:
    with pytest.raises(ValidationError):
        _pricing(rate_bps={RiskGrade.A: True})


def test_policy_pricing_rejects_rate_out_of_range() -> None:
    with pytest.raises(ValidationError):
        _pricing(rate_bps={RiskGrade.A: 10001})


def _structuring(**overrides: object) -> PolicyStructuring:
    fields: dict[str, object] = {
        "min_ticket_paise": 10_000_00,
        "rounding_unit_paise": 1_000_00,
        "max_scenarios": 3,
        "tenure_options_months": (12, 24, 36),
    }
    fields.update(overrides)
    return PolicyStructuring.model_validate(fields)


def test_policy_structuring_round_trip() -> None:
    original = _structuring()
    restored = PolicyStructuring.model_validate_json(original.model_dump_json())
    assert restored == original


def test_policy_structuring_rejects_more_than_3_scenarios() -> None:
    with pytest.raises(ValidationError):
        _structuring(max_scenarios=4)


def test_policy_structuring_rejects_non_positive_tenure_option() -> None:
    with pytest.raises(ValidationError):
        _structuring(tenure_options_months=(12, 0))


def _bundle(**overrides: object) -> PolicyBundle:
    fields: dict[str, object] = {
        "policy_id": "SYN-LENDING-POLICY",
        "policy_hash": _HASH,
        "version": 1,
        "synthetic": True,
        "rules": (_rule(),),
        "pricing": _pricing(),
        "structuring": _structuring(),
    }
    fields.update(overrides)
    return PolicyBundle.model_validate(fields)


def test_policy_bundle_round_trip() -> None:
    original = _bundle()
    restored = PolicyBundle.model_validate_json(original.model_dump_json())
    assert restored == original


def test_policy_bundle_rejects_bad_hash() -> None:
    with pytest.raises(ValidationError):
        _bundle(policy_hash="not-a-hash")
