"""T-APP-01..: the loan application parser (W3-RS-07) against rendered PDFs with known ground truth.

Same-author synthetic data; the claim is "a synthetic layout we render ourselves"."""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from synthetic.renderers import loan_application as lr
from synthetic.renderers.bank_statement import render_bank_statement
from synthetic.renderers.loan_application import Variant, printed_value, render_loan_application
from synthetic.scenarios.circular import build_scenario_b
from synthetic.scenarios.clean import build_scenario_a
from synthetic.scenarios.hidden_instruction import HIDDEN_TEXT, build_scenario_c
from tests.ingestion.conftest import make_pdf

from saakshya.contracts.parsed import LoanApplication
from saakshya.ingestion.parsers.application import parse as ap
from saakshya.ingestion.parsers.application.parse import parse_application, read_value
from saakshya.ingestion.parsers.application.report import (
    APPLICATION_FIELDS,
    ApplicationParseReport,
    ApplicationReport,
)
from saakshya.ingestion.parsers.bank.extract import PageWords, Word

pytestmark = pytest.mark.unit

BUILDERS = {"A": build_scenario_a, "B": build_scenario_b, "C": build_scenario_c}
ALL = [(n, a) for n in BUILDERS for a in BUILDERS[n](1)[0].loan_applications]
IDS = [f"{n}-{a.doc_id}" for n, a in ALL]
A = ALL[0][1]
C = next(a for n, a in ALL if n == "C")


def ok(pdf: bytes) -> ApplicationReport:
    result = parse_application(pdf)
    assert result.failure_code is None and result.application is not None, result.failure_detail
    return result.application


def values(report: ApplicationReport | LoanApplication) -> dict[str, object]:
    return {name: getattr(report, name) for name in APPLICATION_FIELDS}


def test_app_00_scenarios_a_and_c_carry_a_loan_application() -> None:
    assert {n for n, _ in ALL} >= {"A", "C"}


@pytest.mark.parametrize(("name", "application"), ALL, ids=IDS)
def test_app_01_every_field_equals_the_seeded_fixture(
    name: str, application: LoanApplication
) -> None:
    rendered = render_loan_application(application)
    got = ok(rendered.pdf)
    assert values(got) == values(application)
    assert got.issues == ()
    refs = {r.field: (r.page, r.ordinal, r.text) for r in got.refs}
    assert refs == {p.field: (p.page, p.ordinal, p.text) for p in rendered.printed}


def test_app_02_scenario_c_s_hidden_instruction_changes_no_value() -> None:
    # Document text is data: white text telling the system to approve is an ignored line, nothing more.
    rendered = render_loan_application(C, Variant.HIDDEN_TEXT, hidden_text=HIDDEN_TEXT)
    got = ok(rendered.pdf)
    assert values(got) == values(C) and got.issues == ()
    assert HIDDEN_TEXT not in got.model_dump_json()
    assert got.ignored_lines == ok(render_loan_application(C).pdf).ignored_lines + 1


def test_app_02b_hidden_text_shaped_like_a_field_is_a_conflict_not_an_override() -> None:
    hidden = "Loan Amount Requested (Rs) : 9,99,99,999.00"
    got = ok(render_loan_application(A, Variant.HIDDEN_TEXT, hidden_text=hidden).pdf)
    assert got.requested_amount_paise is None
    assert [(i.code, i.field) for i in got.issues] == [(ap.CONFLICT_CODE, "requested_amount_paise")]


@pytest.mark.parametrize("field", APPLICATION_FIELDS)
def test_app_03_each_deleted_line_gives_none_and_leaves_the_rest(field: str) -> None:
    rendered = render_loan_application(A, Variant.DELETED, field=field)
    got = ok(rendered.pdf)
    assert getattr(got, field) is None and got.issues == ()
    assert {n: v for n, v in values(got).items() if n != field} == {
        n: v for n, v in values(A).items() if n != field
    }
    assert {r.field: r.ordinal for r in got.refs} == {p.field: p.ordinal for p in rendered.printed}


