"""K2: every policy rule, tested at its edges, with the cases made from the loaded policy.

For each rule of the shipped policy the cases are: just below the limit, exactly at it, just above it, the
fact missing, and a fact of the wrong type. Ratios use `Decimal`, so 1.2499999 is below 1.25 and a value that
is a hair under it (a millionth of a millionth) is still below: nothing is rounded.

The expected result of every case is worked out here by `expected()`, which is written separately from the
engine (plain comparisons, no import of the engine's own code). A rule whose operator or fact type is not
known to this file fails the test, so a new rule cannot be added without cases. The same cases make the
table in `docs/results/policy_boundaries.md`, and a test checks that the file is up to date.

To write the table again: `python -m tests.policy.test_boundaries` (inside Docker)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, localcontext
from pathlib import Path
from typing import Any, Final

import pytest
from tests.policy.policy_builders import SHIPPED_POLICY

from saakshya.kernel.policy import PolicyBundle, blocking, evaluate, load_policy_from_text
from saakshya.kernel.policy.engine import evaluate_rule
from saakshya.kernel.policy.facts import FACT_REGISTRY, FactType
from saakshya.kernel.policy.schema import (
    OnUnknown,
    Operator,
    Outcome,
    PolicyRule,
    PolicyStage,
    ReasonCode,
    RuleKind,
)

pytestmark = pytest.mark.unit

TABLE_PATH: Final = Path(__file__).parents[2] / "docs" / "results" / "policy_boundaries.md"
HAIR: Final = Decimal("1E-30")
"""Far below what any rounding to 7 places would see."""
STEP: Final = {FactType.RATIO: Decimal("0.0000001")}
NUMERIC: Final = {FactType.PAISE, FactType.COUNT, FactType.DAYS, FactType.BP, FactType.RATIO}
NON_NEGATIVE: Final = {FactType.COUNT, FactType.DAYS}
ORDERING: Final = {Operator.LTE, Operator.GTE, Operator.LT, Operator.GT, Operator.EQ}


@dataclass(frozen=True)
class Case:
    label: str
    value: Any
    outcome: Outcome
    reason: ReasonCode


def _holds(op: Operator, value: Any, threshold: Any) -> bool:
    """The meaning of each operator, written out plainly. LTE and GTE pass at the limit itself."""
    if op is Operator.IS_TRUE:
        return value is True
    if op is Operator.IS_FALSE:
        return value is False
    if op is Operator.IN:
        return value in threshold
    if op is Operator.NOT_IN:
        return value not in threshold
    if op is Operator.BETWEEN:
        return bool(threshold[0] <= value <= threshold[1])
    if op is Operator.LTE:
        return bool(value <= threshold)
    if op is Operator.GTE:
        return bool(value >= threshold)
    if op is Operator.LT:
        return bool(value < threshold)
    if op is Operator.GT:
        return bool(value > threshold)
    return bool(value == threshold)  # Operator.EQ


def _unknown_outcome(rule: PolicyRule) -> Outcome:
    """A HARD rule that cannot be judged is UNKNOWN and blocks. A SOFT rule follows its on_unknown."""
    if rule.kind is RuleKind.HARD:
        return Outcome.UNKNOWN
    return Outcome.FAIL if rule.on_unknown is OnUnknown.FAIL else Outcome.UNKNOWN


def wrong_values(ftype: FactType) -> list[Any]:
    """Values the engine must not read as a fact of this type."""
    if ftype is FactType.BOOL:
        return [1, 0, "true", "yes", Decimal(1)]
    if ftype is FactType.RATIO:
        return [0.5, 1, 0, "0.5", Decimal("NaN"), Decimal("Infinity"), True]
    if ftype is FactType.ENUM_STR:
        return ["arms", "ARMS ", "", "A" * 65, 5, True]
    bad: list[Any] = [True, 1.0, "5", Decimal(5)]
    if ftype in NON_NEGATIVE:
        bad.append(-1)
    return bad


def cases_for(rule: PolicyRule) -> list[Case]:
    """The edge cases of one rule. Raises for an operator or fact type that this file does not know."""
    ftype = FACT_REGISTRY[rule.fact_code].value_type
    op, thr = rule.operator, rule.threshold
    unknown = _unknown_outcome(rule)
    cases: list[Case] = []

    def add(label: str, value: Any) -> None:
        passed = _holds(op, value, thr)
        cases.append(
            Case(
                label,
                value,
                Outcome.PASS if passed else Outcome.FAIL,
                ReasonCode.PASS if passed else ReasonCode.FAIL_THRESHOLD,
            )
        )

    if op in (Operator.IS_TRUE, Operator.IS_FALSE):
        assert ftype is FactType.BOOL, rule.rule_id
        add("true", True)
        add("false", False)
    elif op in (Operator.IN, Operator.NOT_IN):
        assert ftype is FactType.ENUM_STR and isinstance(thr, tuple), rule.rule_id
        add("listed", thr[0])
        add("not listed", "NOT_ON_THE_LIST")
    elif op in ORDERING or op is Operator.BETWEEN:
        assert ftype in NUMERIC, f"{rule.rule_id}: no cases for {ftype} with {op}"
        step = STEP.get(ftype, 1)
        points = thr if op is Operator.BETWEEN else (thr,)
        assert isinstance(points, tuple) and all(isinstance(p, int | Decimal) for p in points)
        low, high = points[0], points[-1]
        if not (ftype in NON_NEGATIVE and low - step < 0):
            add("just below", low - step)
        add("at the limit" if op is not Operator.BETWEEN else "at the low limit", low)
        if op is Operator.BETWEEN:
            add("at the high limit", high)
        add("just above", high + step)
        if ftype is FactType.RATIO:
            with localcontext() as exact:  # the default 28 digits would round the hair away
                exact.prec = 100
                add("a hair below", low - HAIR)
                add("a hair above", high + HAIR)
            add("written with trailing zeros", Decimal(low).quantize(Decimal("0.00000")))
    else:
        raise AssertionError(f"{rule.rule_id}: this file has no cases for the operator {op}")

    cases.append(Case("missing", None, unknown, ReasonCode.UNKNOWN_FACT))
    cases.extend(
        Case("wrong type", v, unknown, ReasonCode.UNKNOWN_TYPE) for v in wrong_values(ftype)
    )
    return cases


def _bundle() -> PolicyBundle:
    return load_policy_from_text(SHIPPED_POLICY.read_text(encoding="utf-8"))


RULES: Final = sorted(_bundle().rules, key=lambda r: r.rule_id)
PARAMS: Final = [
    pytest.param(rule, case, id=f"{rule.rule_id}-{case.label}-{case.value!r}")
    for rule in RULES
    for case in cases_for(rule)
]


@pytest.mark.parametrize(("rule", "case"), PARAMS)
def test_k2_each_edge_gives_the_expected_result(rule: PolicyRule, case: Case) -> None:
    facts = {} if case.value is None else {rule.fact_code: case.value}
    result = evaluate_rule(rule, facts, {})
    assert (result.outcome, result.reason_code) == (case.outcome, case.reason)


@pytest.mark.parametrize(("rule", "case"), PARAMS)
def test_k2_a_hard_fail_or_unknown_stops_approval_and_nothing_else_does(
    rule: PolicyRule, case: Case
) -> None:
    facts = {} if case.value is None else {rule.fact_code: case.value}
    stops = bool(blocking([evaluate_rule(rule, facts, {})]))
    assert stops is (rule.kind is RuleKind.HARD and case.outcome is not Outcome.PASS)


@pytest.mark.parametrize("rule", RULES, ids=lambda r: r.rule_id)
def test_k2_every_rule_has_its_edges_its_missing_fact_and_its_wrong_types(rule: PolicyRule) -> None:
    """A rule without cases fails here: the cases are made from the policy, and every rule needs all five kinds."""
    labels = {c.label for c in cases_for(rule)}
    assert {"missing", "wrong type"} <= labels, rule.rule_id
    assert len(labels - {"missing", "wrong type"}) >= 2, rule.rule_id
    outcomes = {c.outcome for c in cases_for(rule) if c.label not in ("missing", "wrong type")}
    assert outcomes == {Outcome.PASS, Outcome.FAIL}, (
        f"{rule.rule_id}: both sides of the limit are needed"
    )


def test_k2_the_whole_policy_judged_at_once_gives_one_result_per_rule_in_a_fixed_order() -> None:
    bundle = _bundle()
    results = evaluate(bundle, {})
    assert [r.rule_id for r in results] == sorted(r.rule_id for r in bundle.rules)
    assert len(results) == len(RULES)
    assert evaluate(bundle, {}) == results  # the same input, the same list


def test_k2_a_stage_judges_only_its_own_rules() -> None:
    bundle = _bundle()
    for stage in PolicyStage:
        ids = {r.rule_id for r in evaluate(bundle, {}, stage=stage)}
        assert ids == {r.rule_id for r in bundle.rules if r.stage is stage}


# Words of the written description that fix the direction of the limit.
DIRECTION: Final = (
    ("maximum", Operator.LTE),
    ("must not exceed", Operator.LTE),
    ("minimum", Operator.GTE),
)


@pytest.mark.parametrize("rule", RULES, ids=lambda r: r.rule_id)
def test_k2_the_operator_says_what_the_description_says(rule: PolicyRule) -> None:
    text = rule.description.casefold()
    for word, operator in DIRECTION:
        if word in text:
            assert rule.operator is operator, (
                f"{rule.rule_id}: '{word}' but the operator is {rule.operator}"
            )


def test_k2_every_hard_rule_blocks_on_an_unknown_fact() -> None:
    for rule in RULES:
        if rule.kind is RuleKind.HARD:
            assert rule.on_unknown is OnUnknown.FAIL, rule.rule_id
            assert blocking([evaluate_rule(rule, {}, {})]), rule.rule_id


# ---- the table


def _shown(value: Any) -> str:
    if value is None:
        return "no value"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, Decimal):
        return format(value, "f") if value.is_finite() else str(value)
    return repr(value) if isinstance(value, str | float) else str(value)


def build_table() -> str:
    """The markdown of `docs/results/policy_boundaries.md`, made from the same cases as the tests."""
    lines = [
        "# Policy rules at their edges",
        "",
        "Made by `tests/policy/test_boundaries.py` from `config/policy/lending_policy_v1.yaml` "
        f"({len(RULES)} rules). The table is checked by a test, so it cannot be out of date. "
        "Run `python -m tests.policy.test_boundaries` to write it again.",
        "",
        "How to read it: a limit written LTE or GTE passes at the limit itself. Ratios are exact decimals: "
        "1.2499999 and even a hair under 1.25 are below 1.25, nothing is rounded. A HARD rule that fails or "
        "cannot be judged stops approval. A SOFT rule never does.",
        "",
        "| Rule | Kind | Fact | The rule says | Case | Value | Result | Stops approval |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for rule in RULES:
        says = f"{rule.operator}" + ("" if rule.threshold is None else f" {_threshold(rule)}")
        shown_wrong = False
        for case in cases_for(rule):
            if case.label == "wrong type":
                if shown_wrong:
                    continue
                shown_wrong = True
            result = case.outcome.value
            stops = (
                "yes" if rule.kind is RuleKind.HARD and case.outcome is not Outcome.PASS else "no"
            )
            label = (
                case.label
                if case.label != "wrong type"
                else "wrong type (every one tried gives the same)"
            )
            lines.append(
                f"| {rule.rule_id} | {rule.kind.value} | {rule.fact_code} | {says} | {label} | "
                f"{_shown(case.value)} | {result} | {stops} |"
            )
    lines.append("")
    return "\n".join(lines)


def _threshold(rule: PolicyRule) -> str:
    thr = rule.threshold
    if isinstance(thr, tuple):
        return "[" + ", ".join(str(t) for t in thr) + "]"
    return _shown(thr)


def test_k2_the_table_in_the_docs_is_what_the_cases_make() -> None:
    assert TABLE_PATH.read_text(encoding="utf-8") == build_table(), (
        "run `python -m tests.policy.test_boundaries` and commit docs/results/policy_boundaries.md"
    )


if __name__ == "__main__":
    TABLE_PATH.write_text(build_table(), encoding="utf-8")
    print(f"wrote {TABLE_PATH}")
