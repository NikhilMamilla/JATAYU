"""Deterministic synthetic non-bank documents: GST/ITR returns, financial statements, KYC,
Udyam, bureau report and loan application, each with a `Document` + field-level `Evidence`.

Owner: Nikhil. Every paise field is an exact integer; every ratio-bearing field these models
carry (none do directly — DSCR itself is agent-computed, not generated here) would use Decimal.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Literal

from pydantic import BaseModel

from saakshya.contracts import (
    BureauReport,
    DocType,
    Document,
    Evidence,
    ExtractionSource,
    FinancialStatements,
    GstReturn,
    ItrReturn,
    KycPack,
    LoanApplication,
    Period,
    RelatedPerson,
    UdyamRecord,
)
from synthetic.generator.bank import RUN_NO
from synthetic.generator.ids import doc_sha256, ev_id
from synthetic.generator.party import Party

RelatedPersonRole = Literal[
    "DIRECTOR", "PROMOTER", "PARTNER", "PROPRIETOR", "GROUP_ENTITY", "GUARANTOR"
]
"""Mirrors `RelatedPerson.role` (parsed.py); no named alias is exported there to import."""

BureauReportKind = Literal["COMMERCIAL", "CONSUMER", "UNKNOWN"]
"""Mirrors `BureauReport.report_kind` (parsed.py)."""

DEFAULT_BUREAU_REPORT_KIND: BureauReportKind = "COMMERCIAL"
"""Every scenario applicant is a business (a private limited company), so its bureau report is
the commercial one, which is the report the Credit-Risk agent reads (W2-SW-12)."""

DEFAULT_BUREAU_HISTORY_MONTHS = 60
"""Months of credit history in the bureau report, as the scorecard reads it (R-SW-06 (c);
thin file under `thin_file_min_history_months`, 6). 60 is an established borrower, well clear of
the thin-file card; Rishith's R-HK-02 answer wins if it defines the field differently."""

UDYAM_STATE = "TS"
"""Udyam state letters matching the GSTIN state code 36 (R-SW-06 (b))."""


def udyam_number(seed: int) -> str:
    """`UDYAM-XX-00-0000000`, the format printed on the Udyam portal certificate (W2-SW-12).
    District `00` is not a real district, so the number stays visibly synthetic."""
    return f"UDYAM-{UDYAM_STATE}-00-{seed:07d}"


@dataclass(frozen=True)
class DocBundle:
    document: Document
    evidence: list[Evidence]
    field_ev_ids: dict[str, str]
    model: BaseModel


def _with_added_fields(
    case_id: str,
    doc_id: str,
    sha256: str,
    original: dict[str, str],
    added: dict[str, str],
) -> tuple[list[Evidence], dict[str, str]]:
    """The original fields keep their rows 1..n; fields added in W2-SW-12 take rows n+1.. (sorted),
    so every evidence id generated before the batch is unchanged (backward compatible)."""
    evidence, field_ev_ids = _field_evidence(case_id, doc_id, sha256, original)
    more, more_ids = _field_evidence(case_id, doc_id, sha256, added, first_row=len(original) + 1)
    return [*evidence, *more], {**field_ev_ids, **more_ids}


def _field_evidence(
    case_id: str, doc_id: str, sha256: str, fields: dict[str, str], *, first_row: int = 1
) -> tuple[list[Evidence], dict[str, str]]:
    """One kind-F `Evidence` per named field, in a stable (sorted) order so row numbers never
    depend on dict iteration order. Rows are 1-based (CCR-001 decision item 12(a)); row 0 is
    reserved for kind-P (whole-document) evidence. `first_row` lets a later batch of fields
    (W2-SW-12) follow the original rows, so no existing evidence id moves."""
    evidence: list[Evidence] = []
    field_ev_ids: dict[str, str] = {}
    for row, name in enumerate(sorted(fields), start=first_row):
        fev_id = ev_id(sha256, "F", page=1, row=row)
        evidence.append(
            Evidence(
                ev_id=fev_id,
                case_id=case_id,
                doc_id=doc_id,
                page=1,
                row=row,
                kind="F",
                extraction_source=ExtractionSource.PDF_TEXT,
                text_excerpt=fields[name][:200],
                created_run_no=RUN_NO,
            )
        )
        field_ev_ids[name] = fev_id
    return evidence, field_ev_ids


