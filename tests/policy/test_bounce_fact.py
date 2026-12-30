"""K1: `BOUNCE_COUNT` is a fact only when the metric is OK, that is 6 full months with no holes.

The rule says "at most 3 returned cheques in 6 months". A count taken over 3 months says nothing
about the other 3, so a PARTIAL or INCONCLUSIVE count gives no fact. `POL-BNC-001` is HARD with
`on_unknown: FAIL`, so it comes out UNKNOWN and blocks approval until 6 months are given."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest
from tests.orchestrator.conftest import FakeClock  # noqa: F401  (fixture parity with the folder)

from saakshya.agents.policy.case_facts import BOUNCE_METRIC, build_pre_structuring_facts
from saakshya.contracts.enums import AgentName, MetricStatus
from saakshya.contracts.ids import CaseId
from saakshya.contracts.metrics import Metric
from saakshya.contracts.period import Period
from saakshya.kernel.policy import PolicyBundle, evaluate
from saakshya.kernel.policy.schema import Outcome, PolicyStage

pytestmark = pytest.mark.unit

CASE = CaseId("CASE-0000000001")
EV = "ev:ABCDEF:T:p001:r001"
SIX = Period(kind="RANGE", start="2026-01-01", end="2026-06-30", label="2026-01-01..2026-06-30")
THREE = Period(kind="RANGE", start="2026-04-01", end="2026-06-30", label="2026-04-01..2026-06-30")


class _Reader:
    def __init__(self, metrics: tuple[Metric, ...]) -> None:
        self._metrics = metrics

    def metrics(self) -> tuple[Metric, ...]:
        return self._metrics

    def get_risk_assessment(self, case_id: object, run_no: int) -> None:
        return None

    def __getattr__(self, name: str) -> Any:
        return lambda *a, **k: ()


def bounce(count: int | None, status: MetricStatus, period: Period = SIX) -> Metric:
    inconclusive = status is MetricStatus.INCONCLUSIVE
    return Metric(
        metric_id="METRIC-BNC-1",
        code=BOUNCE_METRIC,
        value=None if inconclusive else count,
        unit="COUNT",
        formula_id=None if inconclusive else "bounce_count",
        formula_version=None if inconclusive else 1,
        input_ev_ids=() if inconclusive else (EV,),
        period=period,
        status=status,
        inconclusive_reason="MISSING_INPUT" if inconclusive else None,
        agent=AgentName.CASH_FLOW,
        run_no=1,
    )


def facts_for(*metrics: Metric) -> dict[str, Any]:
    facts, _ = build_pre_structuring_facts(_Reader(metrics), CASE, 1, date(2026, 12, 17))  # type: ignore[arg-type]
    return facts


def outcome(shipped: PolicyBundle, *metrics: Metric) -> Outcome:
    facts, ev = build_pre_structuring_facts(_Reader(metrics), CASE, 1, date(2026, 12, 17))  # type: ignore[arg-type]
    results = evaluate(shipped, facts, ev, PolicyStage.PRE_STRUCTURING)
    return next(r.outcome for r in results if r.rule_id == "POL-BNC-001")


def test_k1_a_count_over_only_three_months_gives_no_fact() -> None:
    assert "BOUNCE_COUNT" not in facts_for(bounce(0, MetricStatus.PARTIAL, THREE))


def test_k1_a_count_with_a_missing_month_gives_no_fact() -> None:
    assert "BOUNCE_COUNT" not in facts_for(bounce(1, MetricStatus.PARTIAL))


def test_k1_an_inconclusive_count_gives_no_fact() -> None:
    assert "BOUNCE_COUNT" not in facts_for(bounce(None, MetricStatus.INCONCLUSIVE))


@pytest.mark.parametrize("count", [0, 3, 4, 40])
def test_k1_six_full_months_give_the_fact_unchanged(count: int) -> None:
    assert facts_for(bounce(count, MetricStatus.OK))["BOUNCE_COUNT"] == count


@pytest.mark.parametrize(
    ("count", "expected"),
    [(0, Outcome.PASS), (3, Outcome.PASS), (4, Outcome.FAIL)],
)
def test_k1_six_full_months_pass_or_fail_at_the_limit(
    shipped: PolicyBundle, count: int, expected: Outcome
) -> None:
    assert outcome(shipped, bounce(count, MetricStatus.OK)) is expected


@pytest.mark.parametrize("count", [0, 3, 4])
def test_k1_three_months_are_unknown_whatever_the_count(shipped: PolicyBundle, count: int) -> None:
    assert outcome(shipped, bounce(count, MetricStatus.PARTIAL, THREE)) is Outcome.UNKNOWN


def test_k1_no_metric_at_all_is_unknown(shipped: PolicyBundle) -> None:
    assert outcome(shipped) is Outcome.UNKNOWN


def test_k1_the_rule_is_hard_and_an_unknown_fails_it(shipped: PolicyBundle) -> None:
    """Why UNKNOWN blocks: the shipped rule is HARD and `on_unknown` is FAIL."""
    rule = next(r for r in shipped.rules if r.rule_id == "POL-BNC-001")
    assert rule.kind.value == "HARD"
    assert rule.on_unknown.value == "FAIL"
