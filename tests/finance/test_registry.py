"""Tests for kernel.finance.registry, the FormulaPort implementation (T-REG-xx, T-DSCR-xx,
T-PRO-xx, T-CAP-xx), and numeric.ensure_int_in_range (T-NUM-29..31).

Expected values are worked by hand (finance_design.md 2.3-2.5) or, for the amortisation
schedules, with exact fractions independent of the code under test.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError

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
from saakshya.contracts.ports import FormulaPort
from saakshya.kernel.finance.numeric import (
    FinanceInputError,
    Inconclusive,
    InconclusiveReason,
    ensure_int_in_range,
)
from saakshya.kernel.finance.registry import (
    FORMULAS,
    FirstYearService,
    KernelFormulaPort,
    calc,
    dscr_proforma,
    first_year_service,
    proforma_dscr_request,
)

pytestmark = pytest.mark.unit

R = InconclusiveReason
LAKH = 100_000 * 100  # one lakh rupees in paise


def ok(result: FormulaResult) -> str:
    assert result.status == "OK" and result.reason is None
    assert result.value_text is not None
    return result.value_text


def inconclusive(result: FormulaResult) -> str:
    assert result.status == "INCONCLUSIVE" and result.value_text is None
    assert result.reason is not None
    return result.reason


# ------------------------------------------------------------------------------ amortisation


def test_t_reg_01_emi_amort() -> None:
    # T-AMT-01 A7: Rs 1,00,000 at 12 % for 12 months -> 888,488 paise (888,487.886 rounded up).
    result = calc(EmiAmortReq(principal_paise=LAKH, rate_bps=1200, tenure_months=12))
    assert result == FormulaResult(
        formula_id="EMI_AMORT", formula_version=1, status="OK", value_text="888488", unit="PAISE"
    )


def test_t_reg_02_max_principal_for_emi() -> None:
    # Capacity 12,120.00 at 1 % a month for 1 month -> 12,000.00 (12,120 / 1.01).
    result = calc(MaxPrincipalReq(emi_capacity_paise=1_212_000, rate_bps=1200, tenure_months=1))
    assert (result.formula_id, ok(result), result.unit) == (
        "MAX_PRINCIPAL_FOR_EMI",
        "1200000",
        "PAISE",
    )


def test_t_reg_03_out_of_kernel_range_is_inconclusive_not_an_exception() -> None:
    assert inconclusive(calc(EmiAmortReq(principal_paise=1, rate_bps=6001, tenure_months=12))) == (
        "OUT_OF_RANGE:rate_bps"
    )
    assert inconclusive(
        calc(MaxPrincipalReq(emi_capacity_paise=1, rate_bps=0, tenure_months=361))
    ) == ("OUT_OF_RANGE:tenure_months")


# ------------------------------------------------------------------------------ DSCR


def dscr(pat: int, dep: int, fin: int, principal: int) -> DscrReq:
    return DscrReq(
        profit_after_tax_paise=pat,
        depreciation_paise=dep,
        finance_cost_paise=fin,
        principal_repayment_paise=principal,
    )


BASE = dscr(12 * LAKH, 3 * LAKH, 5 * LAKH, 10 * LAKH)  # T-DSCR-01 inputs


@pytest.mark.parametrize(
    ("req", "expected"),
    [
        (BASE, "1.3333"),  # T-DSCR-01: (12 + 3 + 5) / (5 + 10) = 1.33333
        (dscr(-8 * LAKH, 3 * LAKH, 5 * LAKH, 10 * LAKH), "0.0000"),  # T-DSCR-02: CFADS 0
        (dscr(-10 * LAKH, 3 * LAKH, 5 * LAKH, 10 * LAKH), "-0.1333"),  # T-DSCR-03: negative
        (dscr(12_344_500, 0, 0, 10_000_000), "1.2344"),  # tie 1.23445 -> even 4
        (dscr(12_345_500, 0, 0, 10_000_000), "1.2346"),  # tie 1.23455 -> even 6
    ],
)
def test_t_dscr_01_to_03_hand_worked_values(req: DscrReq, expected: str) -> None:
    result = calc(req)
    assert (result.formula_id, ok(result), result.unit) == ("DSCR", expected, "RATIO")


def test_t_dscr_07_no_debt_is_inconclusive_never_zero_or_infinity() -> None:
    assert inconclusive(calc(dscr(12 * LAKH, 3 * LAKH, 0, 0))) == "ZERO_DENOMINATOR:debt_service"


def test_t_dscr_08_inputs_beyond_kernel_range_are_inconclusive() -> None:
    assert inconclusive(calc(dscr(10**15 + 1, 0, 1, 0))) == "OVERFLOW:dscr_inputs"
    assert inconclusive(calc(dscr(0, 0, 0, 10**15 + 1))) == "OVERFLOW:dscr_inputs"


# ------------------------------------------------------------------------------ DSCR_PROFORMA


def test_t_pro_01_interest_free_loan_for_a_debt_free_applicant() -> None:
    # Rs 12,000 over 24 months at 0 %: EMI 500.00; first year repays 6,000.00 of principal.
    loan = EmiAmortReq(principal_paise=1_200_000, rate_bps=0, tenure_months=24)
    assert first_year_service(loan) == FirstYearService(interest_paise=0, principal_paise=600_000)
    existing = dscr(1_000_000, 0, 0, 0)  # debt-free: DSCR itself is INCONCLUSIVE
    assert inconclusive(calc(existing)) == "ZERO_DENOMINATOR:debt_service"
    # Pro-forma: CFADS 10,000.00 / DS 6,000.00 = 1.66667 -> 1.6667.
    assert proforma_dscr_request(existing, loan) == dscr(1_000_000, 0, 0, 600_000)
    result = dscr_proforma(existing, loan)
    assert (result.formula_id, ok(result), result.unit) == ("DSCR_PROFORMA", "1.6667", "RATIO")


def test_t_pro_02_one_month_loan_keeps_cfads_and_adds_service() -> None:
    # Rs 12,000 at 1 % a month for 1 month: EMI 12,120.00 = interest 120.00 + principal 12,000.00.
    loan = EmiAmortReq(principal_paise=1_200_000, rate_bps=1200, tenure_months=1)
    assert first_year_service(loan) == FirstYearService(12_000, 1_200_000)
    existing = dscr(2_424_000, 0, 0, 0)
    proforma = proforma_dscr_request(existing, loan)
    assert proforma == dscr(2_412_000, 0, 12_000, 1_200_000)  # PAT down, finance cost up
    # CFADS stays 24,240.00; DS = 12,120.00 -> 2.0000.
    assert ok(dscr_proforma(existing, loan)) == "2.0000"
    assert isinstance(proforma, DscrReq)
    assert ok(calc(proforma)) == "2.0000"  # same value through the port (decisions A18)


def test_t_pro_03_existing_debt_plus_new_loan() -> None:
    # BASE (DSCR 1.3333) plus the loan of T-PRO-02: CFADS 20,00,000; DS 15,00,000 + 12,120
    # = 15,12,120 -> 1.32264... -> 1.3226.
    loan = EmiAmortReq(principal_paise=1_200_000, rate_bps=1200, tenure_months=1)
    assert ok(dscr_proforma(BASE, loan)) == "1.3226"


def test_t_pro_04_twelve_month_loan_repays_exactly_its_principal() -> None:
    # Rs 1,00,000 at 12 % for 12 months, EMI 888,488 paise; the last instalment pays only what is
    # left. Exact schedule (independent fractions): interest 661,854.56 -> 661,855 rounded up.
    service = first_year_service(EmiAmortReq(principal_paise=LAKH, rate_bps=1200, tenure_months=12))
    assert service == FirstYearService(interest_paise=661_855, principal_paise=LAKH)


def test_t_pro_05_longer_loan_first_year_is_twelve_instalments() -> None:
    # 24 months: EMI 470,735; first-year interest 946,973 and principal 4,701,848 (each rounded
    # up), which is 12 * EMI + 1 paisa of rounding.
    service = first_year_service(EmiAmortReq(principal_paise=LAKH, rate_bps=1200, tenure_months=24))
    assert service == FirstYearService(946_973, 4_701_848)
    assert 12 * 470_735 <= service.interest_paise + service.principal_paise <= 12 * 470_735 + 1


def test_t_pro_06_bad_proposed_loan_is_inconclusive() -> None:
    loan = EmiAmortReq(principal_paise=1, rate_bps=6001, tenure_months=12)
    assert first_year_service(loan) == Inconclusive(R.OUT_OF_RANGE, "rate_bps")
    assert proforma_dscr_request(BASE, loan) == Inconclusive(R.OUT_OF_RANGE, "rate_bps")
    result = dscr_proforma(BASE, loan)
    assert (result.formula_id, inconclusive(result)) == ("DSCR_PROFORMA", "OUT_OF_RANGE:rate_bps")


# ------------------------------------------------------------------------------ DSCR_EMI_CAPACITY


def cap(cfads: int, existing: int, min_dscr: str) -> DscrEmiCapacityReq:
    return DscrEmiCapacityReq(
        cfads_annual_paise=cfads,
        existing_debt_service_annual_paise=existing,
        min_dscr=Decimal(min_dscr),
    )


def test_t_cap_01_design_note_example() -> None:
    # 20,00,000 / 1.25 = 16,00,000; minus 15,00,000 = 1,00,000 a year; / 12 = 8,333.33 -> 833,333
    # paise, rounded DOWN.
    result = calc(cap(20 * LAKH, 15 * LAKH, "1.25"))
    assert (result.formula_id, ok(result), result.unit) == ("DSCR_EMI_CAPACITY", "833333", "PAISE")


def test_t_cap_02_no_room_gives_zero_not_an_error() -> None:
    assert ok(calc(cap(20 * LAKH, 17 * LAKH, "1.25"))) == "0"  # 16 L - 17 L < 0
    assert ok(calc(cap(-5 * LAKH, 0, "1.25"))) == "0"  # negative CFADS
    assert ok(calc(cap(100, 0, "3"))) == "2"  # 100 / 3 / 12 = 2.78 -> 2 (exact, then down)
    assert ok(calc(cap(1200, 0, "10"))) == "10"  # upper bound of min_dscr allowed


@pytest.mark.parametrize(
    ("min_dscr", "reason"),
    [
        ("0", "OUT_OF_RANGE:min_dscr"),
        ("-1", "OUT_OF_RANGE:min_dscr"),
        ("10.0001", "OUT_OF_RANGE:min_dscr"),
    ],
)
def test_t_cap_03_min_dscr_out_of_range(min_dscr: str, reason: str) -> None:
    assert inconclusive(calc(cap(20 * LAKH, 15 * LAKH, min_dscr))) == reason


def test_t_cap_05_non_finite_min_dscr_without_validation() -> None:
    # The contract rejects NaN; an object built without validation is still caught, not used.
    req = DscrEmiCapacityReq.model_construct(
        cfads_annual_paise=1, existing_debt_service_annual_paise=0, min_dscr=Decimal("NaN")
    )
    assert inconclusive(calc(req)) == "NON_FINITE:min_dscr"


def test_t_cap_04_amounts_beyond_kernel_range() -> None:
    assert inconclusive(calc(cap(10**15 + 1, 0, "1.25"))) == "OUT_OF_RANGE:cfads_annual_paise"
    assert inconclusive(calc(cap(1, 10**15 + 1, "1.25"))) == (
        "OUT_OF_RANGE:existing_debt_service_annual_paise"
    )


# ------------------------------------------------------------------------------ SAFE_DIV, BPS_TO_RATIO


@pytest.mark.parametrize(
    ("numerator", "denominator", "places", "expected"),
    [
        (1, 3, 4, "0.3333"),
        (2, 3, 4, "0.6667"),
        (5, 2, 0, "2"),  # 2.5 -> half-even 2
        (7, 2, 0, "4"),  # 3.5 -> half-even 4
        (Decimal("1.5"), Decimal("0.5"), 2, "3.00"),
        (-1, 8, 3, "-0.125"),
    ],
)
def test_t_reg_04_safe_div(
    numerator: int | Decimal, denominator: int | Decimal, places: int, expected: str
) -> None:
    result = calc(SafeDivReq(numerator=numerator, denominator=denominator, places=places))
    assert (result.formula_id, ok(result), result.unit) == ("SAFE_DIV", expected, "RATIO")


def test_t_reg_05_safe_div_failures() -> None:
    assert (
        inconclusive(calc(SafeDivReq(numerator=1, denominator=0, places=4))) == "ZERO_DENOMINATOR"
    )
    assert (
        inconclusive(calc(SafeDivReq(numerator=1, denominator=3, places=21)))
        == "OUT_OF_RANGE:places"
    )


@pytest.mark.parametrize(
    ("bps", "expected"), [(1000, "0.1000"), (125, "0.0125"), (-250, "-0.0250"), (0, "0.0000")]
)
def test_t_reg_06_bps_to_ratio(bps: int, expected: str) -> None:
    result = calc(BpsToRatioReq(bps=bps))
    assert (result.formula_id, ok(result), result.unit) == ("BPS_TO_RATIO", expected, "RATIO")


def test_t_reg_07_bps_beyond_kernel_range_is_inconclusive() -> None:
    assert inconclusive(calc(BpsToRatioReq(bps=10**12 + 1))) == "OUT_OF_RANGE:bps"


# ------------------------------------------------------------------------------ the port and the types


def test_t_reg_08_port_dispatches_the_discriminated_union() -> None:
    port: FormulaPort = KernelFormulaPort()  # mypy checks the Protocol
    adapter: TypeAdapter[Any] = TypeAdapter(FormulaRequest)
    payloads: list[tuple[dict[str, Any], str]] = [
        (
            {
                "formula_id": "EMI_AMORT",
                "principal_paise": LAKH,
                "rate_bps": 1200,
                "tenure_months": 12,
            },
            "888488",
        ),
        (
            {
                "formula_id": "DSCR",
                "profit_after_tax_paise": 12 * LAKH,
                "depreciation_paise": 3 * LAKH,
                "finance_cost_paise": 5 * LAKH,
                "principal_repayment_paise": 10 * LAKH,
            },
            "1.3333",
        ),
        ({"formula_id": "BPS_TO_RATIO", "bps": 1000}, "0.1000"),
    ]
    for payload, expected in payloads:
        assert ok(port.calc(adapter.validate_python(payload))) == expected


@pytest.mark.parametrize(
    "fields",
    [
        {"principal_rupees": 100_000, "rate_bps": 1200, "tenure_months": 12},  # rupees by name
        {"principal_paise": Decimal("100000.50"), "rate_bps": 1200, "tenure_months": 12},
        {"principal_paise": "1,00,000", "rate_bps": 1200, "tenure_months": 12},
        {"principal_paise": 0, "rate_bps": 1200, "tenure_months": 12},
    ],
)
def test_t_reg_09_a_rupee_value_cannot_enter_a_paise_field(fields: dict[str, Any]) -> None:
    # Amount fields are ``*_paise: int`` and extra fields are forbidden: a rupee amount under
    # another name, a fractional amount or a formatted string is rejected before calc runs.
    with pytest.raises(ValidationError):
        EmiAmortReq.model_validate(fields)


def test_t_reg_10_catalogue_is_complete_consistent_and_read_only() -> None:
    contract_ids = {
        "EMI_AMORT",
        "MAX_PRINCIPAL_FOR_EMI",
        "DSCR",
        "DSCR_EMI_CAPACITY",
        "SAFE_DIV",
        "BPS_TO_RATIO",
    }
    assert set(FORMULAS) == contract_ids | {"DSCR_PROFORMA"}
    for formula_id, spec in FORMULAS.items():
        assert (spec.formula_id, spec.version) == (formula_id, 1)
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
