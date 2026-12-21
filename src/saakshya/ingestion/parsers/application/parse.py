"""Parse one loan application form PDF into its printed fields, each with the place it was printed.

`parse_application` runs only in the child process. It never raises (except `MemoryError`) and never repairs a
value. Same reading as the other field-sheet parsers (Udyam, bureau, KYC): lines by top edge; the first
non-empty line must be exactly the title (else E-ING-004); a field line is `<label> : <value>` with the label
matched against `LABELS`; each field line takes the next 1-based ordinal on its page whether or not its value is
used. Any other line, including hidden or instruction-like text, is ignored: document text never routes,
branches or changes a value (PARSER_GUIDE 4).

Structure checks (ASCII only; nothing repaired): name and purpose printable ASCII; PAN `AAAAA9999A`; GSTIN
structure only; amount through `normalize.amounts.parse_amount` (Indian or Western grouping, rupees only, a
sign marker refused); tenure 1 to 999 whole months; date `dd/mm/yyyy`. The amount's own codes are kept
(E-ING-007 not rupees, E-ING-008 ambiguous); E-ING-010 for a value that fails its rule; E-ING-009 for one
field printed with two values.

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
from saakshya.ingestion.normalize.amounts import parse_amount
from saakshya.ingestion.normalize.dates import parse_date
from saakshya.ingestion.parsers.application.report import (
    GSTIN_PATTERN,
    PAN_PATTERN,
    TENURE_PATTERN,
    TEXT_PATTERN,
    ApplicationField,
    ApplicationFieldRef,
    ApplicationIssueReport,
    ApplicationParseReport,
    ApplicationReport,
)
from saakshya.ingestion.parsers.bank.extract import (
    CPT,
    ExtractionError,
    Word,
    extract_pages,
)

CRASH_CODE: str = ERROR_CATALOGUE["E-ING-003"].code
UNSUPPORTED_LAYOUT_CODE: str = ERROR_CATALOGUE["E-ING-004"].code
NON_INR_CODE: str = ERROR_CATALOGUE["E-ING-007"].code
AMBIGUOUS_CODE: str = ERROR_CATALOGUE["E-ING-008"].code
CONFLICT_CODE: str = ERROR_CATALOGUE["E-ING-009"].code
FIELD_INVALID_CODE: str = ERROR_CATALOGUE["E-ING-010"].code

DATE_FORMAT = "%d/%m/%Y"
MAX_PAGES = 20
LINE_TOLERANCE = 3 * CPT

DETAIL_UNREADABLE = "the file could not be read as a PDF with text"
DETAIL_NOT_APPLICATION = "no loan application title was found"
DETAIL_NO_FIELDS = "the form prints no field of a known label"

# The whole printed title, in lowercase. Only the document's first non-empty line is compared with it, by equality
# (Hansika's review, Tue 15 Dec): a title inside a field value, on a later line or with other words is not a title.
TITLE_KEY = "loan application form (synthetic)"
LABELS: dict[str, ApplicationField] = {
    "applicant name": "applicant_name",
    "pan": "pan",
    "gstin": "gstin",
    "loan amount requested (rs)": "requested_amount_paise",
    "tenure (months)": "tenure_months",
    "purpose of loan": "purpose",
    "date of commencement of business": "date_of_commencement",
}

_PATTERNS: dict[str, re.Pattern[str]] = {
    "applicant_name": re.compile(TEXT_PATTERN),
    "purpose": re.compile(TEXT_PATTERN),
    "pan": re.compile(PAN_PATTERN),
    "gstin": re.compile(GSTIN_PATTERN),
}
_TENURE = re.compile(TENURE_PATTERN)

Value = str | int | date


@dataclass(frozen=True, slots=True)
class _Seen:
    field: ApplicationField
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


def read_value(field: ApplicationField, text: str) -> tuple[Value | None, str | None]:
    """(value, None) when `text` passes the field's structure rule, else (None, catalogue code). Pure."""
    if not text or not text.isascii():
        return None, FIELD_INVALID_CODE
    if field == "date_of_commencement":
        day = parse_date(text, DATE_FORMAT)
        return day.value, day.error_code
    if field == "requested_amount_paise":
        amount = parse_amount(text)
        if amount.value is None:
            return None, amount.error_code
        if amount.value.sign_marker != "NONE":
            return None, FIELD_INVALID_CODE
        return amount.value.magnitude_paise, None
    if field == "tenure_months":
        return (int(text), None) if _TENURE.fullmatch(text) else (None, FIELD_INVALID_CODE)
    return (text, None) if _PATTERNS[field].fullmatch(text) else (None, FIELD_INVALID_CODE)


def _failed(code: str, detail: str) -> ApplicationParseReport:
    return ApplicationParseReport(application=None, failure_code=code, failure_detail=detail)


def parse_application(data: bytes, *, max_pages: int = MAX_PAGES) -> ApplicationParseReport:
    """Parse `data`. Returns a report or a failure, never raises."""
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
        return _failed(UNSUPPORTED_LAYOUT_CODE, DETAIL_NOT_APPLICATION)
    if not seen:
        return _failed(UNSUPPORTED_LAYOUT_CODE, DETAIL_NO_FIELDS)

    values: dict[str, Value] = {}
    refs: list[ApplicationFieldRef] = []
    issues: list[ApplicationIssueReport] = []
    for field in LABELS.values():
        lines = [s for s in seen if s.field == field]
        if not lines:
            continue
        first = lines[0]
        clash = next((s for s in lines[1:] if s.text != first.text), None)
        if clash is not None:
            issues.append(
                ApplicationIssueReport(
                    code=CONFLICT_CODE, field=field, page=clash.page, line=clash.ordinal
                )
            )
            continue
        value, code = read_value(field, first.text)
        if value is None:
            issues.append(
                ApplicationIssueReport(
                    code=code or FIELD_INVALID_CODE,
                    field=field,
                    page=first.page,
                    line=first.ordinal,
                )
            )
            continue
        values[field] = value
        refs.append(
            ApplicationFieldRef(
                field=field, page=first.page, ordinal=first.ordinal, text=first.text
            )
        )

    report = ApplicationReport(
        page_count=len(pages),
        applicant_name=_text(values.get("applicant_name")),
        pan=_text(values.get("pan")),
        gstin=_text(values.get("gstin")),
        requested_amount_paise=_int(values.get("requested_amount_paise")),
        tenure_months=_int(values.get("tenure_months")),
        purpose=_text(values.get("purpose")),
        date_of_commencement=_date(values.get("date_of_commencement")),
        refs=tuple(refs),
        issues=tuple(issues),
        ignored_lines=ignored,
    )
    return ApplicationParseReport(application=report, failure_code=None, failure_detail=None)


def _text(value: Value | None) -> str | None:
    return value if isinstance(value, str) else None


def _int(value: Value | None) -> int | None:
    return value if isinstance(value, int) else None


def _date(value: Value | None) -> date | None:
    return value if isinstance(value, date) else None
