"""Tests for kernel.finance.registry (T-REG-xx) and numeric.ensure_int_in_range (T-NUM-29..31)."""

from __future__ import annotations

import pytest

from saakshya.kernel.finance import registry
from saakshya.kernel.finance.numeric import (
    FinanceInputError,
    Inconclusive,
    InconclusiveReason,
    ensure_int_in_range,
)
from saakshya.kernel.finance.registry import FORMULAS, FormulaResult, calc

pytestmark = pytest.mark.unit

R = InconclusiveReason


def test_t_reg_01_calc_emi_ok() -> None:
    # Same loan as T-AMT-01 A7: Rs 1,00,000 at 12 % for 12 months -> 888,488 paise.
    result = calc(
        "EMI_AMORT", {"principal_paise": 10_000_000, "rate_bps": 1200, "tenure_months": 12}
    )
    assert result == FormulaResult("EMI_AMORT", 1, "OK", "888488", "PAISE", None)


def test_t_reg_02_calc_max_principal_ok() -> None:
    result = calc(
        "MAX_PRINCIPAL_FOR_EMI",
        {"emi_capacity_paise": 1_212_000, "rate_bps": 1200, "tenure_months": 1},
    )
    assert result.status == "OK"
    assert result.value_text == "1200000"


def test_t_reg_03_inconclusive_carries_reason_and_no_value() -> None:
    result = calc("EMI_AMORT", {"principal_paise": 100, "rate_bps": 1200, "tenure_months": 0})
    assert result == FormulaResult(
        "EMI_AMORT", 1, "INCONCLUSIVE", None, "PAISE", "OUT_OF_RANGE:tenure_months"
    )


def test_t_reg_04_reason_without_detail() -> None:
    spec = FORMULAS["EMI_AMORT"]
    result = registry._to_result(spec, Inconclusive(R.NON_FINITE))
    assert result.reason == "NON_FINITE"
    assert result.value_text is None


def test_t_reg_05_unknown_formula_is_programmer_error() -> None:
    with pytest.raises(FinanceInputError, match="unknown formula"):
        calc("EMI", {})


@pytest.mark.parametrize(
    "inputs",
    [
        {"principal_paise": 1, "rate_bps": 1},  # missing tenure
        {"principal_paise": 1, "rate_bps": 1, "tenure_months": 1, "extra": 2},  # unexpected key
        {"principal": 1, "rate_bps": 1, "tenure_months": 1},  # wrong name
    ],
)
def test_t_reg_06_input_name_mismatch_is_programmer_error(inputs: dict[str, int]) -> None:
    with pytest.raises(FinanceInputError, match="inputs mismatch"):
        calc("EMI_AMORT", inputs)


def test_t_reg_07_registry_ids_are_consistent_and_read_only() -> None:
    for formula_id, spec in FORMULAS.items():
        assert spec.formula_id == formula_id
        assert spec.version == 1
    with pytest.raises(TypeError):
        FORMULAS["X"] = FORMULAS["EMI_AMORT"]  # type: ignore[index]


# ------------------------------------------------------------------------------ ensure_int_in_range


def test_t_num_29_int_in_range_accepts_bounds() -> None:
    assert ensure_int_in_range(1, "n", 1, 360) == 1
    assert ensure_int_in_range(360, "n", 1, 360) == 360
    assert ensure_int_in_range(-5, "x", -10, 10) == -5  # negative allowed when low < 0


def test_t_num_30_int_in_range_failures() -> None:
    assert ensure_int_in_range(None, "n", 1, 360) == Inconclusive(R.MISSING_INPUT, "n")
    assert ensure_int_in_range(-1, "n", 1, 360) == Inconclusive(R.NEGATIVE_INPUT, "n")
    assert ensure_int_in_range(0, "n", 1, 360) == Inconclusive(R.OUT_OF_RANGE, "n")
    assert ensure_int_in_range(361, "n", 1, 360) == Inconclusive(R.OUT_OF_RANGE, "n")
    assert ensure_int_in_range(-11, "x", -10, 10) == Inconclusive(R.OUT_OF_RANGE, "x")


def test_t_num_31_int_in_range_programmer_errors() -> None:
    with pytest.raises(FinanceInputError):
        ensure_int_in_range(True, "n", 0, 1)
    with pytest.raises(FinanceInputError):
        ensure_int_in_range(5, "n", 10, 1)  # low > high
