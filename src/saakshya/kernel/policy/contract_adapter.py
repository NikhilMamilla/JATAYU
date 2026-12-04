"""Adapter between the policy engine's internal types and the contract types (contracts 0.2.4).

Owner: Saket. Allowed imports: standard library, contracts, `schema`, `engine`. Status: IMPLEMENTED.

CCR-002 item 3 moved every field the old adapter folded into `PolicyResult`/`PolicyRule.params`
(`reason_code`, `clause_ref`, `stage`, `fact_code`, `operator`, `on_unknown`, `severity_on_fail`,
`rationale`) onto the contract types themselves, and added `PolicyBundle.policy_id`/`synthetic`/
`pricing`/`structuring`. This adapter now copies those fields straight across instead of folding
them into `params`, which stays only for backwards compatibility (contract docstring) and is left
empty here.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal, InvalidOperation

from saakshya.contracts.enums import RuleKind as ContractRuleKind
from saakshya.contracts.ids import EvidenceId
from saakshya.contracts.policy import FactValue as ContractFactValue
from saakshya.contracts.policy import PolicyBundle as ContractBundle
from saakshya.contracts.policy import PolicyPricing as ContractPricing
from saakshya.contracts.policy import PolicyResult as ContractResult
from saakshya.contracts.policy import PolicyRule as ContractRule
from saakshya.contracts.policy import PolicyStage as ContractStage
from saakshya.contracts.policy import PolicyStructuring as ContractStructuring
from saakshya.contracts.policy import PolicyThreshold as ContractThreshold
from saakshya.contracts.risk import RiskGrade
from saakshya.kernel.policy.engine import evaluate
from saakshya.kernel.policy.errors import E_POL_INVALID_FILE, PolicyInvalid
from saakshya.kernel.policy.facts import FACT_REGISTRY, FactType
from saakshya.kernel.policy.schema import PolicyBundle, PolicyResult, PolicyRule, PolicyStage


def _text(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, tuple):
        return ",".join(_text(v) for v in value)
    return str(value)


def _contract_threshold_scalar(value: object) -> int | str | bool:
    if isinstance(value, Decimal):
        return _text(value)
    if isinstance(value, bool | int | str):
        return value
    raise TypeError(f"not a valid threshold scalar: {value!r}")


def _contract_threshold(value: object) -> ContractThreshold:
    """The contract's `PolicyThreshold` has no `Decimal` member (never float, per the
    project's blanket rule; a ratio threshold crosses as a normalised string instead)."""
    if value is None:
        return None
    if isinstance(value, tuple):
        return tuple(_contract_threshold_scalar(v) for v in value)
    return _contract_threshold_scalar(value)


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
        reason_code=result.reason_code.value,
        clause_ref=result.clause_ref,
        stage=result.stage.value,
    )


def to_contract_results(results: list[PolicyResult]) -> tuple[ContractResult, ...]:
    return tuple(to_contract_result(r) for r in results)


def _to_contract_rule(rule: PolicyRule) -> ContractRule:
    return ContractRule(
        rule_id=rule.rule_id,
        version=rule.version,
        kind=ContractRuleKind(rule.kind.value),
        description=rule.description,
        fact_code=rule.fact_code,
        operator=rule.operator.value,
        threshold=_contract_threshold(rule.threshold),
        stage=rule.stage.value,
        on_unknown=rule.on_unknown.value,
        severity_on_fail=rule.severity_on_fail.value,
        clause_ref=rule.clause_ref,
        rationale=rule.rationale,
    )


def to_contract_bundle(bundle: PolicyBundle) -> ContractBundle:
    """The validated bundle as a contract `PolicyBundle`: same hash, same rules, same pricing and
    structuring limits (CCR-002 item 3 moves `policy_id`/`synthetic`/`pricing`/`structuring` onto
    the contract itself)."""
    rules = tuple(_to_contract_rule(r) for r in bundle.rules)
    pricing = ContractPricing(
        rate_bps={RiskGrade(grade): bps for grade, bps in bundle.pricing.items()}
    )
    structuring = ContractStructuring(
        min_ticket_paise=bundle.structuring.min_ticket_paise,
        rounding_unit_paise=bundle.structuring.rounding_unit_paise,
        max_scenarios=bundle.structuring.max_scenarios,
        tenure_options_months=bundle.structuring.tenure_options_months,
    )
    return ContractBundle(
        policy_id=bundle.policy_id,
        policy_hash=bundle.policy_hash,
        version=bundle.version,
        synthetic=bundle.synthetic,
        rules=rules,
        pricing=pricing,
        structuring=structuring,
    )


def _typed_facts(facts: Mapping[str, ContractFactValue | None]) -> dict[str, object]:
    """Ratio facts may arrive as a string through the port; the engine wants a `Decimal`. A
    string that is not a decimal stays a string, which the engine judges UNKNOWN (wrong type)."""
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
        self,
        bundle: ContractBundle,
        facts: Mapping[str, ContractFactValue | None],
        ev_ids: Mapping[str, tuple[EvidenceId, ...]] | None = None,
        stage: ContractStage | None = None,
    ) -> tuple[ContractResult, ...]:
        if bundle.policy_hash != self._bundle.policy_hash:
            raise PolicyInvalid(E_POL_INVALID_FILE, "bundle hash is not the pinned policy hash")
        internal_stage = PolicyStage(stage) if stage is not None else None
        return to_contract_results(
            evaluate(self._bundle, _typed_facts(facts), ev_ids or {}, internal_stage)
        )
