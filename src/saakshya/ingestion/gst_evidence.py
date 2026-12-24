"""A parsed GSTR-3B report -> the contract `GstReturn` and its `Evidence` rows.

Owner: Sathwik (W3-SW-01, PARSER_GUIDE section 2, step 6). Layer: L2 (ingestion). Allowed imports:
contracts and this package (no PDF library: it runs in the parent, on a `GstReturnReport` the parent
has already re-validated).

`to_gst_return` is a pure function and never raises: anything the contract refuses becomes a result
with E-ING-010 and a fixed string, never document text.

What comes from where:
- the document: the period, filing frequency, filing status, date of filing and every amount, as
  printed;
- the caller (the case and the upload, not the PDF): case, document, hash of the document, run number,
  and the GSTIN HASH. This module never computes that hash: no real GSTIN is hashed or stored until the
  HMAC scheme exists (decision 38, the J2 gate). The masked GSTIN the parser kept is not a contract
  field and is not carried.

Evidence ids are built only with `evidence_builder` (so only with `contracts.ids.make_ev_id`):
- P: one per physical page 1..page_count, row 0;
- F: one per field the parser read, at its page and its 1-based ordinal on that page; the model's
  `field_ev_ids` maps each such field name to its F id.

Nothing is invented or repaired. A missing period, filing frequency or outward taxable value is a
refusal; every optional amount and the date of filing stay `None` when not printed; a status the page
does not state is `UNKNOWN`. A break does not stop the conversion: the values are kept as printed and the
break stays in the report, for the Intake agent to turn into a finding.

Status: WORKING on reports from the synthetic G1 layout. Not yet wired: the child task and the service
branch (Hansika, PARSER_GUIDE section 6).
"""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import ValidationError

from saakshya.contracts import ERROR_CATALOGUE
from saakshya.contracts.enums import ExtractionSource
from saakshya.contracts.evidence import Evidence
from saakshya.contracts.parsed import GstReturn
from saakshya.ingestion.child.results import GstReturnReport
from saakshya.ingestion.evidence_builder import field_ev_id, page_ev_id
from saakshya.ingestion.periods import period_from_dates

FIELD_INVALID_CODE: str = ERROR_CATALOGUE["E-ING-010"].code

DETAIL_NO_PERIOD = "the return does not print a readable period"
DETAIL_NO_FREQUENCY = "the return does not print its filing frequency"
DETAIL_NO_TAXABLE = "the return does not print its outward taxable value"
DETAIL_CONTRACT_REFUSED = "the parsed return does not satisfy the GstReturn contract"


@dataclass(frozen=True, slots=True)
class GstIdentity:
    """What the PDF does not say. Supplied by the caller from the case and the upload."""

    case_id: str
    doc_id: str
    doc_sha256: str
    run_no: int
    gstin_hash: str
    """Lowercase hex SHA-256, produced by the caller. Never computed here (J2 gate)."""


@dataclass(frozen=True, slots=True)
class GstConversion:
    gst_return: GstReturn | None
    evidence: tuple[Evidence, ...]
    """P rows for every page, then F rows in reading order."""
    page_ev_ids: tuple[str, ...]
    error_code: str | None
    detail: str

    @property
    def ok(self) -> bool:
        return self.gst_return is not None


def _refused(detail: str) -> GstConversion:
    return GstConversion(None, (), (), FIELD_INVALID_CODE, detail)


def to_gst_return(report: GstReturnReport, identity: GstIdentity) -> GstConversion:
    """Convert `report`. Returns a refusal, never raises."""
    if report.period_start is None or report.period_end is None:
        return _refused(DETAIL_NO_PERIOD)
    period = period_from_dates(report.period_start, report.period_end)
    if period is None:
        return _refused(DETAIL_NO_PERIOD)
    if report.filing_frequency is None:
        return _refused(DETAIL_NO_FREQUENCY)
    if report.taxable_outward_paise is None:
        return _refused(DETAIL_NO_TAXABLE)
    try:
        sha = identity.doc_sha256
        page_ids = tuple(page_ev_id(sha, page) for page in range(1, report.page_count + 1))
        evidence: list[Evidence] = [
            Evidence(
                ev_id=ev_id,
                case_id=identity.case_id,
                doc_id=identity.doc_id,
                page=page,
                row=0,
                kind="P",
                extraction_source=ExtractionSource.PDF_TEXT,
                text_excerpt=f"GSTR-3B return page {page}",
                created_run_no=identity.run_no,
            )
            for page, ev_id in enumerate(page_ids, start=1)
        ]
        field_ids: dict[str, str] = {}
        for position in sorted(report.positions, key=lambda p: (p.page, p.ordinal)):
            ev_id = field_ev_id(sha, position.page, position.ordinal)
            field_ids[position.field] = ev_id
            evidence.append(
                Evidence(
                    ev_id=ev_id,
                    case_id=identity.case_id,
                    doc_id=identity.doc_id,
                    page=position.page,
                    row=position.ordinal,
                    kind="F",
                    extraction_source=ExtractionSource.PDF_TEXT,
                    text_excerpt=f"GSTR-3B return field {position.field}",
                    created_run_no=identity.run_no,
                )
            )
        gst_return = GstReturn(
            form="GSTR3B",
            gstin_hash=identity.gstin_hash,
            legal_name=report.legal_name,
            period=period,
            filing_frequency=report.filing_frequency,
            filing_status=report.filing_status,
            taxable_outward_paise=report.taxable_outward_paise,
            zero_rated_paise=report.zero_rated_paise,
            nil_exempt_paise=report.nil_exempt_paise,
            non_gst_paise=report.non_gst_paise,
            igst_paise=report.igst_paise,
            cgst_paise=report.cgst_paise,
            sgst_paise=report.sgst_paise,
            cess_paise=report.cess_paise,
            filed_on=report.filed_on,
            field_ev_ids=field_ids,
        )
    except (ValidationError, ValueError):
        return _refused(DETAIL_CONTRACT_REFUSED)
    return GstConversion(gst_return, tuple(evidence), page_ids, None, "ok")
