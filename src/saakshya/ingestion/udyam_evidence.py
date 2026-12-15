"""A parsed Udyam report -> the contract `UdyamRecord` and its `Evidence` rows.

Runs in the parent, on a `UdyamReport` the parent has already re-validated (it imports no PDF library).
`to_udyam_record` is a pure function and never raises: anything the contract refuses becomes a result with a
catalogue code and a fixed string, never document text.

What comes from where:
- the document: registration number, name, type of enterprise, PAN, date of incorporation, NIC code, and where
  each was printed;
- the caller (the case and the upload, not the PDF): case, document, hash of the document, run number.

Evidence ids are built only with `evidence_builder` (so only with `contracts.ids.make_ev_id`):
- P: one per physical page 1..page_count, row 0;
- F: one per used field, on the page where it was printed, with its 1-based ordinal among the field lines on
  that page. `UdyamRecord.field_ev_ids` maps each filled field (the model's own field names) to its F id, so
  every fact the policy and Credit-Risk read (`pan`, `enterprise_class`, `nic_code`, ...) cites the line it
  came from. A field the certificate does not print stays `None` and has no id.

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
from saakshya.contracts.parsed import UdyamRecord
from saakshya.ingestion.evidence_builder import field_ev_id, page_ev_id
from saakshya.ingestion.parsers.udyam.report import UdyamReport

FIELD_INVALID_CODE: str = ERROR_CATALOGUE["E-ING-010"].code
DETAIL_CONTRACT_REFUSED = "the parsed certificate does not satisfy the UdyamRecord contract"


@dataclass(frozen=True, slots=True)
class UdyamIdentity:
    """What the PDF does not say. Supplied by the caller from the case and the upload."""

    case_id: str
    doc_id: str
    doc_sha256: str
    run_no: int


@dataclass(frozen=True, slots=True)
class UdyamConversion:
    record: UdyamRecord | None
    evidence: tuple[Evidence, ...]
    """P rows for every page, then F rows in the order of `report.refs`."""
    error_code: str | None
    detail: str

    @property
    def ok(self) -> bool:
        return self.record is not None


def to_udyam_record(report: UdyamReport, identity: UdyamIdentity) -> UdyamConversion:
    """Convert `report`. Returns a refusal, never raises."""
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
                text_excerpt=f"Udyam certificate page {page}",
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
        record = UdyamRecord(
            case_id=identity.case_id,
            doc_id=identity.doc_id,
            registration_number=report.registration_number,
            name=report.name,
            pan=report.pan,
            enterprise_class=report.enterprise_class,
            date_of_incorporation=report.date_of_incorporation,
            nic_code=report.nic_code,
            field_ev_ids=field_ev_ids,
        )
    except (ValidationError, ValueError):
        return UdyamConversion(None, (), FIELD_INVALID_CODE, DETAIL_CONTRACT_REFUSED)
    return UdyamConversion(record, tuple(evidence), None, "ok")
