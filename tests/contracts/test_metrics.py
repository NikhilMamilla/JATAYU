"""Round-trip and invalid-example tests for metrics.py."""

from __future__ import annotations

from decimal import Decimal

import pytest

from saakshya.contracts.enums import AgentName, FactBasis, MetricStatus
from saakshya.contracts.ids import make_ev_id
from saakshya.contracts.metrics import Metric

pytestmark = pytest.mark.unit

_METRIC_ID = "55555555-5555-5555-5555-555555555555"
_EV_ID = make_ev_id("e" * 64, "T", 0, 0)


def _metric(**overrides: object) -> Metric:
    fields: dict[str, object] = {
        "metric_id": _METRIC_ID,
        "code": "DSCR",
        "value": Decimal("1.4100"),
        "unit": "RATIO",
        "formula_id": "DSCR_V1",
        "formula_version": 1,
        "input_ev_ids": (_EV_ID,),
        "period": "FY2026-27",
        "status": MetricStatus.OK,
        "agent": AgentName.CASH_FLOW,
        "run_no": 1,
    }
    fields.update(overrides)
    return Metric.model_validate(fields)


def test_metric_round_trip() -> None:
    original = _metric()
    restored = Metric.model_validate_json(original.model_dump_json())
    assert restored == original
    assert '"1.4100"' in original.model_dump_json()


def test_metric_rejects_unknown_code() -> None:
    with pytest.raises(ValueError):
        _metric(code="NOT_A_REAL_METRIC")


def test_metric_calculated_requires_formula_id() -> None:
    with pytest.raises(ValueError):
        _metric(formula_id=None)


def test_metric_calculated_requires_input_ev_ids() -> None:
    with pytest.raises(ValueError):
        _metric(input_ev_ids=())


def test_metric_inconclusive_allows_missing_formula_while_still_calculated_basis() -> None:
    m = _metric(
        status=MetricStatus.INCONCLUSIVE,
        formula_id=None,
        formula_version=None,
        input_ev_ids=(),
    )
    assert m.basis == FactBasis.CALCULATED
    assert m.status == MetricStatus.INCONCLUSIVE