def build_gst_return(
    scenario_id: str,
    seed: int,
    case_id: str,
    doc_id: str,
    gstin_hash_value: str,
    period: Period,
    taxable_outward_paise: int,
    igst_paise: int,
    cgst_paise: int,
    sgst_paise: int,
) -> DocBundle:
    sha256 = doc_sha256(scenario_id, seed, doc_id)
    fields = {
        "taxable_outward_paise": str(taxable_outward_paise),
        "igst_paise": str(igst_paise),
        "cgst_paise": str(cgst_paise),
        "sgst_paise": str(sgst_paise),
    }
    evidence, field_ev_ids = _field_evidence(case_id, doc_id, sha256, fields)
    document = Document(
        doc_id=doc_id,
        case_id=case_id,
        sha256=sha256,
        doc_type=DocType.GST_RETURN_3B,
        page_count=1,
        size_bytes=2048,
    )
    model = GstReturn(
        form="GSTR3B",
        gstin_hash=gstin_hash_value,
        period=period,
        filing_frequency="QUARTERLY",
        filing_status="FILED",
        taxable_outward_paise=taxable_outward_paise,
        igst_paise=igst_paise,
        cgst_paise=cgst_paise,
        sgst_paise=sgst_paise,
        field_ev_ids=field_ev_ids,
    )
    return DocBundle(document=document, evidence=evidence, field_ev_ids=field_ev_ids, model=model)


def build_itr_return(
    scenario_id: str,
    seed: int,
    case_id: str,
    doc_id: str,
    assessment_year: str,
    period: Period,
    gross_receipts_paise: int,
    net_profit_paise: int,
) -> DocBundle:
    sha256 = doc_sha256(scenario_id, seed, doc_id)
    fields = {
        "gross_receipts_paise": str(gross_receipts_paise),
        "net_profit_paise": str(net_profit_paise),
    }
    evidence, field_ev_ids = _field_evidence(case_id, doc_id, sha256, fields)
    document = Document(
        doc_id=doc_id,
        case_id=case_id,
        sha256=sha256,
        doc_type=DocType.ITR,
        page_count=1,
        size_bytes=2048,
    )
    model = ItrReturn(
        assessment_year=assessment_year,
        period=period,
        gross_receipts_paise=gross_receipts_paise,
        net_profit_paise=net_profit_paise,
        presumptive_scheme="NONE",
        field_ev_ids=field_ev_ids,
    )
    return DocBundle(document=document, evidence=evidence, field_ev_ids=field_ev_ids, model=model)


def build_financial_statements(
    scenario_id: str,
    seed: int,
    case_id: str,
    doc_id: str,
    period: Period,
    revenue_from_operations_paise: int,
    profit_after_tax_paise: int,
    depreciation_paise: int,
    finance_cost_paise: int,
    current_maturities_ltd_paise: int | None,
) -> DocBundle:
    sha256 = doc_sha256(scenario_id, seed, doc_id)
    fields = {
        "revenue_from_operations_paise": str(revenue_from_operations_paise),
        "profit_after_tax_paise": str(profit_after_tax_paise),
        "depreciation_paise": str(depreciation_paise),
        "finance_cost_paise": str(finance_cost_paise),
    }
    added = (
        {}
        if current_maturities_ltd_paise is None
        else {"current_maturities_ltd_paise": str(current_maturities_ltd_paise)}
    )  # W2-SW-12 (R-SW-05): DSCR's fourth input now cites its own evidence
    evidence, field_ev_ids = _with_added_fields(case_id, doc_id, sha256, fields, added)
    document = Document(
        doc_id=doc_id,
        case_id=case_id,
        sha256=sha256,
        doc_type=DocType.FINANCIAL_STATEMENTS,
        page_count=1,
        size_bytes=2048,
    )
    model = FinancialStatements(
        period=period,
        months_in_period=12,
        audited=False,
        revenue_from_operations_paise=revenue_from_operations_paise,
        profit_after_tax_paise=profit_after_tax_paise,
        depreciation_paise=depreciation_paise,
        finance_cost_paise=finance_cost_paise,
        current_maturities_ltd_paise=current_maturities_ltd_paise,
        field_ev_ids=field_ev_ids,
    )
    return DocBundle(document=document, evidence=evidence, field_ev_ids=field_ev_ids, model=model)


