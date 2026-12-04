"""Proof that every paise/bps/count field listed in CCR-003-004-supplement.md N1 is strict:
`bool`/`str`/`float` are rejected, a plain `int` is accepted. Contracts 0.2.3, checklist items
23-31.
"""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from saakshya.contracts.cam import CamVersion
from saakshya.contracts.documents import Document, DocumentProfile
from saakshya.contracts.evidence import Evidence
from saakshya.contracts.formulas import DscrEmiCapacityReq, DscrReq, EmiAmortReq, MaxPrincipalReq
from saakshya.contracts.ids import make_ev_id
from saakshya.contracts.parsed import BankStatement, FinancialStatements, ItrReturn, LoanApplication
from saakshya.contracts.period import Period
from saakshya.contracts.proposal import LoanProposal, ProposalScenario
from saakshya.contracts.risk import RiskAssessment, RiskFactorResult, RiskFactorStatus
from saakshya.contracts.transactions import Transaction

pytestmark = pytest.mark.unit

_SHA = "a" * 64
_PERIOD = Period(kind="MONTH", start="2026-04-01", end="2026-04-30", label="2026-04")


def _itr_return() -> dict[str, Any]:
    return {
        "assessment_year": "2026-27",
        "period": _PERIOD,
        "gross_receipts_paise": 1_000_000,
        "net_profit_paise": 100_000,
        "presumptive_scheme": "NONE",
    }


def _financial_statements() -> dict[str, Any]:
    return {
        "period": _PERIOD,
        "months_in_period": 1,
        "audited": True,
        "revenue_from_operations_paise": 1_000_000,
        "profit_after_tax_paise": 100_000,
        "depreciation_paise": 10_000,
        "finance_cost_paise": 5_000,
    }


def _loan_application() -> dict[str, Any]:
    return {
        "case_id": "CASE-A001",
        "doc_id": "DOC-A001-01",
        "requested_amount_paise": 5_000_000,
        "tenure_months": 36,
        "purpose": "working capital",
    }


def _transaction() -> dict[str, Any]:
    return {
        "ev_id": make_ev_id(_SHA, "T", 1, 1),
        "statement_id": "STMT-AAAAAA-01",
        "account_holder_key": "ACME_TRADERS",
        "account_no_hash": "b" * 64,
        "seq": 1,
        "txn_date": "2026-04-05",
        "direction": "CR",
        "amount_paise": 500_000,
        "balance_after_paise": 1_000_000,
        "narration": "NEFT CR",
    }


def _bank_statement() -> dict[str, Any]:
    return {
        "statement_id": "STMT-AAAAAA-01",
        "doc_ev_id": make_ev_id(_SHA, "P", 1, 0),
        "account_holder_key": "ACME_TRADERS",
        "account_no_hash": "b" * 64,
        "holder_role": "APPLICANT",
        "account_type": "CURRENT",
        "period_start": "2026-04-01",
        "period_end": "2026-04-30",
        "opening_balance_paise": 100_000,
        "closing_balance_paise": 150_000,
    }


def _proposal_scenario() -> dict[str, Any]:
    return {
        "label": "REQUESTED",
        "amount_paise": 5_000_000,
        "tenure_months": 36,
        "emi_paise": 150_000,
        "rate_bps": 1_200,
        "binding_constraint": "REQUESTED",
    }


def _loan_proposal() -> dict[str, Any]:
    return {
        "proposal_id": "PROP-A001",
        "case_id": "CASE-A001",
        "run_no": 1,
        "amount_paise": 5_000_000,
        "tenure_months": 36,
        "emi_paise": 150_000,
        "rate_bps": 1_200,
        "binding_constraint": "REQUESTED",
        "risk_grade": "B",
        "sanctionable": True,
        "rounding_unit_paise": 1_00_000,
        "proposal_hash": "c" * 64,
    }


def _evidence() -> dict[str, Any]:
    return {
        "ev_id": make_ev_id(_SHA, "T", 1, 1),
        "case_id": "CASE-A001",
        "doc_id": "DOC-A001-01",
        "page": 1,
        "row": 1,
        "kind": "T",
        "extraction_source": "table",
        "confidence_pct": 90,
        "text_excerpt": "x",
        "created_run_no": 1,
    }


def _risk_assessment() -> dict[str, Any]:
    factor = RiskFactorResult(
        factor_code="F_INCOME",
        fact_code="FACT_INCOME",
        observed_text="salary credits",
        band_label="BAND_A",
        points=5,
        max_points=10,
        status=RiskFactorStatus.OK,
        ev_ids=(make_ev_id(_SHA, "T", 1, 1),),
    )
    return {
        "case_id": "CASE-A001",
        "run_no": 1,
        "grade": "B",
        "score_points": 5,
        "max_points": 10,
        "scored_weight_pct": 80,
        "thin_file": False,
        "scorecard_id": "SC-1",
        "scorecard_version": "1.0.0",
        "scorecard_hash": "d" * 64,
        "factors": (factor,),
    }


