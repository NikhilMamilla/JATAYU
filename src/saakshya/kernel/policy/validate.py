"""Structural and semantic validation of a parsed policy file. Fail closed.

Owner: Saket. Allowed imports: standard library, `schema`, `facts`, `errors`, `hash`.
Status: IMPLEMENTED (Week 1).

Every check raises `PolicyInvalid` with an E-POL code. A policy that does not pass here is never
used: the worker refuses to start.

"Stricter wins": two rules on the same fact with different thresholds in the same direction are
ALLOWED. `evaluate` judges both, and `blocking` blocks if either HARD one fails, so the stricter
limit wins without any special code. Only rules whose combined region is EMPTY are rejected.
"""

from __future__ import annotations

import itertools
import re
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from typing import Final

from saakshya.kernel.policy.errors import (
    E_POL_BAD_SECTION,
    E_POL_DUPLICATE_ID,
    E_POL_HARD_ON_UNKNOWN,
    E_POL_LIMIT_EXCEEDED,
    E_POL_TYPE_MISMATCH,
    E_POL_UNKNOWN_FACT,
    E_POL_UNSATISFIABLE,
    PolicyInvalid,
)
from saakshya.kernel.policy.facts import (
    ENUM_PATTERN,
    FACT_REGISTRY,
    INT_FACT_TYPES,
    FactType,
)
from saakshya.kernel.policy.hash import policy_hash
from saakshya.kernel.policy.schema import (
    NO_HASH,
    OnUnknown,
    Operator,
    PolicyBundle,
    PolicyRule,
    RawPolicyFile,
    RawRule,
    RawStructuring,
    RuleKind,
    StructuringParams,
    Threshold,
    ThresholdScalar,
)

MAX_RULES: Final = 200
MAX_LIST_ITEMS: Final = 100
RULE_ID_PATTERN: Final = re.compile(r"^[A-Z][A-Z0-9_-]{2,39}$")
POLICY_ID_PATTERN: Final = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{2,39}$")
CLAUSE_PATTERN: Final = re.compile(r"^POL-\d+(\.\d+)*$")
RATIO_PATTERN: Final = re.compile(r"^-?\d+(\.\d+)?$")
ENUM_RE: Final = re.compile(ENUM_PATTERN)
GRADES: Final = ("A", "B", "C", "D", "E")
MIN_RATE_BPS: Final = 100
MAX_RATE_BPS: Final = 5000
MAX_TENURE_MONTHS: Final = 360
MAX_SCENARIOS: Final = 3
MAX_SECTOR_MAP_ENTRIES: Final = 500
SECTOR_FACT: Final = "SECTOR_CODE"
NIC_PREFIX_RE: Final = re.compile(r"^[0-9]{2,5}$")

_NUMERIC_OPS: Final = frozenset(
    {Operator.LTE, Operator.GTE, Operator.LT, Operator.GT, Operator.EQ, Operator.BETWEEN}
)
_OPS_BY_TYPE: Final = {
    FactType.PAISE: _NUMERIC_OPS,
    FactType.COUNT: _NUMERIC_OPS,
    FactType.BP: _NUMERIC_OPS,
    FactType.DAYS: _NUMERIC_OPS,
    FactType.RATIO: _NUMERIC_OPS,
    FactType.BOOL: frozenset({Operator.IS_TRUE, Operator.IS_FALSE}),
    FactType.ENUM_STR: frozenset({Operator.EQ, Operator.IN, Operator.NOT_IN}),
}


def canonical_decimal(value: Decimal) -> Decimal:
    """Normalise so equal numbers have one spelling ("0.10" and "0.1" are the same Decimal)."""
    normal = value.normalize()
    exponent = normal.as_tuple().exponent
    if isinstance(exponent, int) and exponent > 0:
        return normal.quantize(Decimal(1))
    return normal


def _bad_type(rule_id: str, msg: str) -> PolicyInvalid:
    return PolicyInvalid(E_POL_TYPE_MISMATCH, f"rule {rule_id}: {msg}")


