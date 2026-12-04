"""Round-trip and invalid-example tests for parsed.py (CCR-003 items 3.2-3.6, CCR-004 B8)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from saakshya.contracts.ids import make_ev_id
from saakshya.contracts.parsed import (
    BankStatement,
    BureauReport,
    FinancialStatements,
    GstReturn,
    ItrReturn,
    KycPack,
    LoanApplication,
    RelatedPerson,
    UdyamRecord,
)
from saakshya.contracts.period import Period
from saakshya.contracts.transactions import Transaction

pytestmark = pytest.mark.unit

_CASE_ID = "11111111-1111-1111-1111-111111111111"
_DOC_ID = "22222222-2222-2222-2222-222222222222"
_SHA = "d" * 64
_ACCOUNT_NO_HASH = "a" * 64
_MONTH = Period(kind="MONTH", start="2026-11-01", end="2026-11-30", label="2026-11")
_FY = Period(kind="FY", start="2026-04-01", end="2027-03-31", label="FY2026-27")


def _txn(seq: int, ev_kind_offset: int) -> Transaction:
    return Transaction(
        ev_id=make_ev_id(_SHA, "T", 1, ev_kind_offset),
        statement_id="STMT-AAAAAA-01",
        account_holder_key="ACME_TRADERS",
        account_no_hash=_ACCOUNT_NO_HASH,
        seq=seq,
        txn_date="2026-11-15",
        direction="CR",
        amount_paise=100000,
        narration="x",
    )


def test_bank_statement_round_trip() -> None:
    original = BankStatement(
        statement_id="STMT-AAAAAA-01",
        doc_ev_id=make_ev_id(_SHA, "P", 1, 0),
        account_holder_key="ACME_TRADERS",
        account_no_hash=_ACCOUNT_NO_HASH,
        holder_role="APPLICANT",
        account_type="CURRENT",
        period_start="2026-06-01",
        period_end="2026-11-30",
        opening_balance_paise=100000,
        closing_balance_paise=150000,
        transactions=(_txn(1, 1), _txn(2, 2)),
    )
    restored = BankStatement.model_validate_json(original.model_dump_json())
    assert restored == original


def test_bank_statement_rejects_unknown_field() -> None:
    with pytest.raises(ValueError):
        BankStatement.model_validate(
            {
                "statement_id": "STMT-AAAAAA-01",
                "doc_ev_id": make_ev_id(_SHA, "P", 1, 0),
                "account_holder_key": "ACME_TRADERS",
                "account_no_hash": _ACCOUNT_NO_HASH,
                "holder_role": "APPLICANT",
                "account_type": "CURRENT",
                "period_start": "2026-06-01",
                "period_end": "2026-11-30",
                "extra": 1,
            }
        )


def test_bank_statement_rejects_negative_balance_on_current_account() -> None:
    with pytest.raises(ValueError):
        BankStatement(
            statement_id="STMT-AAAAAA-01",
            doc_ev_id=make_ev_id(_SHA, "P", 1, 0),
            account_holder_key="ACME_TRADERS",
            account_no_hash=_ACCOUNT_NO_HASH,
            holder_role="APPLICANT",
            account_type="CURRENT",
            period_start="2026-06-01",
            period_end="2026-11-30",
            opening_balance_paise=-100,
        )


def test_bank_statement_allows_negative_balance_on_od_account() -> None:
    stmt = BankStatement(
        statement_id="STMT-AAAAAA-01",
        doc_ev_id=make_ev_id(_SHA, "P", 1, 0),
        account_holder_key="ACME_TRADERS",
        account_no_hash=_ACCOUNT_NO_HASH,
        holder_role="APPLICANT",
        account_type="OD",
        period_start="2026-06-01",
        period_end="2026-11-30",
        opening_balance_paise=-100,
    )
    assert stmt.opening_balance_paise == -100


def test_bank_statement_rejects_non_increasing_seq() -> None:
    with pytest.raises(ValueError, match="strictly increase"):
        BankStatement(
            statement_id="STMT-AAAAAA-01",
            doc_ev_id=make_ev_id(_SHA, "P", 1, 0),
            account_holder_key="ACME_TRADERS",
            account_no_hash=_ACCOUNT_NO_HASH,
            holder_role="APPLICANT",
            account_type="CURRENT",
            period_start="2026-06-01",
            period_end="2026-11-30",
            transactions=(_txn(2, 1), _txn(1, 2)),
        )


def test_bank_statement_rejects_mismatched_account_no_hash() -> None:
    other_txn = _txn(1, 1).model_copy(update={"account_no_hash": "b" * 64})
    with pytest.raises(ValueError, match="account_no_hash"):
        BankStatement(
            statement_id="STMT-AAAAAA-01",
            doc_ev_id=make_ev_id(_SHA, "P", 1, 0),
            account_holder_key="ACME_TRADERS",
            account_no_hash=_ACCOUNT_NO_HASH,
            holder_role="APPLICANT",
            account_type="CURRENT",
            period_start="2026-06-01",
            period_end="2026-11-30",
            transactions=(other_txn,),
        )


def test_gst_return_round_trip() -> None:
    original = GstReturn(
        form="GSTR3B",
        gstin_hash=_SHA,
        period=_MONTH,
        filing_frequency="MONTHLY",
        filing_status="FILED",
        taxable_outward_paise=1000000,
    )
    restored = GstReturn.model_validate_json(original.model_dump_json())
    assert restored == original


def test_gst_return_rejects_unknown_form() -> None:
    with pytest.raises(ValueError):
        GstReturn.model_validate(
            {
                "form": "GSTR9",
                "gstin_hash": _SHA,
                "period": _MONTH.model_dump(mode="json"),
                "filing_frequency": "MONTHLY",
                "filing_status": "FILED",
                "taxable_outward_paise": 0,
            }
        )


def test_itr_return_round_trip() -> None:
    original = ItrReturn(
        assessment_year="2026-27",
        period=_FY,
        gross_receipts_paise=10000000,
        net_profit_paise=-500000,
        presumptive_scheme="NONE",
    )
    restored = ItrReturn.model_validate_json(original.model_dump_json())
    assert restored == original


def test_financial_statements_round_trip() -> None:
    original = FinancialStatements(
        period=_FY,
        months_in_period=12,
        audited=True,
        revenue_from_operations_paise=10000000,
        profit_after_tax_paise=2000000,
        depreciation_paise=500000,
        finance_cost_paise=300000,
    )
    restored = FinancialStatements.model_validate_json(original.model_dump_json())
    assert restored == original


def test_financial_statements_current_maturities_none_round_trips() -> None:
    fs = FinancialStatements(
        period=_FY,
        months_in_period=12,
        audited=False,
        revenue_from_operations_paise=0,
        profit_after_tax_paise=0,
        depreciation_paise=0,
        finance_cost_paise=0,
        current_maturities_ltd_paise=None,
    )
    assert fs.current_maturities_ltd_paise is None


def test_kyc_pack_round_trip_with_related_persons() -> None:
    original = KycPack(
        subject="APPLICANT",
        name="Jane Doe",
        pan="ABCDE1234F",
        related_persons=(
            RelatedPerson(party_key="JANE_DOE", role="DIRECTOR", ev_id=make_ev_id(_SHA, "F", 1, 0)),
        ),
    )
    restored = KycPack.model_validate_json(original.model_dump_json())
    assert restored == original


def test_kyc_pack_subject_defaults_to_unknown_and_accepts_it() -> None:
    assert KycPack().subject == "UNKNOWN"
    assert KycPack(subject="UNKNOWN").subject == "UNKNOWN"


def test_kyc_pack_subject_rejects_invalid_value() -> None:
    with pytest.raises(ValidationError):
        KycPack(subject="NOT_A_REAL_SUBJECT")


def test_loan_application_round_trip() -> None:
    original = LoanApplication(
        case_id=_CASE_ID,
        doc_id=_DOC_ID,
        requested_amount_paise=5000000,
        tenure_months=36,
        purpose="working capital",
        applicant_identifiers=("PAN:ABCDE1234F",),
        applicant_name="Acme Traders",
        pan="ABCDE1234F",
        gstin="27AAAAA0000A1Z5",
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


def test_udyam_record_round_trip() -> None:
    original = UdyamRecord(
        case_id=_CASE_ID,
        doc_id=_DOC_ID,
        registration_number="UDYAM-XX-00-0000000",
        name="Acme Traders",
        pan="ABCDE1234F",
        enterprise_class="MICRO",
        nic_code="4772",
    )
    restored = UdyamRecord.model_validate_json(original.model_dump_json())
    assert restored == original


def test_udyam_record_nic_code_defaults_to_none() -> None:
    assert UdyamRecord(case_id=_CASE_ID, doc_id=_DOC_ID).nic_code is None


def test_bureau_report_no_history_is_none_score() -> None:
    report = BureauReport(case_id=_CASE_ID, doc_id=_DOC_ID, bureau_score=None)
    assert report.bureau_score is None


def test_bureau_report_rejects_utilisation_over_10000_bp() -> None:
    with pytest.raises(ValueError):
        BureauReport(case_id=_CASE_ID, doc_id=_DOC_ID, utilisation_bp=10001)


def test_bureau_report_dpd_rename() -> None:
    report = BureauReport(
        case_id=_CASE_ID,
        doc_id=_DOC_ID,
        dpd30_12m_count=1,
        dpd90_24m_count=0,
        history_months=18,
        report_kind="CONSUMER",
    )
    assert report.dpd30_12m_count == 1 and report.dpd90_24m_count == 0
    assert report.history_months == 18 and report.report_kind == "CONSUMER"
    with pytest.raises(ValidationError):
        BureauReport.model_validate({"case_id": _CASE_ID, "doc_id": _DOC_ID, "dpd_12m_count": 1})


def test_bureau_report_report_kind_accepts_unknown() -> None:
    assert BureauReport(case_id=_CASE_ID, doc_id=_DOC_ID, report_kind="UNKNOWN").report_kind == (
        "UNKNOWN"
    )
    with pytest.raises(ValidationError):
        BureauReport(case_id=_CASE_ID, doc_id=_DOC_ID, report_kind="NOT_A_KIND")


def test_bureau_report_report_kind_defaults_to_unknown_and_refuses_none() -> None:
    """Amendment A-8: one "not stated" value, not two — `None` is no longer accepted."""
    assert BureauReport(case_id=_CASE_ID, doc_id=_DOC_ID).report_kind == "UNKNOWN"
    with pytest.raises(ValidationError):
        BureauReport(case_id=_CASE_ID, doc_id=_DOC_ID, report_kind=None)


def test_pan_pattern_rejects_malformed() -> None:
    with pytest.raises(ValidationError):
        BureauReport(case_id=_CASE_ID, doc_id=_DOC_ID, pan="not-a-pan")
    with pytest.raises(ValidationError):
        UdyamRecord(case_id=_CASE_ID, doc_id=_DOC_ID, pan="12345")
    with pytest.raises(ValidationError):
        LoanApplication(
            case_id=_CASE_ID,
            doc_id=_DOC_ID,
            requested_amount_paise=1,
            tenure_months=1,
            purpose="x",
            pan="lowercase1",
        )
    with pytest.raises(ValidationError):
        KycPack(pan="BADPAN")
    assert BureauReport(case_id=_CASE_ID, doc_id=_DOC_ID, pan="ABCDE1234F").pan == "ABCDE1234F"


def test_kyc_pack_gstin_pattern() -> None:
    with pytest.raises(ValidationError):
        KycPack(gstin="not-a-gstin")
    assert KycPack(gstin="27ABCDE1234F1Z5").gstin == "27ABCDE1234F1Z5"


def test_field_ev_ids_keys_must_be_fields() -> None:
    field_ev_id = make_ev_id(_SHA, "F", 1, 0)
    for bad in (
        lambda: BureauReport(
            case_id=_CASE_ID, doc_id=_DOC_ID, field_ev_ids={"not_a_field": field_ev_id}
        ),
        lambda: KycPack(field_ev_ids={"not_a_field": field_ev_id}),
        lambda: UdyamRecord(
            case_id=_CASE_ID, doc_id=_DOC_ID, field_ev_ids={"not_a_field": field_ev_id}
        ),
    ):
        with pytest.raises(ValidationError, match="field_ev_ids"):
            bad()
    assert BureauReport(
        case_id=_CASE_ID, doc_id=_DOC_ID, field_ev_ids={"bureau_score": field_ev_id}
    ).field_ev_ids == {"bureau_score": field_ev_id}


def test_bank_statement_statement_id_pattern() -> None:
    with pytest.raises(ValidationError, match="statement_id"):
        BankStatement(
            statement_id="not-a-statement-id",
            doc_ev_id=make_ev_id(_SHA, "P", 1, 0),
            account_holder_key="ACME_TRADERS",
            account_no_hash=_ACCOUNT_NO_HASH,
            holder_role="APPLICANT",
            account_type="CURRENT",
            period_start="2026-06-01",
            period_end="2026-11-30",
        )


def test_bank_statement_account_no_masked_pattern() -> None:
    with pytest.raises(ValidationError):
        BankStatement(
            statement_id="STMT-AAAAAA-01",
            doc_ev_id=make_ev_id(_SHA, "P", 1, 0),
            account_holder_key="ACME_TRADERS",
            account_no_hash=_ACCOUNT_NO_HASH,
            account_no_masked="1234",
            holder_role="APPLICANT",
            account_type="CURRENT",
            period_start="2026-06-01",
            period_end="2026-11-30",
        )
    stmt = BankStatement(
        statement_id="STMT-AAAAAA-01",
        doc_ev_id=make_ev_id(_SHA, "P", 1, 0),
        account_holder_key="ACME_TRADERS",
        account_no_hash=_ACCOUNT_NO_HASH,
        account_no_masked="XXXXXXXX1234",
        holder_role="APPLICANT",
        account_type="CURRENT",
        period_start="2026-06-01",
        period_end="2026-11-30",
    )
    assert stmt.account_no_masked == "XXXXXXXX1234"


def test_bank_statement_consistency_statement_id() -> None:
    mismatched_txn = _txn(1, 1).model_copy(update={"statement_id": "STMT-BBBBBB-01"})
    with pytest.raises(ValidationError, match="statement_id"):
        BankStatement(
            statement_id="STMT-AAAAAA-01",
            doc_ev_id=make_ev_id(_SHA, "P", 1, 0),
            account_holder_key="ACME_TRADERS",
            account_no_hash=_ACCOUNT_NO_HASH,
            holder_role="APPLICANT",
            account_type="CURRENT",
            period_start="2026-06-01",
            period_end="2026-11-30",
            transactions=(mismatched_txn,),
        )
    mismatched_holder = _txn(1, 1).model_copy(update={"account_holder_key": "SOMEONE_ELSE"})
    with pytest.raises(ValidationError, match="account_holder_key"):
        BankStatement(
            statement_id="STMT-AAAAAA-01",
            doc_ev_id=make_ev_id(_SHA, "P", 1, 0),
            account_holder_key="ACME_TRADERS",
            account_no_hash=_ACCOUNT_NO_HASH,
            holder_role="APPLICANT",
            account_type="CURRENT",
            period_start="2026-06-01",
            period_end="2026-11-30",
            transactions=(mismatched_holder,),
        )


def test_financial_statements_audited_optional() -> None:
    fs = FinancialStatements(
        period=Period(kind="MONTH", start="2026-04-01", end="2026-04-30", label="2026-04"),
        months_in_period=1,
        audited=None,
        revenue_from_operations_paise=1_000_000,
        profit_after_tax_paise=100_000,
        depreciation_paise=10_000,
        finance_cost_paise=5_000,
    )
    assert fs.audited is None
