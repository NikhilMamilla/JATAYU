"""The rules, the score and the loan settings the worker uses, for the "How it works" screen. A read only.

It loads the same two files, through the same checks, as the worker does when it starts (`orchestrator.main.prepare`),
so the screen can never describe other rules than the ones that decide. Nothing here is per case.
"""

from __future__ import annotations

from saakshya.api.errors import ApiError
from saakshya.api.schemas import (
    EngineBandView,
    EngineCapView,
    EngineCardView,
    EngineFactorView,
    EngineGradeView,
    EngineRuleView,
    EngineView,
)
from saakshya.kernel.policy.schema import PolicyRule
from saakshya.kernel.scoring.schema import Card
from saakshya.orchestrator import main


def _text(value: object) -> str:
    if isinstance(value, tuple | list | frozenset | set):
        return "[" + ", ".join(sorted(str(v) for v in value)) + "]"
    return str(value)


def _rule(rule: PolicyRule) -> EngineRuleView:
    limit = (
        str(rule.operator) if rule.threshold is None else f"{rule.operator} {_text(rule.threshold)}"
    )
    return EngineRuleView(
        rule_id=rule.rule_id,
        rule_kind=rule.kind.value,
        threshold_text=limit,
        blocks_when_unknown=rule.on_unknown.value == "FAIL",
        clause_ref=rule.clause_ref,
        reason=rule.rationale,
    )


def _card(card: Card) -> EngineCardView:
    return EngineCardView(
        card_id=card.id,
        best_grade=card.best_grade,
        factors=[
            EngineFactorView(
                factor_code=f.id,
                max_points=f.max_points,
                reason=f.rationale,
                bands=[
                    EngineBandView(
                        from_text=None if b.from_ is None else str(b.from_),
                        to_text=None if b.to is None else str(b.to),
                        points=b.points,
                    )
                    for b in f.bands
                ],
            )
            for f in card.factors
        ],
    )


def engine_view() -> EngineView:
    try:
        ready = main.prepare()
    except main.StartupRefused as exc:
        raise ApiError("E-SYS-002") from exc  # the worker would refuse to start on these files too
    policy, score = ready.bundle, ready.scorecard.loaded.scorecard
    return EngineView(
        policy_id=policy.policy_id,
        policy_version=policy.version,
        rules=[_rule(r) for r in policy.rules],
        rate_bps_by_grade=dict(policy.pricing),
        tenures_months=list(policy.structuring.tenure_options_months),
        min_loan_paise=policy.structuring.min_ticket_paise,
        scorecard_version=score.version,
        min_scored_weight_pct=score.min_scored_weight_pct,
        grades=[EngineGradeView(grade=g.grade, min_points=g.min_points) for g in score.grades],
        caps=[
            EngineCapView(cap_code=k.code, capped_at=k.cap, reason=k.rationale)
            for k in score.knockouts
        ],
        cards=[_card(score.standard), _card(score.thin_file)],
        synthetic=policy.synthetic,
    )
