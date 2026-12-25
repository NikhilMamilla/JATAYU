"""The GSTR-3B parse as the child's strict report (PARSER_GUIDE section 2, step 5).

Owner: Sathwik (W3-SW-01). Layer: L2 (ingestion). Child side only: it imports the parser, which
imports the PDF library, so the parent never imports this module (it imports only
`child/results.py`).

`gst3b_parse_report(data, max_pages=...)` is what the child task returns as JSON. The task itself lives
in `child/tasks.py` (an exact-name allow-list; Hansika adds the wire):

    def ingest_gst3b(data, params):
        check = FileCheckReport.model_validate_json(validate_pdf(data, params))
        limits = IngestLimits(**params["limits"])
        parse = gst3b_parse_report(data, max_pages=limits.max_pages) if check.ok else None
        return GstIngestReport(check=check, parse=parse).model_dump_json().encode()

Status: WORKING on the synthetic G1 layout only.
"""

from __future__ import annotations

from saakshya.ingestion.child.results import (
    GstBreakReport,
    GstParseReport,
    GstPositionReport,
    GstReturnReport,
    IssueReport,
)
from saakshya.ingestion.parsers.gst.parse import ParsedGstReturn, parse_gst3b


def gst_return_report(parsed: ParsedGstReturn) -> GstReturnReport:
    """The parse result as a report. Raises only if the parser broke its own invariants (a bug the
    child reports as a crash), never for document content."""

    def paise(name: str) -> int | None:
        read = parsed.amounts.get(name)
        return None if read is None else read.paise

    stated = parsed.stated
    return GstReturnReport(
        profile_id=parsed.profile_id,
        page_count=parsed.page_count,
        gstin_masked=parsed.gstin_masked,
        legal_name=parsed.legal_name,
        period_start=parsed.period_start,
        period_end=parsed.period_end,
        filing_frequency=parsed.filing_frequency,
        filing_status=parsed.filing_status,
        filed_on=parsed.filed_on,
        taxable_outward_paise=paise("taxable_outward_paise"),
        zero_rated_paise=paise("zero_rated_paise"),
        nil_exempt_paise=paise("nil_exempt_paise"),
        non_gst_paise=paise("non_gst_paise"),
        igst_paise=paise("igst_paise"),
        cgst_paise=paise("cgst_paise"),
        sgst_paise=paise("sgst_paise"),
        cess_paise=paise("cess_paise"),
        stated_taxable_paise=stated.get("taxable"),
        stated_igst_paise=stated.get("igst"),
        stated_cgst_paise=stated.get("cgst"),
        stated_sgst_paise=stated.get("sgst"),
        stated_cess_paise=stated.get("cess"),
        stated_liability_paise=stated.get("liability"),
        positions=tuple(
            GstPositionReport.model_validate({"field": name, "page": page, "ordinal": ordinal})
            for name, (page, ordinal) in sorted(parsed.positions.items(), key=lambda kv: kv[1])
        ),
        issues=tuple(
            IssueReport(code=i.code, kind=i.kind, page=i.page, line=i.line) for i in parsed.issues
        ),
        breaks=tuple(
            GstBreakReport(
                kind=b.kind, stated_paise=b.stated_paise, computed_paise=b.computed_paise
            )
            for b in parsed.breaks
        ),
        ignored_lines=parsed.ignored_lines,
    )


def gst3b_parse_report(data: bytes, *, max_pages: int) -> GstParseReport:
    """Parse `data` and return the report: a return, or the parser's failure code and fixed detail."""
    result = parse_gst3b(data, max_pages=max_pages)
    if result.gst_return is None:
        failure = result.failure
        assert failure is not None
        return GstParseReport(
            gst_return=None, failure_code=failure.code, failure_detail=failure.detail
        )
    return GstParseReport(
        gst_return=gst_return_report(result.gst_return), failure_code=None, failure_detail=None
    )
