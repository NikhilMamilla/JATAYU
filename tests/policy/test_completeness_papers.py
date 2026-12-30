"""K5: every rule of the policy has a line in the table of papers on the Summary tab.

The screen says which paper would let a rule that could not be checked be checked
(web/src/pages/case/Completeness.tsx, RULE_PAPERS). A rule added to the policy without a line there would
show the fallback sentence. This test fails first, so a new rule cannot be left out. It does not check that the
paper named is the right one: that was taken from agents/policy/case_facts.py by reading it.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
POLICY = ROOT / "config" / "policy" / "lending_policy_v1.yaml"
TABLE = ROOT / "web" / "src" / "pages" / "case" / "Completeness.tsx"


def _policy_rule_ids() -> list[str]:
    data = yaml.safe_load(POLICY.read_text(encoding="utf-8"))
    return [r["id"] for r in data["rules"]]


def _table_rule_ids() -> list[str]:
    text = TABLE.read_text(encoding="utf-8")
    block = text.split("export const RULE_PAPERS", 1)[1].split("};", 1)[0]
    return re.findall(r'"(POL-[A-Z]+-\d+)":', block)


def test_the_policy_has_the_rules_the_test_expects() -> None:
    assert len(_policy_rule_ids()) == 15


def test_every_policy_rule_has_a_line_in_the_table_of_papers() -> None:
    missing = sorted(set(_policy_rule_ids()) - set(_table_rule_ids()))
    assert missing == [], f"rules with no line in RULE_PAPERS: {missing}"


def test_the_table_names_no_rule_the_policy_does_not_have() -> None:
    extra = sorted(set(_table_rule_ids()) - set(_policy_rule_ids()))
    assert extra == [], f"RULE_PAPERS lines for rules that do not exist: {extra}"
