"""Tests for the F4 narration rules: EMI (with SIP/insurance veto), salary, GST payment (T-NAR-06..08)."""

from __future__ import annotations

import pytest

from saakshya.kernel.finance import narration as n

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("NACH DR HDFC LOAN", True),
        ("EMI 5/36 BAJAJ FIN", True),
        ("LOAN REPAYMENT TL 7781", True),
        ("ECS DR LOAN A/C 4410", True),
        ("INSTALLMENT 7 OF 24", True),
        ("TERM LOAN INST 0091", True),
        ("EMILY STORES", False),  # word boundary
        ("PREMIUM CHEMICALS", False),
        ("NACH DR ICICI PRU MF SIP", False),  # mandate debit for a SIP: vetoed
        ("NACH DR LIC PREMIUM", False),  # insurance premium: vetoed
        ("ECS DR INSURANCE PREMIUM", False),
        ("LOAN DISB TL 778812", False),  # a disbursal is not an instalment
    ],
)
def test_t_nar_06_emi_rule_and_veto(text: str, expected: bool) -> None:
    assert n.is_emi(text) is expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("SALARY NOV 2026", True),
        ("SAL CR NOV", True),
        ("PAYROLL ACME TECH", True),
        ("SAL FOR OCT", True),
        ("STIPEND DEC", True),
        ("SALARYPRO SOFTWARE", False),
        ("SAL ENTERPRISES", False),
        ("SALE PROCEEDS", False),
        ("SALES NOV", False),
        ("SALMAN KHAN", False),
    ],
)
def test_t_nar_07_salary_rule(text: str, expected: bool) -> None:
    assert n.matches(n.SALARY, text) is expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("GST PMT CPIN 24071200", True),
        ("GSTN CHALLAN 7781", True),
        ("CBIC GST 0912", True),
        ("GSTPMT 445", True),
        ("AGASTYA TRADERS", False),
        ("GSTR FILING FEES CA", False),
        ("GST REFUND CR", False),
        ("GUEST HOUSE", False),
    ],
)
def test_t_nar_08_gst_payment_rule(text: str, expected: bool) -> None:
    assert n.matches(n.GST_PAYMENT, text) is expected
