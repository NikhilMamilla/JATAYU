"""Scenario A: a genuine small trader with 12 months of consistent bank activity, GST that
reconciles with the bank within `recon.tolerance_bp`, and a healthy DSCR. No planted defects.
master.md section 9.1 ("A_clean"); finance_design.md section 2.15 worked example T-RCN-01
supplies the reconciling numbers. (4 Dec 2026: `CURRENT_MATURITIES_PAISE` no longer reproduces
the finance_design.md T-DSCR-01 worked example — that example is independent of this scenario
and lives on in finance_design.md section 2.4 and tests/finance/test_registry.py.)

Owner: Nikhil.
"""

from __future__ import annotations

from datetime import date
from random import Random

from synthetic.generator.bank import build_bank_statement, monthly_clean_txns
from synthetic.generator.bundle import CaseBundle
from synthetic.generator.documents import (
    build_bureau_report,
    build_financial_statements,
    build_gst_return,
    build_itr_return,
    build_kyc_pack,
    build_loan_application,
    build_udyam_record,
)
from synthetic.generator.ids import gstin_hash
from synthetic.generator.party import make_party
from synthetic.generator.payers import SCHEDULE_A, credit_buyers, payers_for
from synthetic.generator.periods import fy_period
from synthetic.labels import ExpectedMetricRange, ScenarioLabel

SCENARIO_ID = "A_clean"

MONTHLY_SALES_PAISE = 10_000_000  # Rs 1,00,000/month
GST_TAXABLE_PAISE = 100_000_000  # Rs 10,00,000
GST_CGST_PAISE = 9_000_000  # Rs 90,000
GST_SGST_PAISE = 9_000_000  # Rs 90,000
REVENUE_PAISE = 500_000_000  # Rs 50,00,000
PAT_PAISE = 120_000_000  # Rs 12,00,000
DEPRECIATION_PAISE = 30_000_000  # Rs 3,00,000
FINANCE_COST_PAISE = 50_000_000  # Rs 5,00,000
CURRENT_MATURITIES_PAISE = 10_000_000  # Rs 1,00,000 (4 Dec 2026: lowered from Rs 10,00,000 so
# DSCR_PROFORMA on the requested Rs 20,00,000/36-month loan clears the 1.25 HARD threshold with
# headroom; plain DSCR 3.3333, DSCR_PROFORMA 1.4315 at the loan's 12 % assumed rate)