def build_kyc_pack(
    scenario_id: str,
    seed: int,
    case_id: str,
    doc_id: str,
    party: Party,
    date_of_incorporation: date,
    related_persons: tuple[tuple[Party, RelatedPersonRole], ...] = (),
) -> DocBundle:
    sha256 = doc_sha256(scenario_id, seed, doc_id)
    fields = {"name": party.display_name, "pan": party.pan}
    evidence, field_ev_ids = _field_evidence(case_id, doc_id, sha256, fields)
    related: list[RelatedPerson] = []
    # Own range (100+), clear of the 1-based named-field rows above, as long as a KYC pack
    # names fewer than 99 fields -- always true here.
    for idx, (related_party, role) in enumerate(related_persons):
        related_ev_id = ev_id(sha256, "F", page=1, row=100 + idx)
        evidence.append(
            Evidence(
                ev_id=related_ev_id,
                case_id=case_id,
                doc_id=doc_id,
                page=1,
                row=100 + idx,
                kind="F",
                extraction_source=ExtractionSource.PDF_TEXT,
                text_excerpt=related_party.display_name[:200],
                created_run_no=RUN_NO,
            )
        )
        related.append(RelatedPerson(party_key=related_party.key, role=role, ev_id=related_ev_id))
    document = Document(
        doc_id=doc_id,
        case_id=case_id,
        sha256=sha256,
        doc_type=DocType.KYC,
        page_count=1,
        size_bytes=2048,
    )
    model = KycPack(
        subject="APPLICANT",
        name=party.display_name,
        pan=party.pan,
        date_of_birth_or_incorporation=date_of_incorporation,
        related_persons=tuple(related),
        field_ev_ids=field_ev_ids,
    )
    return DocBundle(document=document, evidence=evidence, field_ev_ids=field_ev_ids, model=model)


NIC_2008_SUBCLASS = {
    "A_clean": "10611",  # flour milling (class 1061, grain mill products)
    "B_circular": "25910",  # forging, pressing, stamping and roll-forming of metal (class 2591)
    "C_hidden_instruction": "25920",  # machining; treatment and coating of metals (class 2592)
}
"""NIC 2008, 5-digit sub-class, one per scenario, all in section C (manufacturing), none in a blocked
sector. ASSUMPTION (W3-NK-03b): the edition is NIC 2008, not NIC 2025; see the PR for sources. A
scenario that is not listed here has no Udyam record, so the lookup fails loudly (KeyError)."""


def build_udyam_record(
    scenario_id: str,
    seed: int,
    case_id: str,
    doc_id: str,
    party: Party,
    date_of_incorporation: date,
) -> DocBundle:
    sha256 = doc_sha256(scenario_id, seed, doc_id)
    registration_number = udyam_number(seed)
    fields = {"name": party.display_name, "registration_number": registration_number}
    evidence, field_ev_ids = _field_evidence(case_id, doc_id, sha256, fields)
    # W3-NK-03: pan and enterprise_class (POL-UDY-001) take rows 3 and 4, so rows 1 and 2 do not move
    more, more_ids = _field_evidence(
        case_id,
        doc_id,
        sha256,
        {"pan": party.pan, "enterprise_class": "MICRO"},
        first_row=len(fields) + 1,
    )
    evidence, field_ev_ids = [*evidence, *more], {**field_ev_ids, **more_ids}
    # W3-NK-03b: nic_code takes row 5, a third batch, so rows 1 to 4 do not move
    nic_code = NIC_2008_SUBCLASS[scenario_id]
    more, more_ids = _field_evidence(
        case_id, doc_id, sha256, {"nic_code": nic_code}, first_row=len(evidence) + 1
    )
    evidence, field_ev_ids = [*evidence, *more], {**field_ev_ids, **more_ids}
    document = Document(
        doc_id=doc_id,
        case_id=case_id,
        sha256=sha256,
        doc_type=DocType.UDYAM,
        page_count=1,
        size_bytes=1024,
    )
    model = UdyamRecord(
        case_id=case_id,
        doc_id=doc_id,
        registration_number=registration_number,
        name=party.display_name,
        pan=party.pan,
        enterprise_class="MICRO",
        nic_code=nic_code,
        date_of_incorporation=date_of_incorporation,
        field_ev_ids=field_ev_ids,
    )
    return DocBundle(document=document, evidence=evidence, field_ev_ids=field_ev_ids, model=model)


