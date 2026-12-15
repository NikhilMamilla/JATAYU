"""Parse one credit bureau report PDF into its printed summary values, each with the place it was printed.

`parse_bureau_report` runs only in the child process. It never raises (except `MemoryError`, which the child
reports as E-ING-002) and never repairs or derives a value.

How a page is read (anchored on labels, never on stored coordinates), the same way as the Udyam parser:
1. words are grouped into lines by their top edge;
2. a document is a bureau report only if its first non-empty line is exactly the title (else E-ING-004);
3. a field line is `<label> : <value>`; the label is matched exactly, in lowercase and ASCII only, against
   the fixed table `LABELS`. Every other line (the account table included) is ignored:
   R-HK-02, no value is ever counted from account rows or derived from an account's open date;
4. each field line takes the next 1-based ordinal on its page, whether or not its value is used.

Structure checks (ASCII only; nothing repaired): report type exactly `COMMERCIAL` or `CONSUMER`; PAN
`AAAAA9999A`; name printable ASCII; report date `dd/mm/yyyy`; counts and the score as plain whole numbers
(no sign, grouping or leading zero); utilisation a percentage with exactly two decimals, 0.00 to 100.00, read
into basis points. E-ING-010 for a value that fails its rule, E-ING-008 for a date not in the declared format,
E-ING-009 for one field printed with two values.

Owner: Rishith (W3-RS-07, on Hansika's parser guide, R-HK-03)
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: IN PROGRESS (W3-RS-07).
STATUS: see docs/architecture/ingestion/STATUS.md.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from saakshya.contracts import ERROR_CATALOGUE
from saakshya.ingestion.normalize.dates import parse_date
from saakshya.ingestion.parsers.bank.extract import (
    CPT,
    ExtractionError,
    Word,
    extract_pages,
)
from saakshya.ingestion.parsers.bureau.report import (
    COUNT_PATTERN,
    NAME_PATTERN,
    PAN_PATTERN,
    PERCENT_PATTERN,
    BureauField,
    BureauFieldRef,
    BureauIssueReport,
    BureauParseReport,
    BureauSummaryReport,
    ReportKind,
)

CRASH_CODE: str = ERROR_CATALOGUE["E-ING-003"].code
UNSUPPORTED_LAYOUT_CODE: str = ERROR_CATALOGUE["E-ING-004"].code
AMBIGUOUS_CODE: str = ERROR_CATALOGUE["E-ING-008"].code
CONFLICT_CODE: str = ERROR_CATALOGUE["E-ING-009"].code
FIELD_INVALID_CODE: str = ERROR_CATALOGUE["E-ING-010"].code

DATE_FORMAT = "%d/%m/%Y"
MAX_PAGES = 20
LINE_TOLERANCE = 3 * CPT

DETAIL_UNREADABLE = "the file could not be read as a PDF with text"
DETAIL_NOT_BUREAU = "no bureau report title was found"
DETAIL_NO_FIELDS = "the report prints no summary field of a known label"

# The whole printed title, in lowercase. Only the document's first non-empty line is compared with it, by equality
# (Hansika's review, Tue 15 Dec): a title inside a field value, on a later line or with other words is not a title.
TITLE_KEY = "credit bureau report (synthetic)"
LABELS: dict[str, BureauField] = {
    "report type": "report_kind",
    "name": "name",
    "pan": "pan",
    "report date": "report_date",
    "bureau score": "bureau_score",
    "credit history (months)": "history_months",
    "number of accounts": "account_count",
    "accounts 30+ dpd (last 12 months)": "dpd30_12m_count",
    "accounts 90+ dpd (last 24 months)": "dpd90_24m_count",
    "credit utilisation (%)": "utilisation_bp",
    "enquiries (last 6 months)": "enquiries_6m_count",
}
REPORT_KINDS: dict[str, ReportKind] = {"COMMERCIAL": "COMMERCIAL", "CONSUMER": "CONSUMER"}

_PAN = re.compile(PAN_PATTERN)
_NAME = re.compile(NAME_PATTERN)
_COUNT = re.compile(COUNT_PATTERN)
_PERCENT = re.compile(PERCENT_PATTERN)

Value = str | int | date


@dataclass(frozen=True, slots=True)
class _Seen:
    field: BureauField
    text: str
    page: int
    ordinal: int


def _lines(words: tuple[Word, ...]) -> list[list[Word]]:
    lines: list[list[Word]] = []
    top = 0
    for word in sorted(words, key=lambda w: (w.top, w.x0)):
        if lines and word.top - top < LINE_TOLERANCE:
            lines[-1].append(word)
        else:
            lines.append([word])
            top = word.top
    return [sorted(line, key=lambda w: w.x0) for line in lines]


def _label(words: list[str]) -> str | None:
    """A printed label (or title) for lookup, under the same rule as values: None if any character is not ASCII, so a
    look-alike (the Kelvin sign, a Cyrillic letter) or an invisible character (a zero-width space) never matches, else
    the words joined by one space, in lowercase. Labels are then matched exactly; nothing is folded or stripped."""
    text = " ".join(words)
    return text.lower() if text.isascii() else None


def read_value(field: BureauField, text: str) -> tuple[Value | None, str | None]:
    """(value, None) when `text` passes the field's structure rule, else (None, catalogue code). Pure."""
    if not text or not text.isascii():
        return None, FIELD_INVALID_CODE
    if field == "report_date":
        result = parse_date(text, DATE_FORMAT)
        return result.value, result.error_code
    if field == "utilisation_bp":
        if _PERCENT.fullmatch(text) is None:
            return None, FIELD_INVALID_CODE
        whole, fraction = text.split(".")
        bp = int(whole) * 100 + int(fraction)
        return (bp, None) if bp <= 10_000 else (None, FIELD_INVALID_CODE)
    if field == "report_kind":
        kind = REPORT_KINDS.get(text)
        return (kind, None) if kind is not None else (None, FIELD_INVALID_CODE)
    if field == "pan":
        return (text, None) if _PAN.fullmatch(text) else (None, FIELD_INVALID_CODE)
    if field == "name":
        return (text, None) if _NAME.fullmatch(text) else (None, FIELD_INVALID_CODE)
    # the whole-number fields
    return (int(text), None) if _COUNT.fullmatch(text) else (None, FIELD_INVALID_CODE)


