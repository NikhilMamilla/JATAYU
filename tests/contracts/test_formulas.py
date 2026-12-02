"""Round-trip and invalid-example tests for formulas.py (CCR-003 item 9)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from pydantic import TypeAdapter

from saakshya.contracts.formulas import (
    BpsToRatioReq,
    DscrEmiCapacityReq,
    DscrReq,
    EmiAmortReq,
    FormulaRequest,
    FormulaResult,
    MaxPrincipalReq,
    SafeDivReq,
)

pytestmark = pytest.mark.unit

_request_adapter: TypeAdapter[FormulaRequest] = TypeAdapter(FormulaRequest)


def test_emi_amort_req_round_trip() -> None:
    req = EmiAmortReq(principal_paise=1000000, rate_bps=1200, tenure_months=36)
    restored = EmiAmortReq.model_validate_json(req.model_dump_json())
    assert restored == req


def test_discriminated_union_dispatches_on_formula_id() -> None:
    parsed = _request_adapter.validate_python(
        {
            "formula_id": "MAX_PRINCIPAL_FOR_EMI",
            "emi_capacity_paise": 1,
            "rate_bps": 1,
            "tenure_months": 1,
        }
    )
    assert isinstance(parsed, MaxPrincipalReq)


def test_dscr_req_round_trip() -> None:
    req = DscrReq(
        profit_after_tax_paise=100,
        depreciation_paise=10,
        finance_cost_paise=5,
        principal_repayment_paise=20,
    )
    restored = DscrReq.model_validate_json(req.model_dump_json())
    assert restored == req


def test_dscr_emi_capacity_req_round_trip() -> None:
    req = DscrEmiCapacityReq(
        cfads_annual_paise=1000,
        existing_debt_service_annual_paise=100,
        min_dscr=Decimal("1.25"),
    )
    restored = DscrEmiCapacityReq.model_validate_json(req.model_dump_json())
    assert restored == req


def test_safe_div_req_accepts_int_or_decimal() -> None:
    req = SafeDivReq(numerator=10, denominator=Decimal("2.5"), places=2)
    assert req.places == 2


def test_bps_to_ratio_req_round_trip() -> None:
    req = BpsToRatioReq(bps=1250)
    restored = BpsToRatioReq.model_validate_json(req.model_dump_json())
    assert restored == req


def test_formula_result_ok_round_trip() -> None:
    result = FormulaResult(
        formula_id="EMI_AMORT", formula_version=1, status="OK", value_text="41666", unit="PAISE"
    )
    restored = FormulaResult.model_validate_json(result.model_dump_json())
    assert restored == result


def test_formula_result_inconclusive_requires_no_value_and_a_reason() -> None:
    result = FormulaResult(
        formula_id="DSCR",
        formula_version=1,
        status="INCONCLUSIVE",
        value_text=None,
        unit="RATIO",
        reason="zero denominator",
    )
    assert result.value_text is None


def test_formula_result_inconclusive_with_value_rejected() -> None:
    with pytest.raises(ValueError, match="value_text=None"):
        FormulaResult(
            formula_id="DSCR",
            formula_version=1,
            status="INCONCLUSIVE",
            value_text="1.0",
            unit="RATIO",
            reason="x",
        )


def test_formula_result_inconclusive_without_reason_rejected() -> None:
    with pytest.raises(ValueError, match="requires a reason"):
        FormulaResult(formula_id="DSCR", formula_version=1, status="INCONCLUSIVE", unit="RATIO")


def test_formula_result_ok_without_value_rejected() -> None:
    with pytest.raises(ValueError, match="value_text is None only"):
        FormulaResult(formula_id="DSCR", formula_version=1, status="OK", unit="RATIO")


def test_formula_result_ok_with_reason_rejected() -> None:
    with pytest.raises(ValueError, match="reason is set only"):
        FormulaResult(
            formula_id="DSCR",
            formula_version=1,
            status="OK",
            value_text="1.0",
            unit="RATIO",
            reason="x",
        )
