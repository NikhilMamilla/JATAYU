"""The financial-statements parse as the child's strict report (PARSER_GUIDE section 2, step 5).

Owner: Sathwik (W3-SW-01). Layer: L2 (ingestion). Child side only: it imports the parser, which
imports the PDF library, so the parent never imports this module (it imports only
`child/results.py`).

`financials_parse_report(data, max_pages=...)` is what the child task returns as JSON. The task itself
lives in `child/tasks.py` (an exact-name allow-list; Hansika adds the wire):

    def ingest_financials(data, params):
        check = FileCheckReport.model_validate_json(validate_pdf(data, params))
        limits = IngestLimits(**params["limits"])
        parse = financials_parse_report(data, max_pages=limits.max_pages) if check.ok else None
        return FinancialsIngestReport(check=check, parse=parse).model_dump_json().encode()

Status: WORKING on the synthetic F1 layout only.
"""

from __future__ import annotations

from saakshya.ingestion.child.results import (
    FieldPositionReport,
    FinancialsBreakReport,
    FinancialsParseReport,
    FinancialsReport,
    IssueReport,
)
from saakshya.ingestion.parsers.financials.parse import (
    OPEX,
    ParsedFinancialStatements,
    parse_financial_statements,
)


def statements_report(parsed: ParsedFinancialStatements) -> FinancialsReport:
    """The parse result as a report. Raises only if the parser broke its own invariants (a bug the
    child reports as a crash), never for document content."""

    def paise(name: str) -> int | None:
        read = parsed.amounts.get(name)
        return None if read is None else read.paise

    return FinancialsReport(
        profile_id=parsed.profile_id,
        page_count=parsed.page_count,
        period_start=parsed.period_start,
        period_end=parsed.period_end,
        months_in_period=parsed.months_in_period,
        audited=parsed.audited,
        entity_name=parsed.entity_name,
        revenue_from_operations_paise=paise("revenue_from_operations_paise"),
        operating_expenses_paise=paise(OPEX),
        depreciation_paise=paise("depreciation_paise"),
        finance_cost_paise=paise("finance_cost_paise"),
        profit_after_tax_paise=paise("profit_after_tax_paise"),
        current_maturities_ltd_paise=paise("current_maturities_ltd_paise"),
        total_borrowings_paise=paise("total_borrowings_paise"),
        positions=tuple(
            FieldPositionReport.model_validate({"field": name, "page": page, "ordinal": ordinal})
            for name, (page, ordinal) in sorted(parsed.positions.items(), key=lambda kv: kv[1])
        ),
        issues=tuple(
            IssueReport(code=i.code, kind=i.kind, page=i.page, line=i.line) for i in parsed.issues
        ),
        breaks=tuple(
            FinancialsBreakReport(
                kind=b.kind, stated_paise=b.stated_paise, computed_paise=b.computed_paise
            )
            for b in parsed.breaks
        ),
        ignored_lines=parsed.ignored_lines,
    )


def financials_parse_report(data: bytes, *, max_pages: int) -> FinancialsParseReport:
    """Parse `data` and return the report: statements, or the parser's failure code and fixed detail."""
    result = parse_financial_statements(data, max_pages=max_pages)
    if result.statements is None:
        failure = result.failure
        assert failure is not None
        return FinancialsParseReport(
            statements=None, failure_code=failure.code, failure_detail=failure.detail
        )
    return FinancialsParseReport(
        statements=statements_report(result.statements), failure_code=None, failure_detail=None
    )
