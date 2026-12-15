"""T-POL-110..: `INFLOW_CONCENTRATION` is read from Cash-Flow's metric (R-SW-10, ruling of Nikhil).

A fact only when exactly one row exists and it is OK, unit RATIO, period kind RANGE, written by
Cash-Flow, and a Decimal in 0..1 (the contract already refuses NaN and infinity). Every other
case gives no fact, so `POL-CON-001` (SOFT, on_unknown WARN) is UNKNOWN. The value is passed
unchanged: no rounding."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from saakshya.agents.policy.case_facts import build_pre_structuring_facts
from saakshya.contracts.enums import AgentName, MetricStatus
from saakshya.contracts.ids import CaseId
from saakshya.contracts.metrics import Metric
from saakshya.contracts.period import Period
from saakshya.kernel.policy import PolicyBundle, evaluate
from saakshya.kernel.policy.schema import Outcome, PolicyStage

pytestmark = pytest.mark.unit

CASE = CaseId("CASE-0000000001")
EV_A = "ev:ABCDEF:T:p001:r001"
EV_B = "ev:ABCDEF:T:p001:r002"
RANGE = Period(kind="RANGE", start="2025-10-01", end="2026-03-31", label="2025-10-01..2026-03-31")
MONTH = Period(kind="MONTH", start="2026-03-01", end="2026-03-31", label="2026-03")


class _Reader:
    def __init__(self, metrics: tuple[Metric, ...]) -> None:
        self._metrics = metrics

    def metrics(self) -> tuple[Metric, ...]:
        return self._metrics

    def get_risk_assessment(self, case_id: object, run_no: int) -> None:
        return None

    def __getattr__(self, name: str) -> Any:
        return lambda *a, **k: ()


def metric(
    value: Any = Decimal("0.4200"),
    *,
    status: MetricStatus = MetricStatus.OK,
    unit: str = "RATIO",
    period: Period = RANGE,
    agent: AgentName = AgentName.CASH_FLOW,
    mid: str = "METRIC-CON-1",
    code: str = "INFLOW_CONCENTRATION",
) -> Metric:
    inconclusive = status is MetricStatus.INCONCLUSIVE
    return Metric(
        metric_id=mid,
        code=code,
        value=None if inconclusive else value,
        unit=unit,  # type: ignore[arg-type]
        formula_id=None if inconclusive else "inflow_concentration",
        formula_version=None if inconclusive else 1,
        input_ev_ids=() if inconclusive else (EV_A, EV_B),
        period=period,
        status=status,
        inconclusive_reason="MISSING_INPUT" if inconclusive else None,
        agent=agent,
        run_no=1,
    )


def facts_for(*metrics: Metric) -> tuple[dict[str, Any], dict[str, tuple[str, ...]]]:
    return build_pre_structuring_facts(_Reader(metrics), CASE, 1, date(2026, 12, 17))  # type: ignore[arg-type]


def test_t_pol_110_a_ratio_metric_gives_the_fact_unchanged_with_its_evidence() -> None:
    facts, ev = facts_for(metric(Decimal("0.4200")))
    assert facts["INFLOW_CONCENTRATION"] == Decimal("0.4200")
    assert str(facts["INFLOW_CONCENTRATION"]) == "0.4200"  # four places kept, nothing rounded
    assert type(facts["INFLOW_CONCENTRATION"]) is Decimal
    assert ev["INFLOW_CONCENTRATION"] == (EV_A, EV_B)


@pytest.mark.parametrize(
    "case",
    [
        pytest.param({"status": MetricStatus.INCONCLUSIVE}, id="inconclusive"),
        pytest.param({"status": MetricStatus.PARTIAL}, id="partial"),
        pytest.param({"unit": "BPS", "value": Decimal("0.4200")}, id="wrong-unit-bps"),
        pytest.param({"unit": "PAISE", "value": Decimal("0.4200")}, id="wrong-unit-paise"),
        pytest.param({"period": MONTH}, id="month-period"),
        pytest.param({"agent": AgentName.FRAUD}, id="written-by-another-agent"),
        pytest.param({"value": Decimal("-0.0001")}, id="negative"),
        pytest.param({"value": Decimal("1.0001")}, id="above-one"),
    ],
)
def test_t_pol_111_every_other_case_gives_no_fact(case: dict[str, Any]) -> None:
    facts, ev = facts_for(metric(**case))
    assert "INFLOW_CONCENTRATION" not in facts and "INFLOW_CONCENTRATION" not in ev


def test_t_pol_112_a_value_that_is_not_a_decimal_gives_no_fact() -> None:
    """The contract may allow an int in a RATIO metric; the rule's threshold is a Decimal ratio."""
    for value in (1, 0):
        facts, _ = facts_for(metric(value))
        assert "INFLOW_CONCENTRATION" not in facts


def test_t_pol_113_two_rows_give_no_fact_even_when_they_agree() -> None:
    same = (metric(mid="METRIC-CON-1"), metric(mid="METRIC-CON-2"))
    assert "INFLOW_CONCENTRATION" not in facts_for(*same)[0]
    mixed = (metric(mid="METRIC-CON-1"), metric(Decimal("0.9000"), mid="METRIC-CON-2"))
    assert "INFLOW_CONCENTRATION" not in facts_for(*mixed)[0]


def test_t_pol_114_no_row_and_other_metrics_give_no_fact() -> None:
    assert "INFLOW_CONCENTRATION" not in facts_for()[0]
    other = metric(code="CASH_DEPOSIT_SHARE", unit="BPS", value=2500)
    assert "INFLOW_CONCENTRATION" not in facts_for(other)[0]


def test_t_pol_115_the_other_facts_are_unchanged_by_the_new_one() -> None:
    without, _ = facts_for()
    with_fact, _ = facts_for(metric())
    assert {k: v for k, v in with_fact.items() if k != "INFLOW_CONCENTRATION"} == without


def _con(shipped: PolicyBundle, facts: dict[str, Any], ev: dict[str, tuple[str, ...]]) -> Outcome:
    results = evaluate(shipped, facts, ev, PolicyStage.PRE_STRUCTURING)
    return next(r.outcome for r in results if r.rule_id == "POL-CON-001")


@pytest.mark.parametrize(
    ("value", "outcome"),
    [
        ("0.0000", Outcome.PASS),
        ("0.4999", Outcome.PASS),
        ("0.5000", Outcome.PASS),  # LTE: exactly the threshold passes
        ("0.5001", Outcome.FAIL),
        ("1.0000", Outcome.FAIL),
    ],
)
def test_t_pol_116_the_real_engine_passes_at_half_and_fails_above(
    shipped: PolicyBundle, value: str, outcome: Outcome
) -> None:
    facts, ev = facts_for(metric(Decimal(value)))
    assert _con(shipped, facts, ev) is outcome


def test_t_pol_117_with_no_fact_the_rule_is_unknown_and_soft_so_it_warns(
    shipped: PolicyBundle,
) -> None:
    facts, ev = facts_for(metric(status=MetricStatus.INCONCLUSIVE))
    assert _con(shipped, facts, ev) is Outcome.UNKNOWN
