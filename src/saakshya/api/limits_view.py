"""What if one limit were stricter? The policy code judges the stored figures again, against another limit.

A read only: nothing is saved, no case changes, and the policy file in use stays as it is.
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal, InvalidOperation
from typing import Final

from pydantic import Field

from saakshya.api.deps import Services
from saakshya.api.desk_view import MAX_CASES
from saakshya.api.errors import ApiError
from saakshya.api.schemas import ApiModel
from saakshya.kernel.policy.engine import evaluate_rule
from saakshya.kernel.policy.schema import Outcome, PolicyRule
from saakshya.orchestrator import main

STEPS: Final[dict[str, Callable[[Decimal, int], Decimal]]] = {
    "POL-DSCR-001": lambda limit, n: limit + n * Decimal("0.05"),
    "POL-CON-001": lambda limit, n: limit - n * Decimal("0.10"),
}
"""The two rules that can be tried, and how each becomes stricter. Step 0 is the limit in use."""


class LimitCaseView(ApiModel):
    case_id: str
    name: str


class LimitTryView(ApiModel):
    threshold_text: str
    newly_failing: list[LimitCaseView] = Field(
        description="Cases that pass the limit in use and would fail this one"
    )


class LimitRuleView(ApiModel):
    rule_id: str
    cases: int = Field(ge=0, description="Cases that have a figure for this rule")
    tries: list[LimitTryView] = Field(description="The limit in use first, then stricter ones")


class LimitsView(ApiModel):
    rules: list[LimitRuleView]


def _figure(text: str) -> Decimal | None:
    try:
        return Decimal(text)
    except InvalidOperation:
        return None  # "unknown", or a rule that did not run


def limits_view(services: Services) -> LimitsView:
    """shortcut: the newest 200 cases, like the Desk; a query in the store when there are more."""
    try:
        rules = {r.rule_id: r for r in main.prepare().bundle.rules if r.rule_id in STEPS}
    except main.StartupRefused as exc:
        raise ApiError("E-SYS-002") from exc
    figures: dict[str, list[tuple[LimitCaseView, Decimal]]] = {i: [] for i in rules}
    for item in services.list_cases(None, 0, MAX_CASES)[0]:
        packet = services.get_review_packet(item.case_id)
        case = LimitCaseView(case_id=item.case_id, name=item.applicant_label or item.case_id)
        for result in packet.policy_results if packet else ():
            value = _figure(result.observed_text) if result.rule_id in rules else None
            if value is not None:
                figures[result.rule_id].append((case, value))
    return LimitsView(rules=[_rule(rules[i], STEPS[i], figures[i]) for i in STEPS if i in rules])


def _rule(
    rule: PolicyRule,
    step: Callable[[Decimal, int], Decimal],
    figures: list[tuple[LimitCaseView, Decimal]],
) -> LimitRuleView:
    in_use = rule.threshold
    assert isinstance(in_use, Decimal)  # both rules compare a ratio, checked when the file is read

    def passes(at: PolicyRule, value: Decimal) -> bool:
        return evaluate_rule(at, {rule.fact_code: value}, {}).outcome is Outcome.PASS

    tries = []
    for n in range(4):
        at = rule.model_copy(update={"threshold": step(in_use, n)})
        failing = [case for case, v in figures if passes(rule, v) and not passes(at, v)]
        tries.append(
            LimitTryView(threshold_text=f"{at.operator} {at.threshold}", newly_failing=failing)
        )
    return LimitRuleView(rule_id=rule.rule_id, cases=len(figures), tries=tries)
