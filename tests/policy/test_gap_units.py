"""K5: every rule of the shipped policy that has a numeric limit has a unit in the screen's table, so its failed
result can show how far it is from the limit. A new rule of that kind without a unit fails here, not in front of an
officer."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from tests.policy.policy_builders import SHIPPED_POLICY

from saakshya.kernel.policy import load_policy_from_text

pytestmark = pytest.mark.unit

WORDS = Path("web/src/lib/words.ts")
NUMERIC = {"LTE", "GTE", "LT", "GT"}
NO_GAP = {"EQ", "IS_TRUE", "IS_FALSE", "IN", "NOT_IN", "BETWEEN"}


def _units() -> dict[str, str]:
    text = WORDS.read_text(encoding="utf-8")
    block = re.search(r"const RULE_UNITS: Record<string, Unit> = \{(.*?)\};", text, re.S)
    assert block, "RULE_UNITS not found in web/src/lib/words.ts"
    return dict(re.findall(r'"(POL-[A-Z]+-\d+)":\s*"(\w+)"', block.group(1)))


def test_every_rule_with_a_numeric_limit_has_a_measurable_unit() -> None:
    bundle = load_policy_from_text(SHIPPED_POLICY.read_text(encoding="utf-8"))
    units = _units()
    numeric = [r for r in bundle.rules if r.operator.value in NUMERIC]
    assert len(numeric) >= 8, "the shipped policy has at least eight rules with a number to compare"
    for rule in numeric:
        assert units.get(rule.rule_id) in {"paise", "months", "days", "number", "share"}, (
            rule.rule_id
        )


def test_every_operator_is_known_to_the_gap_rule() -> None:
    bundle = load_policy_from_text(SHIPPED_POLICY.read_text(encoding="utf-8"))
    for rule in bundle.rules:
        assert rule.operator.value in NUMERIC | NO_GAP, (rule.rule_id, rule.operator)