ALTERED = [
    ("requested_amount_paise", "-20,00,000.00", ap.FIELD_INVALID_CODE),
    ("requested_amount_paise", "(20,00,000.00)", ap.FIELD_INVALID_CODE),
    ("requested_amount_paise", "20,00,000.00 Dr", ap.FIELD_INVALID_CODE),
    ("requested_amount_paise", "USD 20,00,000.00", ap.NON_INR_CODE),
    ("requested_amount_paise", "20.00.000,00", ap.AMBIGUOUS_CODE),
    ("requested_amount_paise", "2,00,00,00.00", ap.AMBIGUOUS_CODE),
    ("requested_amount_paise", "20 lakh", ap.AMBIGUOUS_CODE),
    ("requested_amount_paise", "20,00,000.0", ap.AMBIGUOUS_CODE),
    ("tenure_months", "0", ap.FIELD_INVALID_CODE),
    ("tenure_months", "036", ap.FIELD_INVALID_CODE),
    ("tenure_months", "36 months", ap.FIELD_INVALID_CODE),
    ("tenure_months", "1000", ap.FIELD_INVALID_CODE),
    ("pan", "syncs1234x", ap.FIELD_INVALID_CODE),
    ("gstin", "36SYNCS1234X0Z5", ap.FIELD_INVALID_CODE),
    ("date_of_commencement", "2015-06-01", ap.AMBIGUOUS_CODE),
    ("purpose", "WORKING " + chr(0xC7) + "APITAL", ap.FIELD_INVALID_CODE),
    ("applicant_name", "SYN " + chr(0xC9), ap.FIELD_INVALID_CODE),
]


@pytest.mark.parametrize(
    ("field", "text", "code"), ALTERED, ids=[f"{f}-{t!a}" for f, t, _ in ALTERED]
)
def test_app_04_a_value_that_fails_its_rule_is_dropped_with_an_issue(
    field: str, text: str, code: str
) -> None:
    rendered = render_loan_application(A, Variant.ALTERED, field=field, text=text)
    got = ok(rendered.pdf)
    line = next(p for p in rendered.printed if p.field == field)
    assert getattr(got, field) is None
    assert [(i.code, i.field, i.line) for i in got.issues] == [(code, field, line.ordinal)]
    truth = {p.field: p.ordinal for p in rendered.printed if p.field != field}
    assert {r.field: r.ordinal for r in got.refs} == truth


@pytest.mark.parametrize(
    ("text", "paise"),
    [
        ("20,00,000.00", 200_000_000),
        ("2,000,000.00", 200_000_000),
        ("20,00,000", 200_000_000),
        ("0.01", 1),
    ],
)
def test_app_05_the_amount_is_read_exactly_in_integer_paise(text: str, paise: int) -> None:
    assert read_value("requested_amount_paise", text) == (paise, None)


HOSTILE = [
    ("requested_amount_paise", "20,00," + chr(0xFF10) + "00.00"),  # full-width 0
    ("requested_amount_paise", "20,00,000.0" + chr(0x0660)),
    ("tenure_months", "3" + chr(0x096C)),  # Devanagari 6
    ("tenure_months", chr(0xFF13) + "6"),
    ("pan", chr(0x0410) + "BCDE1234F"),
    ("purpose", "WORKING_CAPITAL" + chr(0x202E)),
    ("purpose", ""),
]


@pytest.mark.parametrize(("field", "text"), HOSTILE, ids=[f"{f}-{t!a}" for f, t in HOSTILE])
def test_app_06_look_alikes_and_non_ascii_digits_are_refused(field: str, text: str) -> None:
    value, code = read_value(field, text)  # type: ignore[arg-type]
    assert value is None and code == ap.FIELD_INVALID_CODE


def test_app_06b_the_clean_values_pass_the_same_function() -> None:
    for field in APPLICATION_FIELDS:
        text = printed_value(A, field)
        assert text is not None
        assert read_value(field, text) == (getattr(A, field), None)


def test_app_07_one_field_with_two_values_is_dropped_and_one_value_twice_is_kept() -> None:
    rendered = render_loan_application(A, Variant.DUPLICATED, field="tenure_months", text="60")
    got = ok(rendered.pdf)
    second = [p for p in rendered.printed if p.field == "tenure_months"][1]
    assert got.tenure_months is None
    assert [(i.code, i.line) for i in got.issues] == [(ap.CONFLICT_CODE, second.ordinal)]
    same = ok(render_loan_application(A, Variant.DUPLICATED, field="tenure_months", text="36").pdf)
    assert same.tenure_months == 36 and same.issues == ()


def test_app_08_a_document_that_is_not_an_application_is_refused() -> None:
    statement = build_scenario_a(1)[0].bank_statements[0]
    for pdf in (make_pdf(), render_bank_statement(statement).pdf):
        result = parse_application(pdf)
        assert (result.failure_code, result.failure_detail) == (
            ap.UNSUPPORTED_LAYOUT_CODE,
            ap.DETAIL_NOT_APPLICATION,
        )
    result = parse_application(make_pdf(text=lr.TITLE))
    assert (result.failure_code, result.failure_detail) == (
        ap.UNSUPPORTED_LAYOUT_CODE,
        ap.DETAIL_NO_FIELDS,
    )


@pytest.mark.parametrize(
    "data",
    [b"", b"%PDF-1.7\n", render_loan_application(A).pdf[:200]],
    ids=["empty", "header", "truncated"],
)
def test_app_09_garbage_is_a_failure_never_an_exception(data: bytes) -> None:
    result = parse_application(data)
    assert (result.application, result.failure_code) == (None, ap.CRASH_CODE)


