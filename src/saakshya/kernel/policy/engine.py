"""Policy evaluation: facts in, one verdict per rule out. Pure, total, deterministic.

Owner: Saket. Allowed imports: standard library, `schema`, `facts`. Status: IMPLEMENTED (Week 1).

Semantics (the single definition; tests in tests/policy are the reference):
- Outcome per rule is PASS, FAIL or UNKNOWN.
- A missing fact (None / absent) gives UNKNOWN with reason UNKNOWN_FACT. A fact of the wrong type
  (bool for a number, float, NaN, bad enum spelling, negative count) gives UNKNOWN_TYPE.
- UNKNOWN on a HARD rule BLOCKS exactly like FAIL (`blocking`). UNKNOWN on a SOFT rule follows its
  `on_unknown`: FAIL turns it into a FAIL (reason stays UNKNOWN_*), WARN leaves it UNKNOWN.
- Integers and Decimals compare exactly. No rounding. LTE/GTE pass at equality. No float is ever
  accepted as a fact, so no float reaches a comparison.
- Results are sorted by rule id, so the same inputs give the same list.
- `evaluate` never raises on odd facts. It trusts the bundle (the loader validated it).
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Final

from saakshya.kernel.policy.facts import ENUM_PATTERN, FACT_REGISTRY, INT_FACT_TYPES, FactType
from saakshya.kernel.policy.schema import (
    OnUnknown,
    Operator,
    Outcome,
    PolicyBundle,
    PolicyResult,
    PolicyRule,
    PolicyStage,
    ReasonCode,
    RuleKind,
    Threshold,
)

FactValue = int | Decimal | bool | str
_ENUM_RE: Final = re.compile(ENUM_PATTERN)


def _typed(ftype: FactType, value: object) -> FactValue | None:
    """Return `value` if it is a legal value for `ftype`, else None (a type problem)."""
    if ftype is FactType.BOOL:
        return value if isinstance(value, bool) else None
    if ftype in INT_FACT_TYPES:
        if type(value) is not int:
            return None
        if ftype in {FactType.COUNT, FactType.DAYS} and value < 0:
            return None
        return value
    if ftype is FactType.RATIO:
        if isinstance(value, Decimal) and value.is_finite():
            return value
        return None
    if isinstance(value, str) and _ENUM_RE.fullmatch(value):
        return value
    return None


def _holds(op: Operator, observed: FactValue, thr: Threshold) -> bool:
    """Does `observed` satisfy the rule? Only called with matching, validated types."""
    if op is Operator.IS_TRUE:
        return observed is True
    if op is Operator.IS_FALSE:
        return observed is False
    if op is Operator.IN:
        return isinstance(thr, tuple) and observed in thr
    if op is Operator.NOT_IN:
        return isinstance(thr, tuple) and observed not in thr
    if isinstance(observed, bool | str):
        return op is Operator.EQ and observed == thr
    if op is Operator.BETWEEN:
        if not isinstance(thr, tuple) or len(thr) != 2:
            return False
        low, high = thr
        if isinstance(low, str) or isinstance(high, str):
            return False
        return low <= observed <= high
    if isinstance(thr, tuple | str) or thr is None:
        return False
    if op is Operator.EQ:
        return observed == thr
    if op is Operator.LTE:
        return observed <= thr
    if op is Operator.GTE:
        return observed >= thr
    if op is Operator.LT:
        return observed < thr
    return observed > thr  # Operator.GT


def _fmt(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, tuple):
        return "[" + ", ".join(_fmt(v) for v in value) + "]"
    return str(value)


def _threshold_text(rule: PolicyRule) -> str:
    if rule.threshold is None:
        return str(rule.operator)
    return f"{rule.operator} {_fmt(rule.threshold)}"


def _unknown(
    rule: PolicyRule, reason: ReasonCode, observed: str, ev: tuple[str, ...]
) -> PolicyResult:
    outcome = Outcome.FAIL if rule.on_unknown is OnUnknown.FAIL else Outcome.UNKNOWN
    if rule.kind is RuleKind.HARD:
        outcome = Outcome.UNKNOWN  # blocking() treats HARD UNKNOWN exactly like FAIL
    return _result(rule, outcome, reason, observed, ev)


def _result(
    rule: PolicyRule, outcome: Outcome, reason: ReasonCode, observed: str, ev: tuple[str, ...]
) -> PolicyResult:
    return PolicyResult(
        rule_id=rule.rule_id,
        kind=rule.kind,
        stage=rule.stage,
        outcome=outcome,
        reason_code=reason,
        observed_value_text=observed,
        threshold_text=_threshold_text(rule),
        clause_ref=rule.clause_ref,
        input_ev_ids=ev,
    )


def evaluate_rule(
    rule: PolicyRule, facts: Mapping[str, object], ev_ids: Mapping[str, Sequence[str]]
) -> PolicyResult:
    """Judge one rule. Never raises for odd facts."""
    ev = tuple(sorted(set(ev_ids.get(rule.fact_code, ()))))
    raw = facts.get(rule.fact_code)
    if raw is None:
        return _unknown(rule, ReasonCode.UNKNOWN_FACT, "unknown", ev)
    value = _typed(FACT_REGISTRY[rule.fact_code].value_type, raw)
    if value is None:
        return _unknown(rule, ReasonCode.UNKNOWN_TYPE, "invalid", ev)
    if _holds(rule.operator, value, rule.threshold):
        return _result(rule, Outcome.PASS, ReasonCode.PASS, _fmt(value), ev)
    return _result(rule, Outcome.FAIL, ReasonCode.FAIL_THRESHOLD, _fmt(value), ev)


def evaluate(
    bundle: PolicyBundle,
    facts: Mapping[str, object],
    ev_ids: Mapping[str, Sequence[str]] | None = None,
    stage: PolicyStage | None = None,
) -> list[PolicyResult]:
    """Evaluate every rule (or only those of `stage`) and return results sorted by rule id.

    `facts` maps fact code to a typed value or None. `ev_ids` maps fact code to the evidence ids
    the fact was built from. Unknown fact codes in `facts` are ignored.
    """
    evidence = ev_ids or {}
    rules = [r for r in bundle.rules if stage is None or r.stage is stage]
    return [evaluate_rule(r, facts, evidence) for r in sorted(rules, key=lambda r: r.rule_id)]


def required_rule_ids(bundle: PolicyBundle, stage: PolicyStage | None = None) -> tuple[str, ...]:
    """The rule ids a complete set of results must hold: every rule of the bundle, or only those
    of `stage`. Sorted. A caller that checks completeness (the approval check) takes its ids from
    here, so the list and `evaluate` can never disagree."""
    return tuple(sorted(r.rule_id for r in bundle.rules if stage is None or r.stage is stage))


def blocking(results: Sequence[PolicyResult]) -> list[PolicyResult]:
    """HARD results that block approval: outcome FAIL or UNKNOWN. The single definition."""
    return [r for r in results if r.kind is RuleKind.HARD and r.outcome is not Outcome.PASS]