def _scalar(rule_id: str, ftype: FactType, raw: object) -> ThresholdScalar:
    """Convert one raw YAML scalar to the Python type its fact needs, or reject it."""
    if isinstance(raw, bool):
        raise _bad_type(rule_id, "threshold must not be a bool")
    if ftype in INT_FACT_TYPES:
        if type(raw) is not int:
            raise _bad_type(rule_id, f"threshold for a {ftype} fact must be an integer")
        if ftype in {FactType.COUNT, FactType.DAYS} and raw < 0:
            raise _bad_type(rule_id, f"threshold for a {ftype} fact must be >= 0")
        return raw
    if ftype is FactType.RATIO:
        if type(raw) is int:
            return Decimal(raw)
        if isinstance(raw, str) and RATIO_PATTERN.fullmatch(raw):
            try:
                return canonical_decimal(Decimal(raw))
            except InvalidOperation as exc:
                raise _bad_type(rule_id, "ratio threshold is not a number") from exc
        raise _bad_type(rule_id, 'ratio threshold must be a string such as "0.10" or an integer')
    if ftype is FactType.ENUM_STR:
        if isinstance(raw, str) and ENUM_RE.fullmatch(raw):
            return raw
        raise _bad_type(rule_id, f"enum threshold must match {ENUM_PATTERN}")
    raise _bad_type(rule_id, f"a {ftype} fact takes no threshold")


def _threshold(rule_id: str, ftype: FactType, op: Operator, raw: object) -> Threshold:
    if op in {Operator.IS_TRUE, Operator.IS_FALSE}:
        if raw is not None:
            raise _bad_type(rule_id, f"{op} takes no threshold")
        return None
    if op in {Operator.IN, Operator.NOT_IN, Operator.BETWEEN}:
        if not isinstance(raw, list):
            raise _bad_type(rule_id, f"{op} needs a list threshold")
        items = tuple(_scalar(rule_id, ftype, item) for item in raw)
        if op is Operator.BETWEEN:
            if len(items) != 2:
                raise _bad_type(rule_id, "BETWEEN needs exactly two bounds")
            low, high = items
            if not isinstance(low, str) and not isinstance(high, str) and low > high:
                raise PolicyInvalid(E_POL_UNSATISFIABLE, f"rule {rule_id}: BETWEEN low > high")
            return items
        if not items or len(items) > MAX_LIST_ITEMS:
            raise _bad_type(rule_id, f"{op} needs 1..{MAX_LIST_ITEMS} items")
        if len(set(items)) != len(items):
            raise _bad_type(rule_id, f"{op} list has duplicates")
        return tuple(sorted(items, key=str))
    if raw is None or isinstance(raw, list):
        raise _bad_type(rule_id, f"{op} needs a single threshold value")
    return _scalar(rule_id, ftype, raw)


def _validate_rule(raw: RawRule) -> PolicyRule:
    if not RULE_ID_PATTERN.fullmatch(raw.id):
        raise PolicyInvalid(E_POL_BAD_SECTION, f"bad rule id {raw.id!r}")
    if raw.version < 1:
        raise PolicyInvalid(E_POL_BAD_SECTION, f"rule {raw.id}: version must be >= 1")
    if not CLAUSE_PATTERN.fullmatch(raw.clause_ref):
        raise PolicyInvalid(E_POL_BAD_SECTION, f"rule {raw.id}: clause_ref must look like POL-4.2")
    if not raw.rationale.strip() or not raw.description.strip():
        raise PolicyInvalid(E_POL_BAD_SECTION, f"rule {raw.id}: rationale/description empty")
    spec = FACT_REGISTRY.get(raw.fact)
    if spec is None:
        raise PolicyInvalid(E_POL_UNKNOWN_FACT, f"rule {raw.id}: unknown fact {raw.fact!r}")
    if raw.operator not in _OPS_BY_TYPE[spec.value_type]:
        raise _bad_type(raw.id, f"operator {raw.operator} invalid for a {spec.value_type} fact")
    if raw.kind is RuleKind.HARD and raw.on_unknown is not OnUnknown.FAIL:
        raise PolicyInvalid(
            E_POL_HARD_ON_UNKNOWN, f"rule {raw.id}: HARD rule needs on_unknown FAIL"
        )
    threshold = _threshold(raw.id, spec.value_type, raw.operator, raw.threshold)
    return PolicyRule(
        rule_id=raw.id,
        version=raw.version,
        kind=raw.kind,
        description=raw.description,
        fact_code=raw.fact,
        operator=raw.operator,
        threshold=threshold,
        stage=raw.stage,
        on_unknown=raw.on_unknown,
        severity_on_fail=raw.severity_on_fail,
        clause_ref=raw.clause_ref,
        rationale=raw.rationale,
    )