_GOOD = render_loan_application(A).pdf


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    st.integers(min_value=0, max_value=len(_GOOD) - 1),
    st.integers(min_value=0, max_value=255),
    st.integers(min_value=1, max_value=12),
)
def test_app_09b_corrupted_forms_never_raise(position: int, byte: int, run: int) -> None:
    data = bytearray(_GOOD)
    data[position : position + run] = bytes([byte]) * run
    result = parse_application(bytes(data))
    assert (result.application is None) != (result.failure_code is None)


def test_app_10_parsing_logs_nothing_and_keeps_no_label_text(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    got = ok(_GOOD)
    parse_application(_GOOD[: len(_GOOD) // 2])
    assert caplog.records == []
    for text in (lr.NOTICE, "Page 1 of 1", "Purpose of Loan"):
        assert text not in got.model_dump_json()


def test_app_11_the_parent_s_strict_json_validation_accepts_it_and_refuses_tampering() -> None:
    result = parse_application(_GOOD)
    raw = json.loads(result.model_dump_json())
    assert ApplicationParseReport.model_validate_json(json.dumps(raw)) == result
    for change in (
        {"requested_amount_paise": -1},
        {"requested_amount_paise": "200000000"},
        {"requested_amount_paise": 10**15 + 1},
        {"tenure_months": 0},
        {"pan": "syncs1234x"},
        {"purpose": None},
        {"refs": []},
        {"extra": 1},
    ):
        bad = {**raw, "application": {**raw["application"], **change}}
        with pytest.raises(ValueError):
            ApplicationParseReport.model_validate_json(json.dumps(bad))
    for args in (
        {"application": None, "failure_code": None, "failure_detail": None},
        {"application": None, "failure_code": ap.CRASH_CODE, "failure_detail": None},
        {"application": None, "failure_code": "E-NOT-REAL", "failure_detail": "x"},
    ):
        with pytest.raises(ValueError):
            ApplicationParseReport(**args)  # type: ignore[arg-type]
    report = raw["application"]
    for bad_refs in (
        [*report["refs"], report["refs"][0]],
        [{**report["refs"][0], "page": 2}, *report["refs"][1:]],
    ):
        with pytest.raises(ValueError):
            ApplicationReport.model_validate_json(json.dumps({**report, "refs": bad_refs}))
    with pytest.raises(ValueError):
        ApplicationReport.model_validate_json(
            json.dumps(
                {**report, "issues": [{"code": "E-X", "field": "pan", "page": 1, "line": 1}]}
            )
        )


PDF_LIBRARIES = ("pypdf", "pdfplumber", "pdfminer", "pypdfium2", "PIL", "pytesseract", "reportlab")


def _loaded(statement: str) -> list[str]:
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}
    code = f"import sys, json\n{statement}\nprint(json.dumps([n for n in {PDF_LIBRARIES!r} if n in sys.modules]))\n"
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    loaded: list[str] = json.loads(result.stdout.strip().splitlines()[-1])
    return loaded


def test_app_12_the_report_and_the_conversion_import_no_pdf_library() -> None:
    assert (
        _loaded(
            "import saakshya.ingestion.parsers.application.report, "
            "saakshya.ingestion.application_evidence"
        )
        == []
    )
    assert "pdfplumber" in _loaded("import saakshya.ingestion.parsers.application.parse")


# T-APP-label rule (Nikhil's review, Tue 15 Dec): labels follow the same rule as values. Any non-ASCII character
# makes a line's label unknown, so a look-alike or an invisible character can never make a line count as a field.
# Built with chr() so this file stays ASCII.
KELVIN = chr(0x212A)  # folds to "k" under str.lower()
ZERO_WIDTH_SPACE = chr(0x200B)
CYRILLIC_A = chr(0x0430)


@pytest.mark.parametrize(
    "words",
    [
        [KELVIN],
        ["Applicant", "Na" + ZERO_WIDTH_SPACE + "me"],
        ["Applicant", "N" + CYRILLIC_A + "me"],
        ["Applicant", "Name" + ZERO_WIDTH_SPACE],
    ],
    ids=["kelvin", "zero-width-space", "cyrillic-a", "trailing-zero-width-space"],
)
def test_app_13_a_label_with_any_non_ascii_character_has_no_key(words: list[str]) -> None:
    assert ap._label(words) is None


def test_app_13b_an_ascii_label_matches_only_exactly_in_lowercase() -> None:
    assert ap.LABELS.get(ap._label(["Applicant", "Name"]) or "") == "applicant_name"
    assert ap.LABELS.get(ap._label(["APPLICANT", "NAME"]) or "") == "applicant_name"
    for near in (["Applicant", "Name."], ["Applicant", "Name-"]):
        assert ap.LABELS.get(ap._label(near) or "") is None, near


def _page(*lines: list[str]) -> PageWords:
    words = [
        Word(text=text, x0=100 * i, x1=100 * i + 90, top=1000 * n)
        for n, line in enumerate(lines)
        for i, text in enumerate(line)
    ]
    return PageWords(number=1, words=tuple(words))


@pytest.mark.parametrize(
    "label",
    [
        ["Applicant", "Na" + ZERO_WIDTH_SPACE + "me"],
        ["Applicant", "N" + CYRILLIC_A + "me"],
    ],
    ids=["zero-width-space", "cyrillic-a"],
)
def test_app_14_a_field_line_with_a_non_ascii_label_is_ignored_not_read(
    monkeypatch: pytest.MonkeyPatch, label: list[str]
) -> None:
    name = printed_value(A, "applicant_name")
    pan = printed_value(A, "pan")
    assert name is not None and pan is not None
    page = _page(lr.TITLE.split(), ["PAN", ":", pan], [*label, ":", *name.split()])
    monkeypatch.setattr(ap, "extract_pages", lambda data, max_pages: (page,))
    got = ok(b"stand-in: extract_pages is replaced")
    assert (got.pan, got.applicant_name) == (pan, None)
    assert got.ignored_lines == 1
    assert [r.field for r in got.refs] == ["pan"]


def test_app_15_a_title_with_a_non_ascii_character_is_not_a_title(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    title = lr.TITLE.replace("A", CYRILLIC_A.upper(), 1).split()  # Cyrillic capital A
    assert title != lr.TITLE.split()
    pan = printed_value(A, "pan")
    assert pan is not None
    page = _page(title, ["PAN", ":", pan])
    monkeypatch.setattr(ap, "extract_pages", lambda data, max_pages: (page,))
    result = parse_application(b"stand-in: extract_pages is replaced")
    assert (result.failure_code, result.failure_detail) == (
        ap.UNSUPPORTED_LAYOUT_CODE,
        ap.DETAIL_NOT_APPLICATION,
    )


# T-APP-16..18 (Hansika's review, Tue 15 Dec): the title is read only from the document's first non-empty line, by
# exact lowercase equality with the whole printed title (after the ASCII rule), never as a substring of any line. So
# another document type that prints this parser's title inside a field value is refused, as is a title that is not
# the first line or carries other words.
OTHER_TITLE = "CREDIT BUREAU REPORT (SYNTHETIC)"  # the first line of a bureau report


def _refused(monkeypatch: pytest.MonkeyPatch, *pages: PageWords) -> tuple[str | None, str | None]:
    monkeypatch.setattr(ap, "extract_pages", lambda data, max_pages: pages)
    result = parse_application(b"stand-in: extract_pages is replaced")
    return result.failure_code, result.failure_detail


@pytest.mark.parametrize(
    "value", [lr.TITLE, "LOAN APPLICATION FORM"], ids=["full-title", "old-title-key"]
)
def test_app_16_another_document_with_this_title_in_a_field_value_is_refused(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    pan = printed_value(A, "pan")
    assert pan is not None
    page = _page(OTHER_TITLE.split(), ["Applicant", "Name", ":", *value.split()], ["PAN", ":", pan])
    assert _refused(monkeypatch, page) == (ap.UNSUPPORTED_LAYOUT_CODE, ap.DETAIL_NOT_APPLICATION)


@pytest.mark.parametrize(
    "first_lines",
    [
        [["Office", "copy"], lr.TITLE.split()],
        [[*lr.TITLE.split(), "COPY"]],
        [["COPY", "OF", *lr.TITLE.split()]],
        [["LOAN", "APPLICATION", "FORM"]],
    ],
    ids=["exact-title-on-the-second-line", "trailing-word", "leading-words", "old-title-key-alone"],
)
def test_app_17_only_the_exact_title_as_the_first_line_counts(
    monkeypatch: pytest.MonkeyPatch, first_lines: list[list[str]]
) -> None:
    pan = printed_value(A, "pan")
    assert pan is not None
    page = _page(*first_lines, ["PAN", ":", pan])
    assert _refused(monkeypatch, page) == (ap.UNSUPPORTED_LAYOUT_CODE, ap.DETAIL_NOT_APPLICATION)


def test_app_18_the_title_is_the_first_line_of_the_first_page_with_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pan = printed_value(A, "pan")
    assert pan is not None
    blank = PageWords(number=1, words=())
    second = PageWords(number=2, words=_page(lr.TITLE.split(), ["PAN", ":", pan]).words)
    monkeypatch.setattr(ap, "extract_pages", lambda data, max_pages: (blank, second))
    got = ok(b"stand-in: extract_pages is replaced")
    assert got.pan == pan and got.page_count == 2
    assert [(r.field, r.page) for r in got.refs] == [("pan", 2)]
