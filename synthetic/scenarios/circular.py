"""Scenario B: circular trading. Applicant A plus declared related parties B and C, with a
planted A -> B -> C -> A payment cycle completing inside 90 days, amounts matching exactly
(so any reconciliation tolerance passes trivially). A second variant omits B's and C's own
statements: with only A's account, the cycle cannot be closed, so the expected outcome is
`MULTIHOP_NOT_ASSESSABLE`, not a clean pass (CCR-003-004-decisions.md item 1).

Since generator 0.4.0 (W2-SW-13, Sathwik, a written exception for this row only): the full
variant also carries A's quarterly GSTR-3B for the statement quarter (FY2025-26 Q1), so the
GST-against-bank comparison and the Fraud re-check loop run on B as generated. Invoice value
23,600,000 paise; A's credits are 29,002,022 (1863 bp above GST, outside the 1000 bp tolerance),
and 24,002,022 without the cycle's credit (167 bp, within): the cycle alone explains the gap. It is
added after the three statements and draws nothing from the RNG, so no existing row, amount or
evidence id moves. The single-account variant has no return (unchanged).

Since W3-NK-03c both variants also carry A's ITR, financial statements, KYC pack, Udyam record,
bureau report and loan application, with scenario A's values (see `_add_applicant_documents`).

Owner: Nikhil.
"""

from __future__ import annotations

from datetime import date
from random import Random

from saakshya.contracts import BankStatement, ChannelKind
from saakshya.contracts.transactions import TxnDirection
from synthetic.generator.bank import PlannedTxn, build_bank_statement, monthly_clean_txns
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
from synthetic.generator.party import Party, make_party
from synthetic.generator.payers import SCHEDULE_B, credit_buyers, payers_for
from synthetic.generator.periods import fy_period, quarter_period
from synthetic.labels import CycleEdge, ExpectedFinding, PlantedDefect, ScenarioLabel
from synthetic.labels.schema import ExpectedOutcome
from synthetic.scenarios import clean as a_clean

SCENARIO_ID = "B_circular"
CYCLE_AMOUNT_PAISE = 5_000_000  # Rs 50,000, identical on every leg: nets to zero exactly
CYCLE_MARKER = "SYN-CYCLE"
PERIOD_START = date(2025, 4, 1)
PERIOD_END = date(2025, 6, 30)
_LEG_1_DATE = date(2025, 4, 10)  # A -> B
_LEG_2_DATE = date(2025, 4, 30)  # B -> C (20 days later)
_LEG_3_DATE = date(2025, 5, 20)  # C -> A (20 days later; 40 days end to end, inside 90)
GST_TAXABLE_PAISE = 20_000_000  # Rs 2,00,000 for the quarter (W2-SW-13)
GST_CGST_PAISE = 1_800_000  # 9 %
GST_SGST_PAISE = 1_800_000  # 9 %: invoice value 23,600,000


def _cycle_leg(
    txn_date: date, direction: TxnDirection, counterparty: Party, label: str
) -> PlannedTxn:
    return PlannedTxn(
        txn_date=txn_date,
        direction=direction,
        amount_paise=CYCLE_AMOUNT_PAISE,
        narration=f"RTGS {direction} {CYCLE_MARKER} {label} {counterparty.key}",
        channel=ChannelKind.RTGS,
        counterparty_key=counterparty.key,
    )


def _find_cycle_ev_id(statement: BankStatement, direction: TxnDirection) -> str:
    for txn in statement.transactions:
        if (
            txn.amount_paise == CYCLE_AMOUNT_PAISE
            and txn.direction == direction
            and CYCLE_MARKER in txn.narration
        ):
            return txn.ev_id
    raise AssertionError(f"cycle leg not found on statement {statement.statement_id}")