def _check_region(fact: str, rules: list[PolicyRule]) -> None:
    """Reject a fact whose rules together allow no value at all."""
    ftype = FACT_REGISTRY[fact].value_type
    ids = ",".join(sorted(r.rule_id for r in rules))
    if ftype is FactType.BOOL:
        ops = {r.operator for r in rules}
        if {Operator.IS_TRUE, Operator.IS_FALSE} <= ops:
            raise PolicyInvalid(E_POL_UNSATISFIABLE, f"fact {fact}: IS_TRUE and IS_FALSE ({ids})")
        return
    if ftype is FactType.ENUM_STR:
        _check_enum_region(fact, rules, ids)
        return
    _check_numeric_region(fact, ftype, rules, ids)


def _check_enum_region(fact: str, rules: list[PolicyRule], ids: str) -> None:
    allowed: set[str] | None = None
    banned: set[str] = set()
    for r in rules:
        values = (
            {str(v) for v in r.threshold} if isinstance(r.threshold, tuple) else {str(r.threshold)}
        )
        if r.operator is Operator.NOT_IN:
            banned |= values
        else:
            allowed = values if allowed is None else allowed & values
    if allowed is not None and not (allowed - banned):
        raise PolicyInvalid(E_POL_UNSATISFIABLE, f"fact {fact}: no allowed value left ({ids})")


def _check_numeric_region(fact: str, ftype: FactType, rules: list[PolicyRule], ids: str) -> None:
    is_int = ftype in INT_FACT_TYPES
    low: tuple[Decimal, bool] | None = None  # (value, inclusive)
    high: tuple[Decimal, bool] | None = None

    def raise_low(value: Decimal, inclusive: bool) -> None:
        nonlocal low
        if low is None or value > low[0] or (value == low[0] and not inclusive):
            low = (value, inclusive)

    def lower_high(value: Decimal, inclusive: bool) -> None:
        nonlocal high
        if high is None or value < high[0] or (value == high[0] and not inclusive):
            high = (value, inclusive)

    for r in rules:
        op, thr = r.operator, r.threshold
        if isinstance(thr, tuple):
            lo_v, hi_v = (Decimal(str(x)) for x in thr)
            raise_low(lo_v, True)
            lower_high(hi_v, True)
            continue
        value = Decimal(str(thr))
        if op is Operator.LTE:
            lower_high(value, True)
        elif op is Operator.LT:
            lower_high(value - 1, True) if is_int else lower_high(value, False)
        elif op is Operator.GTE:
            raise_low(value, True)
        elif op is Operator.GT:
            raise_low(value + 1, True) if is_int else raise_low(value, False)
        elif op is Operator.EQ:
            raise_low(value, True)
            lower_high(value, True)
    if low is not None and high is not None:
        empty = low[0] > high[0] or (low[0] == high[0] and not (low[1] and high[1]))
        if empty:
            raise PolicyInvalid(E_POL_UNSATISFIABLE, f"fact {fact}: rules contradict ({ids})")


def _validate_pricing(pricing: dict[str, int]) -> dict[str, int]:
    if set(pricing) != set(GRADES):
        raise PolicyInvalid(E_POL_BAD_SECTION, f"pricing needs exactly grades {GRADES}")
    for grade, rate in pricing.items():
        if not MIN_RATE_BPS <= rate <= MAX_RATE_BPS:
            raise PolicyInvalid(E_POL_BAD_SECTION, f"pricing {grade}: rate_bps out of range")
    return {grade: pricing[grade] for grade in GRADES}


def _validate_structuring(raw: RawStructuring) -> StructuringParams:
    for name in ("min_ticket_paise", "rounding_unit_paise", "max_scenarios"):
        if getattr(raw, name) < 1:
            raise PolicyInvalid(E_POL_BAD_SECTION, f"structuring.{name} must be a positive int")
    if raw.max_scenarios > MAX_SCENARIOS:
        raise PolicyInvalid(
            E_POL_BAD_SECTION, f"structuring.max_scenarios must be <= {MAX_SCENARIOS}"
        )
    if raw.min_ticket_paise % raw.rounding_unit_paise != 0:
        raise PolicyInvalid(
            E_POL_BAD_SECTION, "min_ticket_paise must be a multiple of the rounding unit"
        )
    tenures = raw.tenure_options_months
    ordered = all(a < b for a, b in itertools.pairwise(tenures))
    if not tenures or not ordered or tenures[0] < 1 or tenures[-1] > MAX_TENURE_MONTHS:
        raise PolicyInvalid(E_POL_BAD_SECTION, "tenure_options_months must be increasing, 1..360")
    return StructuringParams(
        min_ticket_paise=raw.min_ticket_paise,
        rounding_unit_paise=raw.rounding_unit_paise,
        max_scenarios=raw.max_scenarios,
        tenure_options_months=tuple(tenures),
    )


