"""A parsed loan application report -> the contract `LoanApplication` and its `Evidence` rows.

Runs in the parent, on an `ApplicationReport` the parent has already re-validated (it imports no PDF library).
`to_loan_application` is a pure function and never raises: anything the contract refuses becomes a result with
a catalogue code and a fixed string.

What comes from where:
- the document: applicant name, PAN, GSTIN, requested amount, tenure, purpose, date of commencement, and where
  each was printed. `applicant_identifiers` is the printed PAN when there is one (the same value, restated as
  the contract's identifier list, as the generator does), otherwise empty;
- the caller: case, document, hash of the document, run number.

`requested_amount_paise`, `tenure_months` and `purpose` are required by the contract. If the form does not print
all three (or one was refused), there is no `LoanApplication`: the result is a refusal (E-ING-010), never a
default amount, tenure or purpose.

Evidence ids are built only with `evidence_builder`: P per page (row 0), F per used field with the 1-based
ordinal of its printed line.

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
from saakshya.contracts.parsed import LoanApplication
from saakshya.ingestion.evidence_builder import field_ev_id, page_ev_id
from saakshya.ingestion.parsers.application.report import ApplicationReport

FIELD_INVALID_CODE: str = ERROR_CATALOGUE["E-ING-010"].code
DETAIL_REQUIRED_MISSING = "the form does not print a usable amount, tenure and purpose"
DETAIL_CONTRACT_REFUSED = "the parsed application does not satisfy the LoanApplication contract"


@dataclass(frozen=True, slots=True)
class ApplicationIdentity:
    case_id: str
    doc_id: str
    doc_sha256: str
    run_no: int


@dataclass(frozen=True, slots=True)
class ApplicationConversion:
    application: LoanApplication | None
    evidence: tuple[Evidence, ...]
    error_code: str | None
    detail: str

    @property
    def ok(self) -> bool:
        return self.application is not None


def _refused(detail: str) -> ApplicationConversion:
    return ApplicationConversion(None, (), FIELD_INVALID_CODE, detail)


def to_loan_application(
    report: ApplicationReport, identity: ApplicationIdentity
) -> ApplicationConversion:
    """Convert `report`. Returns a refusal, never raises."""
    if (
        report.requested_amount_paise is None
        or report.tenure_months is None
        or report.purpose is None
    ):
        return _refused(DETAIL_REQUIRED_MISSING)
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
                text_excerpt=f"Loan application page {page}",
                created_run_no=identity.run_no,
            )
            for page in range(1, report.page_count + 1)
        ]
        field_ev_ids: dict[str, str] = {}
        for ref in report.refs:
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
        application = LoanApplication(
            case_id=identity.case_id,
            doc_id=identity.doc_id,
            requested_amount_paise=report.requested_amount_paise,
            tenure_months=report.tenure_months,
            purpose=report.purpose,
            applicant_identifiers=(report.pan,) if report.pan is not None else (),
            applicant_name=report.applicant_name,
            pan=report.pan,
            gstin=report.gstin,
            date_of_commencement=report.date_of_commencement,
            field_ev_ids=field_ev_ids,
        )
    except (ValidationError, ValueError):
        return _refused(DETAIL_CONTRACT_REFUSED)
    return ApplicationConversion(application, tuple(evidence), None, "ok")