def build_scenario_a(seed: int) -> tuple[CaseBundle, ScenarioLabel]:
    rng = Random(seed)  # noqa: S311 — seeded, deterministic fixture generation, never crypto
    case_id = f"SYN-CASE-{SCENARIO_ID}-{seed:04d}"
    bundle = CaseBundle(scenario_id=SCENARIO_ID, seed=seed, case_id=case_id)

    party = make_party(rng, SCENARIO_ID, "APPLICANT")
    period_start = date(2025, 4, 1)
    period_end = date(2026, 3, 31)

    planned_txns = monthly_clean_txns(
        rng, party.key, period_start, 12, MONTHLY_SALES_PAISE, payers_for(SCHEDULE_A)
    )
    stmt_bundle = build_bank_statement(
        scenario_id=SCENARIO_ID,
        seed=seed,
        case_id=case_id,
        doc_id=f"{case_id}-DOC-BANK",
        party=party,
        holder_role="APPLICANT",
        account_type="CURRENT",
        period_start=period_start,
        period_end=period_end,
        opening_balance_paise=50_000_000,
        planned_txns=planned_txns,
    )
    bundle.add_bank_statement(stmt_bundle.document, stmt_bundle.evidence, stmt_bundle.statement)

    gst = build_gst_return(
        scenario_id=SCENARIO_ID,
        seed=seed,
        case_id=case_id,
        doc_id=f"{case_id}-DOC-GST",
        gstin_hash_value=gstin_hash(SCENARIO_ID, seed, party.key),
        period=fy_period(2025),
        taxable_outward_paise=GST_TAXABLE_PAISE,
        igst_paise=0,
        cgst_paise=GST_CGST_PAISE,
        sgst_paise=GST_SGST_PAISE,
    )
    bundle.add_doc(gst.document, gst.evidence, gst.model)

    itr = build_itr_return(
        scenario_id=SCENARIO_ID,
        seed=seed,
        case_id=case_id,
        doc_id=f"{case_id}-DOC-ITR",
        assessment_year="2026-27",
        period=fy_period(2025),
        gross_receipts_paise=REVENUE_PAISE,
        net_profit_paise=PAT_PAISE,
    )
    bundle.add_doc(itr.document, itr.evidence, itr.model)

    fin_stmt = build_financial_statements(
        scenario_id=SCENARIO_ID,
        seed=seed,
        case_id=case_id,
        doc_id=f"{case_id}-DOC-FS",
        period=fy_period(2025),
        revenue_from_operations_paise=REVENUE_PAISE,
        profit_after_tax_paise=PAT_PAISE,
        depreciation_paise=DEPRECIATION_PAISE,
        finance_cost_paise=FINANCE_COST_PAISE,
        current_maturities_ltd_paise=CURRENT_MATURITIES_PAISE,
    )
    bundle.add_doc(fin_stmt.document, fin_stmt.evidence, fin_stmt.model)

    kyc = build_kyc_pack(
        scenario_id=SCENARIO_ID,
        seed=seed,
        case_id=case_id,
        doc_id=f"{case_id}-DOC-KYC",
        party=party,
        date_of_incorporation=date(2015, 6, 1),
    )
    bundle.add_doc(kyc.document, kyc.evidence, kyc.model)

    udyam = build_udyam_record(
        SCENARIO_ID, seed, case_id, f"{case_id}-DOC-UDYAM", party, date(2015, 6, 1)
    )
    bundle.add_doc(udyam.document, udyam.evidence, udyam.model)

    bureau = build_bureau_report(
        SCENARIO_ID,
        seed,
        case_id,
        f"{case_id}-DOC-BUREAU",
        party,
        report_date=date(2026, 11, 20),  # was 2026-01-15: stale for POL-BUR-002 (generator 0.5.0)
        bureau_score=760,
        dpd30_12m_count=0,
        dpd90_24m_count=0,
        utilisation_bp=2000,
        enquiries_6m_count=1,
        account_count=3,
    )
    bundle.add_doc(bureau.document, bureau.evidence, bureau.model)

    loan_app = build_loan_application(
        SCENARIO_ID,
        seed,
        case_id,
        f"{case_id}-DOC-LOANAPP",
        party,
        requested_amount_paise=200_000_000,
        tenure_months=36,
        purpose="WORKING_CAPITAL",
        date_of_commencement=date(2015, 6, 1),
    )
    bundle.add_doc(loan_app.document, loan_app.evidence, loan_app.model)

    label = ScenarioLabel(
        scenario_id=SCENARIO_ID,
        seed=seed,
        generator_version=bundle.generator_version,
        case_id=case_id,
        planted_defects=(),
        expected_findings=(),
        expected_absent_codes=(
            "CIRCULAR_TRADING",
            "GST_BANK_MISMATCH",
            "WINDOW_DRESSING",
            "HIDDEN_TEXT",
        ),
        expected_metric_ranges=(
            ExpectedMetricRange(code="DSCR", min_ratio="3.3000", max_ratio="3.4000"),
        ),
        expected_outcome="ELIGIBLE",
        credit_buyers=credit_buyers(stmt_bundle.statement.transactions, SCHEDULE_A),
        notes=(
            "Clean baseline: bank/GST reconcile within recon.tolerance_bp (1000 bp); plain DSCR "
            "3.3333 (excluding the proposed loan); DSCR_PROFORMA 1.4315 at the loan's 12 % "
            "assumed rate, clearing the 1.25 HARD threshold with headroom (4 Dec 2026 decision). "
            "These numbers no longer reproduce the finance_design.md T-DSCR-01 worked example; "
            "that example is independent of this scenario (finance_design.md section 2.4, "
            "tests/finance/test_registry.py). Human review is still required (PROJECT_BRAIN.md "
            "non-negotiable 4)."
        ),
    )
    return bundle, label