def _validate_sector_map(
    raw_map: dict[str, str], without_nic: list[str], rules: list[PolicyRule]
) -> tuple[dict[str, str], tuple[str, ...]]:
    """Check the NIC-prefix map. Every code a SECTOR_CODE rule names must be reachable: mapped from
    some NIC prefix, or listed in `sector_codes_without_nic` (a class NIC cannot identify)."""
    if len(raw_map) > MAX_SECTOR_MAP_ENTRIES:
        raise PolicyInvalid(
            E_POL_LIMIT_EXCEEDED, f"sector_map has more than {MAX_SECTOR_MAP_ENTRIES} entries"
        )
    for prefix, sector in raw_map.items():
        if not NIC_PREFIX_RE.fullmatch(prefix):
            raise PolicyInvalid(E_POL_BAD_SECTION, "sector_map keys must be 2 to 5 ASCII digits")
        if not ENUM_RE.fullmatch(sector):
            raise PolicyInvalid(E_POL_BAD_SECTION, f"sector_map value for {prefix} is malformed")
    for code in without_nic:
        if not ENUM_RE.fullmatch(code):
            raise PolicyInvalid(E_POL_BAD_SECTION, "sector_codes_without_nic has a bad code")
    if len(set(without_nic)) != len(without_nic):
        raise PolicyInvalid(E_POL_BAD_SECTION, "sector_codes_without_nic has duplicates")
    mapped = set(raw_map.values())
    both = mapped & set(without_nic)
    if both:
        raise PolicyInvalid(
            E_POL_BAD_SECTION, f"sector codes both mapped and without NIC: {sorted(both)}"
        )
    sector_rules = [r for r in rules if r.fact_code == SECTOR_FACT]
    if sector_rules and not raw_map:
        raise PolicyInvalid(E_POL_BAD_SECTION, "a SECTOR_CODE rule needs a non-empty sector_map")
    for rule in sector_rules:
        names = rule.threshold if isinstance(rule.threshold, tuple) else (rule.threshold,)
        missing = sorted(str(n) for n in names if n not in mapped and n not in without_nic)
        if missing:
            raise PolicyInvalid(
                E_POL_BAD_SECTION,
                f"rule {rule.rule_id}: sector codes {missing} are not in sector_map",
            )
    return dict(sorted(raw_map.items())), tuple(sorted(without_nic))


def validate_policy(raw: RawPolicyFile) -> PolicyBundle:
    """Validate a parsed file and return the hashed bundle. Raises `PolicyInvalid` on any fault."""
    if not POLICY_ID_PATTERN.fullmatch(raw.policy_id) or raw.version < 1:
        raise PolicyInvalid(E_POL_BAD_SECTION, "policy_id or version invalid")
    if not raw.rules:
        raise PolicyInvalid(E_POL_BAD_SECTION, "policy has no rules")
    if len(raw.rules) > MAX_RULES:
        raise PolicyInvalid(E_POL_LIMIT_EXCEEDED, f"more than {MAX_RULES} rules")
    seen: set[str] = set()
    rules: list[PolicyRule] = []
    for raw_rule in raw.rules:
        if raw_rule.id in seen:
            raise PolicyInvalid(E_POL_DUPLICATE_ID, f"duplicate rule id {raw_rule.id}")
        seen.add(raw_rule.id)
        rules.append(_validate_rule(raw_rule))
    by_fact: dict[str, list[PolicyRule]] = defaultdict(list)
    for rule in rules:
        by_fact[rule.fact_code].append(rule)
    for fact, group in sorted(by_fact.items()):
        _check_region(fact, group)
    sector_map, without_nic = _validate_sector_map(
        raw.sector_map, raw.sector_codes_without_nic, rules
    )
    draft = PolicyBundle(
        policy_id=raw.policy_id,
        version=raw.version,
        synthetic=raw.synthetic,
        policy_hash=NO_HASH,
        rules=tuple(sorted(rules, key=lambda r: r.rule_id)),
        pricing=_validate_pricing(raw.pricing),
        structuring=_validate_structuring(raw.structuring),
        sector_map=sector_map,
        sector_codes_without_nic=without_nic,
    )
    return draft.model_copy(update={"policy_hash": policy_hash(draft)})