def _cam_version() -> dict[str, Any]:
    return {
        "cam_id": "CAM-A001",
        "case_id": "CASE-A001",
        "run_no": 1,
        "version_no": 1,
        "deleted_count": 0,
        "total_candidate_sentences": 1,
        "cam_hash": "e" * 64,
    }


def _document() -> dict[str, Any]:
    return {
        "doc_id": "DOC-A001-01",
        "case_id": "CASE-A001",
        "sha256": _SHA,
        "doc_type": "BANK_STATEMENT",
        "page_count": 3,
        "size_bytes": 4096,
    }


def _document_profile() -> dict[str, Any]:
    return {
        "doc_id": "DOC-A001-01",
        "case_id": "CASE-A001",
        "run_no": 1,
        "parse_status": "PARSED",
        "encrypted": False,
        "revision_count": 1,
        "pages_text": 3,
        "pages_ocr": 0,
        "classifier_confidence_pct": 90,
        "classified_by": "RULE",
    }


def _emi_amort_req() -> dict[str, Any]:
    return {"principal_paise": 1_000_000, "rate_bps": 1_200, "tenure_months": 36}


def _max_principal_req() -> dict[str, Any]:
    return {"emi_capacity_paise": 50_000, "rate_bps": 1_200, "tenure_months": 36}


def _dscr_req() -> dict[str, Any]:
    return {
        "profit_after_tax_paise": 100_000,
        "depreciation_paise": 10_000,
        "finance_cost_paise": 5_000,
        "principal_repayment_paise": 20_000,
    }


def _dscr_emi_capacity_req() -> dict[str, Any]:
    return {
        "cfads_annual_paise": 1_000_000,
        "existing_debt_service_annual_paise": 200_000,
        "min_dscr": "1.2",
    }


# (model class, base-kwargs factory, field name, a replacement valid int)
CASES: list[tuple[type[BaseModel], Any, str, int]] = [
    (ItrReturn, _itr_return, "net_profit_paise", 50_000),
    (FinancialStatements, _financial_statements, "profit_after_tax_paise", 50_000),
    (LoanApplication, _loan_application, "tenure_months", 24),
    (Transaction, _transaction, "amount_paise", 1_000),
    (Transaction, _transaction, "balance_after_paise", 1_000),
    (BankStatement, _bank_statement, "opening_balance_paise", 0),
    (BankStatement, _bank_statement, "closing_balance_paise", 0),
    (ProposalScenario, _proposal_scenario, "tenure_months", 12),
    (ProposalScenario, _proposal_scenario, "rate_bps", 1_000),
    (LoanProposal, _loan_proposal, "tenure_months", 12),
    (LoanProposal, _loan_proposal, "rate_bps", 1_000),
    (Evidence, _evidence, "confidence_pct", 50),
    (RiskAssessment, _risk_assessment, "scored_weight_pct", 50),
    (CamVersion, _cam_version, "deleted_count", 1),
    (Document, _document, "page_count", 1),
    (DocumentProfile, _document_profile, "classifier_confidence_pct", 50),
    (EmiAmortReq, _emi_amort_req, "principal_paise", 2_000_000),
    (EmiAmortReq, _emi_amort_req, "rate_bps", 1_000),
    (EmiAmortReq, _emi_amort_req, "tenure_months", 24),
    (MaxPrincipalReq, _max_principal_req, "emi_capacity_paise", 40_000),
    (MaxPrincipalReq, _max_principal_req, "rate_bps", 1_000),
    (MaxPrincipalReq, _max_principal_req, "tenure_months", 24),
    (DscrReq, _dscr_req, "profit_after_tax_paise", 90_000),
    (DscrReq, _dscr_req, "depreciation_paise", 9_000),
    (DscrReq, _dscr_req, "finance_cost_paise", 4_000),
    (DscrReq, _dscr_req, "principal_repayment_paise", 19_000),
    (DscrEmiCapacityReq, _dscr_emi_capacity_req, "cfads_annual_paise", 900_000),
    (DscrEmiCapacityReq, _dscr_emi_capacity_req, "existing_debt_service_annual_paise", 190_000),
]


@pytest.mark.parametrize(
    "model, base, field, _good", CASES, ids=lambda x: getattr(x, "__name__", x)
)
@pytest.mark.parametrize("bad_value", [True, False, "5", 5.0])
def test_strict_field_rejects_bool_str_float(
    model: type[BaseModel], base: Any, field: str, _good: int, bad_value: object
) -> None:
    fields = {**base(), field: bad_value}
    with pytest.raises(ValidationError):
        model.model_validate(fields)


@pytest.mark.parametrize("model, base, field, good", CASES, ids=lambda x: getattr(x, "__name__", x))
def test_strict_field_accepts_plain_int(
    model: type[BaseModel], base: Any, field: str, good: int
) -> None:
    fields = {**base(), field: good}
    instance = model.model_validate(fields)
    assert getattr(instance, field) == good


def test_strict_field_round_trips_through_json() -> None:
    original = Transaction.model_validate(_transaction())
    restored = Transaction.model_validate_json(original.model_dump_json())
    assert restored == original
