"""Parse one Udyam certificate PDF into its printed fields, each with the place it was printed.

`parse_udyam` runs only in the child process (it reads the PDF through `parsers.bank.extract`). It never raises
(except `MemoryError`, which the child reports as E-ING-002) and never repairs a value: a field is filled only
from what the page prints, a value that fails its structure check is dropped with an issue, and a field printed
twice with two different values is dropped with E-ING-009.

How a page is read (anchored on labels, never on stored coordinates):
1. words are grouped into lines by their top edge;
2. a document is a Udyam certificate only if its first non-empty line is exactly the title (else E-ING-004);
3. a field line is `<label> : <value>`: the words before the first `:` word are the label, the words after it
   the value, joined with one space. A label is matched exactly, in lowercase and ASCII only, against the fixed
   table `LABELS`. Other lines are ignored (counted, text not kept);
4. each field line takes the next 1-based ordinal on its page, whether or not its value is used, so an
   evidence id never moves because another value was refused.

Structure checks (ASCII only, no case folding, no look-alike mapping; a non-ASCII character is invalid):
registration number `UDYAM-XX-00-0000000`; PAN `AAAAA9999A`; type of enterprise exactly `MICRO`, `SMALL` or
`MEDIUM`; NIC code 2 to 5 digits; date `dd/mm/yyyy` through `normalize.dates.parse_date`; name printable ASCII,
1 to 200 characters. Codes: E-ING-010 for a value that fails its rule, E-ING-008 for a date that does not
match the declared format, E-ING-009 for two different values of one field.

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
from saakshya.ingestion.parsers.udyam.report import (
    NAME_PATTERN,
    NIC_PATTERN,
    PAN_PATTERN,
    REGISTRATION_PATTERN,
    EnterpriseClass,
    FieldRef,
    UdyamField,
    UdyamIssueReport,
    UdyamParseReport,
    UdyamReport,
)

CRASH_CODE: str = ERROR_CATALOGUE["E-ING-003"].code
UNSUPPORTED_LAYOUT_CODE: str = ERROR_CATALOGUE["E-ING-004"].code
AMBIGUOUS_CODE: str = ERROR_CATALOGUE["E-ING-008"].code
CONFLICT_CODE: str = ERROR_CATALOGUE["E-ING-009"].code
FIELD_INVALID_CODE: str = ERROR_CATALOGUE["E-ING-010"].code

DATE_FORMAT = "%d/%m/%Y"
MAX_PAGES = 10
LINE_TOLERANCE = 3 * CPT

DETAIL_UNREADABLE = "the file could not be read as a PDF with text"
DETAIL_NOT_UDYAM = "no Udyam certificate title was found"
DETAIL_NO_FIELDS = "the certificate prints no field of a known label"

# The whole printed title, in lowercase. Only the document's first non-empty line is compared with it, by equality
# (Hansika's review, Tue 15 Dec): a title inside a field value, on a later line or with other words is not a title.
TITLE_KEY = "udyam registration certificate (synthetic)"
LABELS: dict[str, UdyamField] = {
    "udyam registration number": "registration_number",
    "name of enterprise": "name",
    "type of enterprise": "enterprise_class",
    "pan": "pan",
    "date of incorporation": "date_of_incorporation",
    "nic code": "nic_code",
}
ENTERPRISE_CLASSES: dict[str, EnterpriseClass] = {
    "MICRO": "MICRO",
    "SMALL": "SMALL",
    "MEDIUM": "MEDIUM",
}

_REGISTRATION = re.compile(REGISTRATION_PATTERN)
_PAN = re.compile(PAN_PATTERN)
_NIC = re.compile(NIC_PATTERN)
_NAME = re.compile(NAME_PATTERN)

Value = str | date


@dataclass(frozen=True, slots=True)
class _Seen:
    field: UdyamField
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


def read_value(field: UdyamField, text: str) -> tuple[Value | None, str | None]:
    """(value, None) when `text` passes the field's structure rule, else (None, catalogue code).
    Pure, and the one place a printed value becomes a field value. Nothing is repaired."""
    if not text or not text.isascii():
        return None, FIELD_INVALID_CODE
    if field == "date_of_incorporation":
        result = parse_date(text, DATE_FORMAT)
        return result.value, result.error_code
    accepted: bool
    if field == "registration_number":
        accepted = _REGISTRATION.fullmatch(text) is not None
    elif field == "pan":
        accepted = _PAN.fullmatch(text) is not None
    elif field == "nic_code":
        accepted = _NIC.fullmatch(text) is not None
    elif field == "enterprise_class":
        accepted = text in ENTERPRISE_CLASSES
    else:  # name
        accepted = _NAME.fullmatch(text) is not None
    return (text, None) if accepted else (None, FIELD_INVALID_CODE)


def _failed(code: str, detail: str) -> UdyamParseReport:
    return UdyamParseReport(udyam=None, failure_code=code, failure_detail=detail)


def parse_udyam(data: bytes, *, max_pages: int = MAX_PAGES) -> UdyamParseReport:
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
        return _failed(UNSUPPORTED_LAYOUT_CODE, DETAIL_NOT_UDYAM)
    if not seen:
        return _failed(UNSUPPORTED_LAYOUT_CODE, DETAIL_NO_FIELDS)

    values: dict[str, Value] = {}
    refs: list[FieldRef] = []
    issues: list[UdyamIssueReport] = []
    for field in LABELS.values():
        lines = [s for s in seen if s.field == field]
        if not lines:
            continue
        first = lines[0]
        clash = next((s for s in lines[1:] if s.text != first.text), None)
        if clash is not None:
            issues.append(
                UdyamIssueReport(
                    code=CONFLICT_CODE, field=field, page=clash.page, line=clash.ordinal
                )
            )
            continue
        value, code = read_value(field, first.text)
        if value is None:
            issues.append(
                UdyamIssueReport(
                    code=code or FIELD_INVALID_CODE,
                    field=field,
                    page=first.page,
                    line=first.ordinal,
                )
            )
            continue
        values[field] = value
        refs.append(FieldRef(field=field, page=first.page, ordinal=first.ordinal, text=first.text))

    report = UdyamReport(
        page_count=len(pages),
        registration_number=_text(values.get("registration_number")),
        name=_text(values.get("name")),
        enterprise_class=ENTERPRISE_CLASSES.get(_text(values.get("enterprise_class")) or ""),
        pan=_text(values.get("pan")),
        date_of_incorporation=_date(values.get("date_of_incorporation")),
        nic_code=_text(values.get("nic_code")),
        refs=tuple(refs),
        issues=tuple(issues),
        ignored_lines=ignored,
    )
    return UdyamParseReport(udyam=report, failure_code=None, failure_detail=None)


def _text(value: Value | None) -> str | None:
    return value if isinstance(value, str) else None


def _date(value: Value | None) -> date | None:
    return value if isinstance(value, date) else None
