"""A parsed financial-statements report -> the contract `FinancialStatements` and its `Evidence` rows.

Owner: Sathwik (W3-SW-01, PARSER_GUIDE section 2, step 6). Layer: L2 (ingestion). Allowed imports:
contracts and this package (no PDF library: it runs in the parent, on a `FinancialsReport` the parent
has already re-validated).

`to_financial_statements` is a pure function and never raises: anything the contract refuses becomes a
result with E-ING-010 and a fixed string, never document text.

What comes from where:
- the document: the period, months in the period, the audit status, and every amount, as printed;
- the caller (the case and the upload, not the PDF): case, document, hash of the document, run number.

Evidence ids are built only with `evidence_builder` (so only with `contracts.ids.make_ev_id`):
- P: one per physical page 1..page_count, row 0;
- F: one per field the parser read, at its page and its 1-based ordinal on that page; the model's
  `field_ev_ids` maps each such field name to its F id.

Nothing is invented or repaired. A missing period, months in the period, revenue, profit after tax,
depreciation or finance cost is a refusal; a missing current maturity or total borrowings stays `None`;
`audited` stays `None` unless the page said it. A PROFIT break does not stop the conversion: the values
are kept as printed and the break stays in the report, for the Intake agent to turn into a finding.
Operating expenses are printed and checked but are not a contract field, so they are not carried.

Status: WORKING on reports from the synthetic F1 layout. Not yet wired: the child task and the service
branch (Hansika, PARSER_GUIDE section 6).
"""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import ValidationError

from saakshya.contracts import ERROR_CATALOGUE
from saakshya.contracts.enums import ExtractionSource
from saakshya.contracts.evidence import Evidence
from saakshya.contracts.parsed import FinancialStatements
from saakshya.ingestion.child.results import FinancialsReport
from saakshya.ingestion.evidence_builder import field_ev_id, page_ev_id
from saakshya.ingestion.periods import period_from_dates

FIELD_INVALID_CODE: str = ERROR_CATALOGUE["E-ING-010"].code

DETAIL_NO_PERIOD = "the statements do not print a readable period"
DETAIL_NO_MONTHS = "the statements do not print the months in the period"
DETAIL_MISSING_LINE = "the statements do not print a line the contract requires"
DETAIL_CONTRACT_REFUSED = "the parsed statements do not satisfy the FinancialStatements contract"


@dataclass(frozen=True, slots=True)
class FinancialsIdentity:
    """What the PDF does not say. Supplied by the caller from the case and the upload."""

    case_id: str
    doc_id: str
    doc_sha256: str
    run_no: int


@dataclass(frozen=True, slots=True)
class FinancialsConversion:
    statements: FinancialStatements | None
    evidence: tuple[Evidence, ...]
    """P rows for every page, then F rows in reading order."""
    page_ev_ids: tuple[str, ...]
    error_code: str | None
    detail: str

    @property
    def ok(self) -> bool:
        return self.statements is not None


def _refused(detail: str) -> FinancialsConversion:
    return FinancialsConversion(None, (), (), FIELD_INVALID_CODE, detail)


def to_financial_statements(
    report: FinancialsReport, identity: FinancialsIdentity
) -> FinancialsConversion:
    """Convert `report`. Returns a refusal, never raises."""
    if report.period_start is None or report.period_end is None:
        return _refused(DETAIL_NO_PERIOD)
    period = period_from_dates(report.period_start, report.period_end)
    if period is None:
        return _refused(DETAIL_NO_PERIOD)
    if report.months_in_period is None:
        return _refused(DETAIL_NO_MONTHS)
    revenue = report.revenue_from_operations_paise
    profit = report.profit_after_tax_paise
    depreciation = report.depreciation_paise
    finance = report.finance_cost_paise
    if revenue is None or profit is None or depreciation is None or finance is None:
        return _refused(DETAIL_MISSING_LINE)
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
                text_excerpt=f"Financial statements page {page}",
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
                    text_excerpt=f"Financial statements field {position.field}",
                    created_run_no=identity.run_no,
                )
            )
        statements = FinancialStatements(
            period=period,
            months_in_period=report.months_in_period,
            audited=report.audited,
            entity_name=report.entity_name,
            revenue_from_operations_paise=revenue,
            profit_after_tax_paise=profit,
            depreciation_paise=depreciation,
            finance_cost_paise=finance,
            current_maturities_ltd_paise=report.current_maturities_ltd_paise,
            total_borrowings_paise=report.total_borrowings_paise,
            field_ev_ids=field_ids,
        )
    except (ValidationError, ValueError):
        return _refused(DETAIL_CONTRACT_REFUSED)
    return FinancialsConversion(statements, tuple(evidence), page_ids, None, "ok")
