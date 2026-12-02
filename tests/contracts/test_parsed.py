"""Round-trip and invalid-example tests for parsed.py."""

from __future__ import annotations

import pytest

from saakshya.contracts.parsed import (
    BankStatement,
    BureauReport,
    FinancialStatements,
    GstReturn,
    ItrReturn,
    KycPack,
    LoanApplication,
    UdyamRecord,
)

pytestmark = pytest.mark.unit

_CASE_ID = "11111111-1111-1111-1111-111111111111"
_DOC_ID = "22222222-2222-2222-2222-222222222222"


def test_bank_statement_round_trip() -> None:
    original = BankStatement(
        case_id=_CASE_ID,
        doc_id=_DOC_ID,
        account_identifier="XXXX1234",
        period_start="2026-06-01",
        period_end="2026-11-30",
        opening_balance_paise=100000,
        closing_balance_paise=150000,
        transactions=(),
        balance_check_ok=True,
    )
    restored = BankStatement.model_validate_json(original.model_dump_json())
    assert restored == original


def test_bank_statement_rejects_unknown_field() -> None:
    with pytest.raises(ValueError):
        BankStatement.model_validate(
            {
                "case_id": _CASE_ID,
                "doc_id": _DOC_ID,
                "account_identifier": "XXXX1234",
                "period_start": "2026-06-01",
                "period_end": "2026-11-30",
                "opening_balance_paise": 0,
                "closing_balance_paise": 0,
                "balance_check_ok": True,
                "extra": 1,
            }
        )


def test_gst_return_round_trip() -> None:
    original = GstReturn(
        case_id=_CASE_ID,
        doc_id=_DOC_ID,
        return_type="GSTR3B",
        period_start="2026-11-01",
        period_end="2026-11-30",
        taxable_value_paise=1000000,
        tax_paise=180000,
        gstin="27AAAAA0000A1Z5",
    )
    restored = GstReturn.model_validate_json(original.model_dump_json())
    assert restored == original


def test_gst_return_rejects_unknown_return_type() -> None:
    with pytest.raises(ValueError):
        GstReturn(
            case_id=_CASE_ID,
            doc_id=_DOC_ID,
            return_type="GSTR9",
            period_start="2026-11-01",
            period_end="2026-11-30",
            taxable_value_paise=0,
            tax_paise=0,
            gstin="27AAAAA0000A1Z5",
        )


def test_financial_statements_round_trip() -> None:
    original = FinancialStatements(
        case_id=_CASE_ID,
        doc_id=_DOC_ID,
        revenue_paise=10000000,
        ebitda_paise=2000000,
        debt_paise=5000000,
    )
    restored = FinancialStatements.model_validate_json(original.model_dump_json())
    assert restored == original


def test_loan_application_round_trip() -> None:
    original = LoanApplication(
        case_id=_CASE_ID,
        doc_id=_DOC_ID,
        requested_amount_paise=5000000,
        tenure_months=36,
        purpose="working capital",
        applicant_identifiers=("PAN:ABCDE1234F",),
    )
    restored = LoanApplication.model_validate_json(original.model_dump_json())
    assert restored == original


def test_loan_application_rejects_zero_tenure() -> None:
    with pytest.raises(ValueError):
        LoanApplication(
            case_id=_CASE_ID,
            doc_id=_DOC_ID,
            requested_amount_paise=5000000,
            tenure_months=0,
            purpose="x",
        )


@pytest.mark.parametrize("model", [ItrReturn, KycPack, UdyamRecord, BureauReport])
def test_provisional_identity_only_models_round_trip(model: type) -> None:
    original = model(case_id=_CASE_ID, doc_id=_DOC_ID)
    restored = model.model_validate_json(original.model_dump_json())
    assert restored == original
