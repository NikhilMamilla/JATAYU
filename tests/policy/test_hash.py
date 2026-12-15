"""T-POL-60..: the policy hash covers meaning, not formatting."""

from __future__ import annotations

import pytest
from tests.policy.policy_builders import TAIL, policy_text, rule_yaml

from saakshya.kernel.policy import PolicyBundle, load_policy_from_text, policy_hash

pytestmark = pytest.mark.unit
A = rule_yaml("POL-A-001", "DSCR", "GTE", '"1.25"')
B = rule_yaml("POL-B-001", "BOUNCE_COUNT", "LTE", "3")


def h(*rules: str, tail: str = TAIL) -> str:
    return load_policy_from_text(policy_text(*rules, tail=tail)).policy_hash


def test_t_pol_60_hash_is_stable_and_recomputable() -> None:
    bundle = load_policy_from_text(policy_text(A, B))
    assert bundle.policy_hash == h(A, B)
    assert policy_hash(bundle) == bundle.policy_hash


def test_t_pol_61_comments_whitespace_and_order_do_not_change_hash() -> None:
    base = h(A, B)
    commented = (
        "# a comment\n" + policy_text(A, B).replace("rules:", "rules:  # more", 1) + "\n\n# end\n"
    )
    assert load_policy_from_text(commented).policy_hash == base
    assert h(B, A) == base  # rule order in the file
    assert h(A.replace('"1.25"', '"1.250"'), B) == base  # same Decimal, different spelling


def test_t_pol_62_any_semantic_change_changes_hash() -> None:
    base = h(A, B)
    assert h(A.replace('"1.25"', '"1.26"'), B) != base  # threshold
    assert h(A, B.replace("LTE", "LT")) != base  # operator
    assert (
        h(A, B.replace("kind: HARD", "kind: SOFT").replace("on_unknown: FAIL", "on_unknown: WARN"))
        != base
    )
    assert h(A.replace("POL-1.1", "POL-1.2"), B) != base  # clause
    assert h(A, B, tail=TAIL.replace("A: 1100", "A: 1101")) != base  # pricing
    assert h(A, B, tail=TAIL.replace("max_scenarios: 3", "max_scenarios: 2")) != base
    assert h(A) != base  # rule removed


def test_t_pol_63_different_versions_differ() -> None:
    v2 = policy_text(A, B).replace("version: 1\nrules:", "version: 2\nrules:")
    assert load_policy_from_text(v2).policy_hash != h(A, B)


def test_t_pol_64_hash_excludes_itself() -> None:
    bundle = load_policy_from_text(policy_text(A))
    tampered = bundle.model_copy(update={"policy_hash": "f" * 64})
    assert policy_hash(tampered) == bundle.policy_hash


def test_t_pol_63_changing_one_shipped_sector_entry_changes_the_hash(
    shipped_text: str, shipped: PolicyBundle
) -> None:
    changed = shipped_text.replace('"10": MANUFACTURING', '"10": MINING')
    assert changed != shipped_text
    assert load_policy_from_text(changed).policy_hash != shipped.policy_hash