def _failed(code: str, detail: str) -> BureauParseReport:
    return BureauParseReport(bureau=None, failure_code=code, failure_detail=detail)


def parse_bureau_report(data: bytes, *, max_pages: int = MAX_PAGES) -> BureauParseReport:
    """Parse `data`. Returns a summary or a failure, never raises."""
    try:
        pages = extract_pages(data, max_pages=max_pages)
    except ExtractionError:
        return _failed(CRASH_CODE, DETAIL_UNREADABLE)

    titled = False
    first_line = True
    ignored = 0
    seen: list[_Seen] = []
    for page in pages:
        ordinal = 0
        for line in _lines(page.words):
            texts = [w.text for w in line]
            if first_line:
                first_line = False
                titled = _label(texts) == TITLE_KEY
                if titled:
                    continue
            cut = texts.index(":") if ":" in texts else -1
            label = _label(texts[:cut]) if cut > 0 else None
            field = LABELS.get(label) if label is not None else None
            if field is None:
                ignored += 1
                continue
            ordinal += 1
            seen.append(_Seen(field, " ".join(texts[cut + 1 :]), page.number, ordinal))
    if not titled:
        return _failed(UNSUPPORTED_LAYOUT_CODE, DETAIL_NOT_BUREAU)
    if not seen:
        return _failed(UNSUPPORTED_LAYOUT_CODE, DETAIL_NO_FIELDS)

    values: dict[str, Value] = {}
    refs: list[BureauFieldRef] = []
    issues: list[BureauIssueReport] = []
    for field in LABELS.values():
        lines = [s for s in seen if s.field == field]
        if not lines:
            continue
        first = lines[0]
        clash = next((s for s in lines[1:] if s.text != first.text), None)
        if clash is not None:
            issues.append(
                BureauIssueReport(
                    code=CONFLICT_CODE, field=field, page=clash.page, line=clash.ordinal
                )
            )
            continue
        value, code = read_value(field, first.text)
        if value is None:
            issues.append(
                BureauIssueReport(
                    code=code or FIELD_INVALID_CODE,
                    field=field,
                    page=first.page,
                    line=first.ordinal,
                )
            )
            continue
        values[field] = value
        refs.append(
            BureauFieldRef(field=field, page=first.page, ordinal=first.ordinal, text=first.text)
        )

    summary = BureauSummaryReport(
        page_count=len(pages),
        report_kind=REPORT_KINDS.get(_text(values.get("report_kind")) or "", "UNKNOWN"),
        name=_text(values.get("name")),
        pan=_text(values.get("pan")),
        report_date=_date(values.get("report_date")),
        bureau_score=_int(values.get("bureau_score")),
        history_months=_int(values.get("history_months")),
        account_count=_int(values.get("account_count")),
        dpd30_12m_count=_int(values.get("dpd30_12m_count")),
        dpd90_24m_count=_int(values.get("dpd90_24m_count")),
        utilisation_bp=_int(values.get("utilisation_bp")),
        enquiries_6m_count=_int(values.get("enquiries_6m_count")),
        refs=tuple(refs),
        issues=tuple(issues),
        ignored_lines=ignored,
    )
    return BureauParseReport(bureau=summary, failure_code=None, failure_detail=None)


def _text(value: Value | None) -> str | None:
    return value if isinstance(value, str) else None


def _int(value: Value | None) -> int | None:
    return value if isinstance(value, int) else None


def _date(value: Value | None) -> date | None:
    return value if isinstance(value, date) else None