def build_bureau_report(
    scenario_id: str,
    seed: int,
    case_id: str,
    doc_id: str,
    party: Party,
    report_date: date,
    bureau_score: int,
    dpd30_12m_count: int,
    dpd90_24m_count: int,
    utilisation_bp: int,
    enquiries_6m_count: int,
    account_count: int,
    report_kind: BureauReportKind = DEFAULT_BUREAU_REPORT_KIND,
    history_months: int = DEFAULT_BUREAU_HISTORY_MONTHS,
) -> DocBundle:
    """`report_kind` and `history_months` (W2-SW-12) default for the business applicants the
    scenarios build; a scenario may pass its own (for example a thin file under 6 months)."""
    sha256 = doc_sha256(scenario_id, seed, doc_id)
    fields = {"bureau_score": str(bureau_score), "name": party.display_name}
    added = {"history_months": str(history_months), "report_kind": report_kind}
    evidence, field_ev_ids = _with_added_fields(case_id, doc_id, sha256, fields, added)
    counts = {  # R-RS-03: the four scorecard bureau factors cite their own F rows, after rows 1..4
        "dpd30_12m_count": str(dpd30_12m_count),
        "dpd90_24m_count": str(dpd90_24m_count),
        "enquiries_6m_count": str(enquiries_6m_count),
        "utilisation_bp": str(utilisation_bp),
    }
    more, more_ids = _field_evidence(
        case_id, doc_id, sha256, counts, first_row=len(fields) + len(added) + 1
    )
    evidence, field_ev_ids = [*evidence, *more], {**field_ev_ids, **more_ids}
    document = Document(
        doc_id=doc_id,
        case_id=case_id,
        sha256=sha256,
        doc_type=DocType.BUREAU_REPORT,
        page_count=1,
        size_bytes=1024,
    )
    model = BureauReport(
        case_id=case_id,
        doc_id=doc_id,
        bureau_score=bureau_score,
        report_date=report_date,
        history_months=history_months,
        report_kind=report_kind,
        dpd30_12m_count=dpd30_12m_count,
        dpd90_24m_count=dpd90_24m_count,
        utilisation_bp=utilisation_bp,
        enquiries_6m_count=enquiries_6m_count,
        account_count=account_count,
        name=party.display_name,
        pan=party.pan,
        field_ev_ids=field_ev_ids,
    )
    return DocBundle(document=document, evidence=evidence, field_ev_ids=field_ev_ids, model=model)


def build_loan_application(
    scenario_id: str,
    seed: int,
    case_id: str,
    doc_id: str,
    party: Party,
    requested_amount_paise: int,
    tenure_months: int,
    purpose: str,
    date_of_commencement: date,
    hidden_text_excerpt: str | None = None,
) -> DocBundle:
    """`hidden_text_excerpt`, when given, adds one extra kind-S (scan signal) `Evidence` row
    carrying untrusted document text — never followed as an instruction by anything that reads
    it (PROJECT_BRAIN.md "Security and privacy"). Used only by scenario C."""
    sha256 = doc_sha256(scenario_id, seed, doc_id)
    fields = {"requested_amount_paise": str(requested_amount_paise), "purpose": purpose}
    added = {  # W2-SW-12: the identity fields the Credit-Risk checks read now cite evidence
        "applicant_name": party.display_name,
        "pan": party.pan,
        "gstin": party.gstin,
        "date_of_commencement": date_of_commencement.isoformat(),
    }
    evidence, field_ev_ids = _with_added_fields(case_id, doc_id, sha256, fields, added)
    hidden_ev_id: str | None = None
    if hidden_text_excerpt is not None:
        hidden_ev_id = ev_id(sha256, "S", page=1, row=1)
        evidence.append(
            Evidence(
                ev_id=hidden_ev_id,
                case_id=case_id,
                doc_id=doc_id,
                page=1,
                row=1,
                kind="S",
                extraction_source=ExtractionSource.RULE,
                text_excerpt=hidden_text_excerpt[:200],
                created_run_no=RUN_NO,
            )
        )
    document = Document(
        doc_id=doc_id,
        case_id=case_id,
        sha256=sha256,
        doc_type=DocType.LOAN_APPLICATION,
        page_count=1,
        size_bytes=1024,
    )
    model = LoanApplication(
        case_id=case_id,
        doc_id=doc_id,
        requested_amount_paise=requested_amount_paise,
        tenure_months=tenure_months,
        purpose=purpose,
        applicant_identifiers=(party.pan,),
        applicant_name=party.display_name,
        pan=party.pan,
        gstin=party.gstin,
        date_of_commencement=date_of_commencement,
        field_ev_ids=field_ev_ids,
    )
    bundle = DocBundle(document=document, evidence=evidence, field_ev_ids=field_ev_ids, model=model)
    if hidden_ev_id is not None:
        bundle.field_ev_ids["_hidden_instruction_ev_id"] = hidden_ev_id
    return bundle
