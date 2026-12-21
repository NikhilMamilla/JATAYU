"""Parse one KYC record PDF into its printed identity fields, each with the place it was printed.

`parse_kyc` runs only in the child process. It never raises (except `MemoryError`) and never repairs a value.
Same reading as the Udyam and bureau parsers: lines by top edge; the first non-empty line must be
exactly the title (else E-ING-004); a field line is `<label> : <value>` with the label matched against `LABELS`; each field
line takes the next 1-based ordinal on its page whether or not its value is used.

Structure checks (ASCII only; no case folding, no look-alike mapping): name printable ASCII, PAN `AAAAA9999A`,
GSTIN `99AAAAA9999A9Z9` (structure only, the check character is not verified), date `dd/mm/yyyy`. E-ING-010
for a value that fails its rule, E-ING-008 for a date not in the declared format, E-ING-009 for one field
printed with two values. `subject` is never read from the page.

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
from saakshya.ingestion.parsers.kyc.report import (
    GSTIN_PATTERN,
    NAME_PATTERN,
    PAN_PATTERN,
    KycField,
    KycFieldRef,
    KycIssueReport,
    KycParseReport,
    KycReport,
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
DETAIL_NOT_KYC = "no KYC record title was found"
DETAIL_NO_FIELDS = "the record prints no field of a known label"

# The whole printed title, in lowercase. Only the document's first non-empty line is compared with it, by equality
# (Hansika's review, Tue 15 Dec): a title inside a field value, on a later line or with other words is not a title.
TITLE_KEY = "know your customer (kyc) record (synthetic)"
LABELS: dict[str, KycField] = {
    "name": "name",
    "pan": "pan",
    "gstin": "gstin",
    "date of birth / incorporation": "date_of_birth_or_incorporation",
}

_PATTERNS: dict[str, re.Pattern[str]] = {
    "name": re.compile(NAME_PATTERN),
    "pan": re.compile(PAN_PATTERN),
    "gstin": re.compile(GSTIN_PATTERN),
}

Value = str | date


@dataclass(frozen=True, slots=True)
class _Seen:
    field: KycField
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


def read_value(field: KycField, text: str) -> tuple[Value | None, str | None]:
    """(value, None) when `text` passes the field's structure rule, else (None, catalogue code). Pure."""
    if not text or not text.isascii():
        return None, FIELD_INVALID_CODE
    if field == "date_of_birth_or_incorporation":
        result = parse_date(text, DATE_FORMAT)
        return result.value, result.error_code
    return (text, None) if _PATTERNS[field].fullmatch(text) else (None, FIELD_INVALID_CODE)


def _failed(code: str, detail: str) -> KycParseReport:
    return KycParseReport(kyc=None, failure_code=code, failure_detail=detail)


def parse_kyc(data: bytes, *, max_pages: int = MAX_PAGES) -> KycParseReport:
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
        return _failed(UNSUPPORTED_LAYOUT_CODE, DETAIL_NOT_KYC)
    if not seen:
        return _failed(UNSUPPORTED_LAYOUT_CODE, DETAIL_NO_FIELDS)

    values: dict[str, Value] = {}
    refs: list[KycFieldRef] = []
    issues: list[KycIssueReport] = []
    for field in LABELS.values():
        lines = [s for s in seen if s.field == field]
        if not lines:
            continue
        first = lines[0]
        clash = next((s for s in lines[1:] if s.text != first.text), None)
        if clash is not None:
            issues.append(
                KycIssueReport(code=CONFLICT_CODE, field=field, page=clash.page, line=clash.ordinal)
            )
            continue
        value, code = read_value(field, first.text)
        if value is None:
            issues.append(
                KycIssueReport(
                    code=code or FIELD_INVALID_CODE,
                    field=field,
                    page=first.page,
                    line=first.ordinal,
                )
            )
            continue
        values[field] = value
        refs.append(
            KycFieldRef(field=field, page=first.page, ordinal=first.ordinal, text=first.text)
        )

    report = KycReport(
        page_count=len(pages),
        name=_text(values.get("name")),
        pan=_text(values.get("pan")),
        gstin=_text(values.get("gstin")),
        date_of_birth_or_incorporation=_date(values.get("date_of_birth_or_incorporation")),
        refs=tuple(refs),
        issues=tuple(issues),
        ignored_lines=ignored,
    )
    return KycParseReport(kyc=report, failure_code=None, failure_detail=None)


def _text(value: Value | None) -> str | None:
    return value if isinstance(value, str) else None


def _date(value: Value | None) -> date | None:
    return value if isinstance(value, date) else None