def _add_applicant_documents(bundle: CaseBundle, seed: int, case_id: str, party: Party) -> None:
    """W3-NK-03c: A's non-bank documents (ITR, financial statements, KYC, Udyam, bureau report, loan
    application), with the same values scenario A uses, so B no longer ends INCONCLUSIVE for want of
    identity and bureau documents. Added after everything else and drawing nothing from the RNG, so
    no existing row, amount or evidence id moves."""
    itr = build_itr_return(
        scenario_id=SCENARIO_ID,
        seed=seed,
        case_id=case_id,
        doc_id=f"{case_id}-DOC-ITR",
        assessment_year="2026-27",
        period=fy_period(2025),
        gross_receipts_paise=a_clean.REVENUE_PAISE,
        net_profit_paise=a_clean.PAT_PAISE,
    )
    bundle.add_doc(itr.document, itr.evidence, itr.model)
    fin_stmt = build_financial_statements(
        scenario_id=SCENARIO_ID,
        seed=seed,
        case_id=case_id,
        doc_id=f"{case_id}-DOC-FS",
        period=fy_period(2025),
        revenue_from_operations_paise=a_clean.REVENUE_PAISE,
        profit_after_tax_paise=a_clean.PAT_PAISE,
        depreciation_paise=a_clean.DEPRECIATION_PAISE,
        finance_cost_paise=a_clean.FINANCE_COST_PAISE,
        current_maturities_ltd_paise=a_clean.CURRENT_MATURITIES_PAISE,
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
        report_date=date(2026, 11, 20),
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


def build_scenario_b(
    seed: int, include_related_statements: bool = True
) -> tuple[CaseBundle, ScenarioLabel]:
    rng = Random(seed)  # noqa: S311 — seeded, deterministic fixture generation, never crypto
    variant_suffix = "" if include_related_statements else "_single_account"
    case_id = f"SYN-CASE-{SCENARIO_ID}{variant_suffix}-{seed:04d}"
    bundle = CaseBundle(scenario_id=SCENARIO_ID, seed=seed, case_id=case_id)

    party_a = make_party(rng, SCENARIO_ID, "A")
    party_b = make_party(rng, SCENARIO_ID, "B")
    party_c = make_party(rng, SCENARIO_ID, "C")

    a_txns = monthly_clean_txns(
        rng, party_a.key, PERIOD_START, 3, 8_000_000, payers_for(SCHEDULE_B)
    )
    a_txns.append(_cycle_leg(_LEG_1_DATE, "DR", party_b, "LEG1"))
    a_txns.append(_cycle_leg(_LEG_3_DATE, "CR", party_c, "LEG3"))
    stmt_a = build_bank_statement(
        scenario_id=SCENARIO_ID,
        seed=seed,
        case_id=case_id,
        doc_id=f"{case_id}-DOC-BANK-A",
        party=party_a,
        holder_role="APPLICANT",
        account_type="CURRENT",
        period_start=PERIOD_START,
        period_end=PERIOD_END,
        opening_balance_paise=20_000_000,
        planned_txns=a_txns,
    )
    bundle.add_bank_statement(stmt_a.document, stmt_a.evidence, stmt_a.statement)
    a_debit_ev_id = _find_cycle_ev_id(stmt_a.statement, "DR")
    a_credit_ev_id = _find_cycle_ev_id(stmt_a.statement, "CR")

    cycle_edges: list[CycleEdge] = []
    cited_ev_ids: list[str] = [a_debit_ev_id]
    expected_outcome: ExpectedOutcome
    expected_findings: tuple[ExpectedFinding, ...]

    if include_related_statements:
        b_txns = monthly_clean_txns(rng, party_b.key, PERIOD_START, 3, 6_000_000)
        b_txns.append(_cycle_leg(_LEG_1_DATE, "CR", party_a, "LEG1"))
        b_txns.append(_cycle_leg(_LEG_2_DATE, "DR", party_c, "LEG2"))
        stmt_b = build_bank_statement(
            scenario_id=SCENARIO_ID,
            seed=seed,
            case_id=case_id,
            doc_id=f"{case_id}-DOC-BANK-B",
            party=party_b,
            holder_role="RELATED_ENTITY",
            account_type="CURRENT",
            period_start=PERIOD_START,
            period_end=PERIOD_END,
            opening_balance_paise=15_000_000,
            planned_txns=b_txns,
        )
        bundle.add_bank_statement(stmt_b.document, stmt_b.evidence, stmt_b.statement)
        b_credit_ev_id = _find_cycle_ev_id(stmt_b.statement, "CR")
        b_debit_ev_id = _find_cycle_ev_id(stmt_b.statement, "DR")

        c_txns = monthly_clean_txns(rng, party_c.key, PERIOD_START, 3, 6_000_000)
        c_txns.append(_cycle_leg(_LEG_2_DATE, "CR", party_b, "LEG2"))
        c_txns.append(_cycle_leg(_LEG_3_DATE, "DR", party_a, "LEG3"))
        stmt_c = build_bank_statement(
            scenario_id=SCENARIO_ID,
            seed=seed,
            case_id=case_id,
            doc_id=f"{case_id}-DOC-BANK-C",
            party=party_c,
            holder_role="RELATED_ENTITY",
            account_type="CURRENT",
            period_start=PERIOD_START,
            period_end=PERIOD_END,
            opening_balance_paise=15_000_000,
            planned_txns=c_txns,
        )
        bundle.add_bank_statement(stmt_c.document, stmt_c.evidence, stmt_c.statement)
        c_credit_ev_id = _find_cycle_ev_id(stmt_c.statement, "CR")
        c_debit_ev_id = _find_cycle_ev_id(stmt_c.statement, "DR")

        gst = build_gst_return(  # W2-SW-13: after the statements, no RNG draw
            scenario_id=SCENARIO_ID,
            seed=seed,
            case_id=case_id,
            doc_id=f"{case_id}-DOC-GST",
            gstin_hash_value=gstin_hash(SCENARIO_ID, seed, party_a.key),
            period=quarter_period(2025, 1),
            taxable_outward_paise=GST_TAXABLE_PAISE,
            igst_paise=0,
            cgst_paise=GST_CGST_PAISE,
            sgst_paise=GST_SGST_PAISE,
        )
        bundle.add_doc(gst.document, gst.evidence, gst.model)

        cycle_edges = [
            CycleEdge(
                debit_ev_id=a_debit_ev_id,
                credit_ev_id=b_credit_ev_id,
                amount_paise=CYCLE_AMOUNT_PAISE,
            ),
            CycleEdge(
                debit_ev_id=b_debit_ev_id,
                credit_ev_id=c_credit_ev_id,
                amount_paise=CYCLE_AMOUNT_PAISE,
            ),
            CycleEdge(
                debit_ev_id=c_debit_ev_id,
                credit_ev_id=a_credit_ev_id,
                amount_paise=CYCLE_AMOUNT_PAISE,
            ),
        ]
        cited_ev_ids = [
            a_debit_ev_id,
            b_credit_ev_id,
            b_debit_ev_id,
            c_credit_ev_id,
            c_debit_ev_id,
            a_credit_ev_id,
        ]
        expected_outcome = "BLOCKED"
        defect_description = (
            "A -> B -> C -> A payment cycle of Rs 50,000 per leg, closing in 40 days (within "
            "the 90-day window), across three statements (CCR-003 item 1)."
        )
        expected_findings = (
            ExpectedFinding(
                code="CIRCULAR_TRADING", min_severity="HIGH", ev_ids=tuple(cited_ev_ids)
            ),
            # the plant's arithmetic: GST 23,600,000 vs A's credits 29,002,022 (1863 bp above, outside
            # the 1000 bp tolerance, so MEDIUM); the cycle sits on those same credits, so HIGH
            ExpectedFinding(
                code="GST_BANK_MISMATCH",
                min_severity="HIGH",
                ev_ids=(
                    *gst.field_ev_ids.values(),
                    *(t.ev_id for t in stmt_a.statement.transactions if t.direction == "CR"),
                ),
            ),
        )
    else:
        cited_ev_ids = [a_debit_ev_id, a_credit_ev_id]
        expected_outcome = "MULTIHOP_NOT_ASSESSABLE"
        defect_description = (
            "Only A's own statement is present; A shows a payment out and a matching payment "
            "back in, but B's and C's statements are missing so the 3-hop cycle cannot be "
            "confirmed. Expected: MULTIHOP_NOT_ASSESSABLE, not a clean pass (CCR-003 item 1)."
        )
        expected_findings = ()

    _add_applicant_documents(bundle, seed, case_id, party_a)

    label = ScenarioLabel(
        scenario_id=f"{SCENARIO_ID}{variant_suffix}",
        seed=seed,
        generator_version=bundle.generator_version,
        case_id=case_id,
        planted_defects=(
            PlantedDefect(
                kind="CIRCULAR_TRADING",
                ev_ids=tuple(cited_ev_ids),
                cycle_edges=tuple(cycle_edges),
                description=defect_description,
            ),
        ),
        expected_findings=expected_findings,
        expected_absent_codes=("HIDDEN_TEXT",),
        expected_outcome=expected_outcome,
        credit_buyers=credit_buyers(stmt_a.statement.transactions, SCHEDULE_B),
        notes=(
            "include_related_statements="
            f"{include_related_statements}; see CCR-003-004-decisions.md item 1."
        ),
    )
    return bundle, label
