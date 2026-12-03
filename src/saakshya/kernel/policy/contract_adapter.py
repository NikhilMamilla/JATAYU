"""Adapter between the policy engine's internal types and the contract types (contracts 0.2.3).

Owner: Saket. Allowed imports: standard library, contracts, `schema`, `engine`. Status: IMPLEMENTED.

The engine keeps its richer internal verdict (`reason_code`, `stage`, `clause_ref`) because the
contract `PolicyResult` has no field for them. The adapter drops those three and keeps what the
contract carries: `rule_id`, `kind`, `outcome`, `input_ev_ids`, `value_shown`, `threshold_shown`.
The reason stays readable in `value_shown` ("unknown" for a missing fact, "invalid" for a fact of
the wrong type), so nothing is lost for a human reader.

`KernelPolicyEngine` implements `contracts.ports.PolicyEnginePort`. It is built from the one
validated bundle the worker loaded and refuses a contract bundle with a different `policy_hash`
(fail closed: never judge a case against a policy it was not pinned to).
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation

from saakshya.contracts.enums import RuleKind as ContractRuleKind
from saakshya.contracts.policy import PolicyBundle as ContractBundle
from saakshya.contracts.policy import PolicyParamValue
from saakshya.contracts.policy import PolicyResult as ContractResult
from saakshya.contracts.policy import PolicyRule as ContractRule
from saakshya.kernel.policy.engine import evaluate
from saakshya.kernel.policy.errors import E_POL_INVALID_FILE, PolicyInvalid
from saakshya.kernel.policy.facts import FACT_REGISTRY, FactType
from saakshya.kernel.policy.schema import PolicyBundle, PolicyResult, PolicyRule


def _text(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, tuple):
        return ",".join(_text(v) for v in value)
    return str(value)


def to_contract_result(result: PolicyResult) -> ContractResult:
    """One internal verdict as a contract `PolicyResult`. Raises pydantic `ValidationError` if an
    evidence id is malformed (the caller must treat that as a failed agent run)."""
    return ContractResult(
        rule_id=result.rule_id,
        outcome=result.outcome.value,
        kind=ContractRuleKind(result.kind.value),
        input_ev_ids=result.input_ev_ids,
        value_shown=result.observed_value_text,
        threshold_shown=result.threshold_text,
    )


def to_contract_results(results: list[PolicyResult]) -> tuple[ContractResult, ...]:
    return tuple(to_contract_result(r) for r in results)


def _rule_params(rule: PolicyRule) -> dict[str, PolicyParamValue]:
    params: dict[str, PolicyParamValue] = {
        "fact": rule.fact_code,
        "operator": rule.operator.value,
        "stage": rule.stage.value,
        "on_unknown": rule.on_unknown.value,
        "severity_on_fail": rule.severity_on_fail.value,
        "clause_ref": rule.clause_ref,
        "rationale": rule.rationale,
    }
    if rule.threshold is not None:
        params["threshold"] = _text(rule.threshold)
    return params


def to_contract_bundle(bundle: PolicyBundle) -> ContractBundle:
    """The validated bundle as a contract `PolicyBundle`: same hash, same rules (as typed
    params). Pricing and structuring parameters stay in the internal bundle (CCR-002 asks the
    contract to carry them)."""
    rules = tuple(
        ContractRule(
            rule_id=r.rule_id,
            version=r.version,
            kind=ContractRuleKind(r.kind.value),
            description=r.description,
            params=_rule_params(r),
        )
        for r in bundle.rules
    )
    return ContractBundle(policy_hash=bundle.policy_hash, version=bundle.version, rules=rules)


def _typed_facts(facts: Mapping[str, str | int | bool]) -> dict[str, object]:
    """Ratio facts arrive as strings through the port; the engine wants a `Decimal`. A string
    that is not a decimal stays a string, which the engine judges UNKNOWN (wrong type)."""
    typed: dict[str, object] = {}
    for code, value in facts.items():
        spec = FACT_REGISTRY.get(code)
        if spec is not None and spec.value_type is FactType.RATIO and isinstance(value, str):
            try:
                typed[code] = Decimal(value)
            except InvalidOperation:
                typed[code] = value
        else:
            typed[code] = value
    return typed


class KernelPolicyEngine:
    """`PolicyEnginePort` over one pinned, validated bundle. Pure; holds no other state."""

    def __init__(self, bundle: PolicyBundle) -> None:
        self._bundle = bundle

    def evaluate(
        self, bundle: ContractBundle, facts: Mapping[str, str | int | bool]
    ) -> tuple[ContractResult, ...]:
        if bundle.policy_hash != self._bundle.policy_hash:
            raise PolicyInvalid(E_POL_INVALID_FILE, "bundle hash is not the pinned policy hash")
        return to_contract_results(evaluate(self._bundle, _typed_facts(facts)))
