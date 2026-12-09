"""Round-trip and invalid-example tests for metrics.py (CCR-003 item 5, CCR-004 item 2)."""

from __future__ import annotations

from decimal import Decimal

import pytest

from saakshya.contracts.enums import AgentName, FactBasis, MetricStatus
from saakshya.contracts.ids import make_ev_id
from saakshya.contracts.metrics import Metric
from saakshya.contracts.period import Period

pytestmark = pytest.mark.unit

_METRIC_ID = "55555555-5555-5555-5555-555555555555"
_EV_ID = make_ev_id("e" * 64, "T", 0, 0)
_FY = Period(kind="FY", start="2026-04-01", end="2027-03-31", label="FY2026-27")


def _metric(**overrides: object) -> Metric:
    fields: dict[str, object] = {
        "metric_id": _METRIC_ID,
        "code": "DSCR",
        "value": Decimal("1.4100"),
        "unit": "RATIO",
        "formula_id": "DSCR_V1",
        "formula_version": 1,
        "input_ev_ids": (_EV_ID,),
        "period": _FY,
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


def test_metric_inconclusive_requires_none_value_and_reason() -> None:
    m = _metric(
        status=MetricStatus.INCONCLUSIVE,
        value=None,
        inconclusive_reason="ZERO_DENOMINATOR",
        formula_id=None,
        formula_version=None,
        input_ev_ids=(),
    )
    assert m.basis == FactBasis.CALCULATED
    assert m.status == MetricStatus.INCONCLUSIVE
    assert m.value is None


def test_metric_inconclusive_without_reason_is_rejected() -> None:
    with pytest.raises(ValueError, match="inconclusive_reason"):
        _metric(status=MetricStatus.INCONCLUSIVE, value=None, formula_id=None, input_ev_ids=())


def test_metric_inconclusive_with_a_value_is_rejected() -> None:
    with pytest.raises(ValueError, match="value=None"):
        _metric(status=MetricStatus.INCONCLUSIVE, inconclusive_reason="MISSING_INPUT")


def test_metric_ok_with_inconclusive_reason_is_rejected() -> None:
    with pytest.raises(ValueError, match="inconclusive_reason is set"):
        _metric(inconclusive_reason="MISSING_INPUT")


@pytest.mark.parametrize("reason", ["NEGATIVE_INPUT", "OVERFLOW", "NON_FINITE", "OUT_OF_RANGE"])
def test_metric_inconclusive_accepts_contracts_0_2_3_reasons(reason: str) -> None:
    m = _metric(
        status=MetricStatus.INCONCLUSIVE,
        value=None,
        inconclusive_reason=reason,
        formula_id=None,
        formula_version=None,
        input_ev_ids=(),
    )
    assert m.inconclusive_reason == reason


def test_metric_inconclusive_rejects_multiple_candidates() -> None:
    """Rejected per the corrected N2 (CCR-003-004-supplement.md): a multi-candidate selection
    is a scorecard-level MISSING fact, not a kernel-level Metric.inconclusive_reason value."""
    with pytest.raises(ValueError):
        _metric(
            status=MetricStatus.INCONCLUSIVE,
            value=None,
            inconclusive_reason="MULTIPLE_CANDIDATES",
            formula_id=None,
            formula_version=None,
            input_ev_ids=(),
        )


def test_metric_ok_with_none_value_is_rejected() -> None:
    with pytest.raises(ValueError, match="value is None only"):
        _metric(value=None, inconclusive_reason=None)


def test_ratio_metric_rejects_more_than_4_decimal_places() -> None:
    with pytest.raises(ValueError, match="4 decimal places"):
        _metric(value=Decimal("1.41234"))


def test_bool_metric_accepts_0_and_1() -> None:
    zero = _metric(code="KYC_MATCH", unit="BOOL", value=0)
    one = _metric(code="KYC_MATCH", unit="BOOL", value=1)
    assert zero.value == 0
    assert one.value == 1


@pytest.mark.parametrize("bad_value", [2, -1, True, False])
def test_bool_metric_rejects_non_0_1_or_bool(bad_value: object) -> None:
    with pytest.raises(ValueError, match="BOOL"):
        _metric(code="KYC_MATCH", unit="BOOL", value=bad_value)


def test_related_finding_ids_round_trip() -> None:
    m = _metric(
        related_finding_ids=("66666666-6666-6666-6666-666666666666",),
    )
    restored = Metric.model_validate_json(m.model_dump_json())
    assert restored.related_finding_ids == m.related_finding_ids


@pytest.mark.parametrize("code", ["CFADS_ANNUAL", "DEBT_SERVICE_ANNUAL"])
def test_ccr_006_cfads_and_debt_service_are_registered_signed_paise_fy_metrics(code: str) -> None:
    metric = _metric(code=code, value=200_000_000, unit="PAISE", formula_id=f"{code}_V1")
    assert Metric.model_validate_json(metric.model_dump_json()) == metric
    assert _metric(code=code, value=-5, unit="PAISE", formula_id=f"{code}_V1").value == -5
