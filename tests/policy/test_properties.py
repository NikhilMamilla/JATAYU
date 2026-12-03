"""T-POL-80..: property tests (hypothesis) and the no-float guard."""

from __future__ import annotations

import ast
from decimal import Decimal
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from tests.policy.policy_builders import SHIPPED_POLICY, policy_text, rule_yaml

from saakshya.kernel.policy import blocking, evaluate, load_policy_from_text
from saakshya.kernel.policy.facts import FACT_REGISTRY
from saakshya.kernel.policy.schema import Outcome

pytestmark = pytest.mark.unit
SHIPPED = load_policy_from_text(SHIPPED_POLICY.read_text(encoding="utf-8"))

anything = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(min_value=-(10**30), max_value=10**30),
    st.floats(allow_nan=True, allow_infinity=True),
    st.decimals(allow_nan=True, allow_infinity=True),
    st.text(max_size=20),
    st.lists(st.integers(), max_size=3),
    st.binary(max_size=5),
    st.just(object()),
)


@settings(max_examples=300, deadline=None)
@given(st.dictionaries(st.sampled_from([*sorted(FACT_REGISTRY), "JUNK"]), anything, max_size=15))
def test_t_pol_80_evaluate_never_raises_and_unknown_is_never_pass(facts: dict[str, object]) -> None:
    results = evaluate(SHIPPED, facts)
    assert len(results) == len(SHIPPED.rules)
    for r in results:
        if r.reason_code.value.startswith("UNKNOWN"):
            assert r.outcome is not Outcome.PASS
    # a missing/None fact can never produce a PASS
    for r in results:
        rule = next(x for x in SHIPPED.rules if x.rule_id == r.rule_id)
        if facts.get(rule.fact_code) is None:
            assert r.outcome is not Outcome.PASS


@settings(max_examples=200, deadline=None)
@given(st.integers(0, 10**12), st.integers(0, 10**12), st.integers(0, 10**12))
def test_t_pol_81_raising_a_hard_limit_never_turns_pass_into_fail(
    limit: int, bump: int, value: int
) -> None:
    low = load_policy_from_text(
        policy_text(rule_yaml("POL-A-001", "PROPOSED_AMOUNT", "LTE", str(limit)))
    )
    high = load_policy_from_text(
        policy_text(rule_yaml("POL-A-001", "PROPOSED_AMOUNT", "LTE", str(limit + bump)))
    )
    facts = {"PROPOSED_AMOUNT": value}
    low_blocked = bool(blocking(evaluate(low, facts)))
    high_blocked = bool(blocking(evaluate(high, facts)))
    assert not (high_blocked and not low_blocked)  # looser limit never blocks more


@settings(max_examples=200, deadline=None)
@given(st.integers(0, 10**9), st.integers(0, 10**9))
def test_t_pol_82_comparison_matches_python_for_integers(limit: int, value: int) -> None:
    bundle = load_policy_from_text(
        policy_text(rule_yaml("POL-A-001", "PROPOSED_AMOUNT", "LTE", str(limit)))
    )
    (result,) = evaluate(bundle, {"PROPOSED_AMOUNT": value})
    assert (result.outcome is Outcome.PASS) == (value <= limit)


@settings(max_examples=200, deadline=None)
@given(st.decimals(min_value=Decimal("0"), max_value=Decimal("10"), places=4))
def test_t_pol_83_decimal_ratio_compared_exactly(value: Decimal) -> None:
    bundle = load_policy_from_text(policy_text(rule_yaml("POL-A-001", "DSCR", "GTE", '"1.25"')))
    (result,) = evaluate(bundle, {"DSCR": value})
    assert (result.outcome is Outcome.PASS) == (value >= Decimal("1.25"))


@settings(max_examples=100, deadline=None)
@given(st.dictionaries(st.sampled_from(sorted(FACT_REGISTRY)), anything, max_size=10))
def test_t_pol_84_evaluate_is_deterministic(facts: dict[str, object]) -> None:
    assert evaluate(SHIPPED, facts) == evaluate(SHIPPED, facts)


def test_t_pol_85_float_fact_never_reaches_a_comparison() -> None:
    bundle = load_policy_from_text(policy_text(rule_yaml("POL-A-001", "DSCR", "GTE", '"1.25"')))
    (result,) = evaluate(bundle, {"DSCR": 1.5})
    assert result.outcome is Outcome.UNKNOWN
    assert result.reason_code.value == "UNKNOWN_TYPE"


def test_t_pol_86_no_float_in_kernel_policy_source() -> None:
    """The word `float` and float literals appear nowhere in kernel/policy (same rule as CI)."""
    root = Path(__file__).resolve().parents[2] / "src" / "saakshya" / "kernel" / "policy"
    for path in root.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            assert not (isinstance(node, ast.Name) and node.id == "float"), path
            assert not (isinstance(node, ast.Constant) and isinstance(node.value, float)), path
