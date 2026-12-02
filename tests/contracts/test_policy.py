"""Round-trip and invalid-example tests for policy.py."""

from __future__ import annotations

import pytest

from saakshya.contracts.enums import RuleKind
from saakshya.contracts.policy import PolicyBundle, PolicyResult, PolicyRule

pytestmark = pytest.mark.unit

_HASH = "e" * 64


def test_policy_rule_round_trip() -> None:
    original = PolicyRule(
        rule_id="DSCR_MIN",
        version=1,
        kind=RuleKind.HARD,
        description="DSCR must be >= 1.25",
        params={"min_dscr": "1.25"},
    )
    restored = PolicyRule.model_validate_json(original.model_dump_json())
    assert restored == original


def test_policy_result_round_trip() -> None:
    original = PolicyResult(
        rule_id="DSCR_MIN",
        outcome="PASS",
        kind=RuleKind.HARD,
        value_shown="1.41",
        threshold_shown="1.25",
    )
    restored = PolicyResult.model_validate_json(original.model_dump_json())
    assert restored == original


def test_policy_result_rejects_unknown_outcome() -> None:
    with pytest.raises(ValueError):
        PolicyResult(
            rule_id="DSCR_MIN",
            outcome="MAYBE",
            kind=RuleKind.HARD,
            value_shown="1.41",
            threshold_shown="1.25",
        )


def test_policy_result_has_no_observed_text_field() -> None:
    result = PolicyResult(
        rule_id="DSCR_MIN",
        outcome="PASS",
        kind=RuleKind.HARD,
        value_shown="1.41",
        threshold_shown="1.25",
    )
    assert "observed_text" not in result.model_dump()


def test_policy_bundle_round_trip() -> None:
    rule = PolicyRule(rule_id="DSCR_MIN", version=1, kind=RuleKind.HARD, description="x")
    original = PolicyBundle(policy_hash=_HASH, version=1, rules=(rule,))
    restored = PolicyBundle.model_validate_json(original.model_dump_json())
    assert restored == original


def test_policy_bundle_rejects_bad_hash() -> None:
    with pytest.raises(ValueError):
        PolicyBundle(policy_hash="not-a-hash", version=1, rules=())
