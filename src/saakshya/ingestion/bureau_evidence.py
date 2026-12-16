"""A parsed bureau summary -> the contract `BureauReport` and its `Evidence` rows.

Runs in the parent, on a `BureauSummaryReport` the parent has already re-validated (it imports no PDF library).
`to_bureau_report` is a pure function and never raises: anything the contract refuses becomes a result with a
catalogue code and a fixed string, never document text.

What comes from where:
- the document: report type, name, PAN, report date, score, history months, account count, the two
  delinquency counts, utilisation and enquiries, each from the printed summary only (R-HK-02), and where each
  was printed;
- the caller (the case and the upload, not the PDF): case, document, hash of the document, run number.

Evidence ids are built only with `evidence_builder`: P per page (row 0), and F per used field with the 1-based
ordinal of its printed line. `BureauReport.field_ev_ids` maps each printed field to its F id; a field the
report does not print stays `None` (`UNKNOWN` for the report type) and has no id. `bureau_score is None` is
read by the Credit-Risk agent as "no history" (the contract's meaning): this module never invents a score.

Owner: Rishith (W3-RS-07, on Hansika's parser guide, R-HK-03)
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: IN PROGRESS (W3-RS-07). Not wired into `service.py` yet (Hansika's wire).
STATUS: see docs/architecture/ingestion/STATUS.md.
"""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import ValidationError

from saakshya.contracts import ERROR_CATALOGUE
from saakshya.contracts.enums import ExtractionSource
from saakshya.contracts.evidence import Evidence
from saakshya.contracts.parsed import BureauReport
from saakshya.ingestion.evidence_builder import field_ev_id, page_ev_id
from saakshya.ingestion.parsers.bureau.report import BureauSummaryReport

FIELD_INVALID_CODE: str = ERROR_CATALOGUE["E-ING-010"].code
DETAIL_CONTRACT_REFUSED = "the parsed bureau report does not satisfy the BureauReport contract"


@dataclass(frozen=True, slots=True)
class BureauIdentity:
    """What the PDF does not say. Supplied by the caller from the case and the upload."""

    case_id: str
    doc_id: str
    doc_sha256: str
    run_no: int


@dataclass(frozen=True, slots=True)
class BureauConversion:
    report: BureauReport | None
    evidence: tuple[Evidence, ...]
    """P rows for every page, then F rows in the order of `summary.refs`."""
    error_code: str | None
    detail: str

    @property
    def ok(self) -> bool:
        return self.report is not None


def to_bureau_report(summary: BureauSummaryReport, identity: BureauIdentity) -> BureauConversion:
    """Convert `summary`. Returns a refusal, never raises."""
    try:
        sha = identity.doc_sha256
        evidence: list[Evidence] = [
            Evidence(
                ev_id=page_ev_id(sha, page),
                case_id=identity.case_id,
                doc_id=identity.doc_id,
                page=page,
                row=0,
                kind="P",
                extraction_source=ExtractionSource.PDF_TEXT,
                text_excerpt=f"Bureau report page {page}",
                created_run_no=identity.run_no,
            )
            for page in range(1, summary.page_count + 1)
        ]
        field_ev_ids: dict[str, str] = {}
        for ref in summary.refs:
            ev_id = field_ev_id(sha, ref.page, ref.ordinal)
            field_ev_ids[ref.field] = ev_id
            evidence.append(
                Evidence(
                    ev_id=ev_id,
                    case_id=identity.case_id,
                    doc_id=identity.doc_id,
                    page=ref.page,
                    row=ref.ordinal,
                    kind="F",
                    extraction_source=ExtractionSource.PDF_TEXT,
                    text_excerpt=ref.text,
                    created_run_no=identity.run_no,
                )
            )
        report = BureauReport(
            case_id=identity.case_id,
            doc_id=identity.doc_id,
            bureau_score=summary.bureau_score,
            report_date=summary.report_date,
            history_months=summary.history_months,
            report_kind=summary.report_kind,
            dpd30_12m_count=summary.dpd30_12m_count,
            dpd90_24m_count=summary.dpd90_24m_count,
            utilisation_bp=summary.utilisation_bp,
            enquiries_6m_count=summary.enquiries_6m_count,
            account_count=summary.account_count,
            name=summary.name,
            pan=summary.pan,
            field_ev_ids=field_ev_ids,
        )
    except (ValidationError, ValueError):
        return BureauConversion(None, (), FIELD_INVALID_CODE, DETAIL_CONTRACT_REFUSED)
    return BureauConversion(report, tuple(evidence), None, "ok")
