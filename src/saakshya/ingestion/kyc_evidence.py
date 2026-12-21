"""A parsed KYC report -> the contract `KycPack` and its `Evidence` rows.

Runs in the parent, on a `KycReport` the parent has already re-validated (it imports no PDF library).
`to_kyc_pack` is a pure function and never raises: anything the contract refuses becomes a result with a
catalogue code and a fixed string.

What comes from where:
- the document: name, PAN, GSTIN, date of birth or incorporation, and where each was printed;
- the caller: case, document, hash of the document, run number, and `subject`, which comes from the officer's
  upload slot and never from document text (CCR-001 A4; `UNKNOWN` if the slot does not say).

Evidence ids are built only with `evidence_builder`: P per page (row 0), F per used field with the 1-based
ordinal of its printed line. `KycPack.field_ev_ids` maps each filled field to its F id. `related_persons` is
always empty here (PLANNED: a related person's `party_key` comes from Intake's party resolution, not the page).

Owner: Rishith (W3-RS-07, on Hansika's parser guide, R-HK-03)
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: IN PROGRESS (W3-RS-07). Not wired into `service.py` yet (Hansika's wire).
STATUS: see docs/architecture/ingestion/STATUS.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import ValidationError

from saakshya.contracts import ERROR_CATALOGUE
from saakshya.contracts.enums import ExtractionSource
from saakshya.contracts.evidence import Evidence
from saakshya.contracts.parsed import KycPack
from saakshya.ingestion.evidence_builder import field_ev_id, page_ev_id
from saakshya.ingestion.parsers.kyc.report import KycReport

FIELD_INVALID_CODE: str = ERROR_CATALOGUE["E-ING-010"].code
DETAIL_CONTRACT_REFUSED = "the parsed KYC record does not satisfy the KycPack contract"

KycSubject = Literal["APPLICANT", "PROMOTER", "GUARANTOR", "OTHER", "UNKNOWN"]


@dataclass(frozen=True, slots=True)
class KycIdentity:
    """What the PDF does not say. Supplied by the caller from the case and the officer's upload slot."""

    case_id: str
    doc_id: str
    doc_sha256: str
    run_no: int
    subject: KycSubject


@dataclass(frozen=True, slots=True)
class KycConversion:
    pack: KycPack | None
    evidence: tuple[Evidence, ...]
    error_code: str | None
    detail: str

    @property
    def ok(self) -> bool:
        return self.pack is not None


def to_kyc_pack(report: KycReport, identity: KycIdentity) -> KycConversion:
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
                text_excerpt=f"KYC record page {page}",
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
        pack = KycPack(
            subject=identity.subject,
            name=report.name,
            pan=report.pan,
            gstin=report.gstin,
            date_of_birth_or_incorporation=report.date_of_birth_or_incorporation,
            related_persons=(),
            field_ev_ids=field_ev_ids,
        )
    except (ValidationError, ValueError):
        return KycConversion(None, (), FIELD_INVALID_CODE, DETAIL_CONTRACT_REFUSED)
    return KycConversion(pack, tuple(evidence), None, "ok")
