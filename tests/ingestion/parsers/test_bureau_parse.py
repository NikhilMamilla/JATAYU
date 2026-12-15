"""T-BUR-01..: the credit bureau report parser (W3-RS-07) against rendered PDFs with known ground truth.

Same-author synthetic data; the claim is "a synthetic layout we render ourselves", never a real bureau's."""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from synthetic.renderers import bureau_report as br
from synthetic.renderers.bank_statement import render_bank_statement
from synthetic.renderers.bureau_report import Variant, printed_value, render_bureau_report
from synthetic.scenarios.circular import build_scenario_b
from synthetic.scenarios.clean import build_scenario_a
from synthetic.scenarios.hidden_instruction import build_scenario_c
from tests.ingestion.conftest import make_pdf

from saakshya.contracts.parsed import BureauReport
from saakshya.ingestion.parsers.bank.extract import PageWords, Word
from saakshya.ingestion.parsers.bureau import parse as bp
from saakshya.ingestion.parsers.bureau.parse import parse_bureau_report, read_value
from saakshya.ingestion.parsers.bureau.report import (
    BUREAU_FIELDS,
    BureauParseReport,
    BureauSummaryReport,
)

pytestmark = pytest.mark.unit

BUILDERS = {"A": build_scenario_a, "B": build_scenario_b, "C": build_scenario_c}


def reports(scenario: str) -> list[BureauReport]:
    bundle, _ = BUILDERS[scenario](1)
    return list(bundle.bureau_reports)


ALL = [(n, r) for n in BUILDERS for r in reports(n)]
IDS = [f"{n}-{r.doc_id}" for n, r in ALL]
A = reports("A")[0]


def ok(pdf: bytes) -> BureauSummaryReport:
    result = parse_bureau_report(pdf)
    assert result.failure_code is None and result.bureau is not None, result.failure_detail
    return result.bureau


def values(report: BureauSummaryReport | BureauReport) -> dict[str, object]:
    return {name: getattr(report, name) for name in BUREAU_FIELDS}


def test_bur_00_scenarios_a_and_c_carry_a_bureau_report() -> None:
    assert {n for n, _ in ALL} >= {"A", "C"}


@pytest.mark.parametrize(("name", "report"), ALL, ids=IDS)
def test_bur_01_every_field_equals_the_seeded_fixture(name: str, report: BureauReport) -> None:
    rendered = render_bureau_report(report)
    got = ok(rendered.pdf)
    assert values(got) == values(report)
    assert got.issues == ()
    refs = {r.field: (r.page, r.ordinal, r.text) for r in got.refs}
    assert refs == {p.field: (p.page, p.ordinal, p.text) for p in rendered.printed}


@pytest.mark.parametrize("rows", [0, 1, 7])
def test_bur_02_account_rows_are_never_counted_r_hk_02(rows: int) -> None:
    # A's summary says 3 accounts; the table prints a different number of rows. Only the summary is read.
    got = ok(render_bureau_report(A, account_rows=rows).pdf)
    assert got.account_count == A.account_count == 3
    assert (got.history_months, got.dpd30_12m_count) == (A.history_months, A.dpd30_12m_count)
    # notice, SUMMARY and the footer, plus the table title and every account row: read, never counted
    assert got.ignored_lines == 3 + (rows + 1 if rows else 0)


@pytest.mark.parametrize("field", ["history_months", "dpd30_12m_count", "dpd90_24m_count"])
def test_bur_03_a_summary_value_not_printed_is_none_even_with_account_rows(field: str) -> None:
    got = ok(render_bureau_report(A, Variant.DELETED, field=field, account_rows=5).pdf)
    assert getattr(got, field) is None
    assert field not in {r.field for r in got.refs}


def test_bur_03b_an_unprinted_report_type_is_unknown_never_guessed() -> None:
    got = ok(render_bureau_report(A, Variant.DELETED, field="report_kind").pdf)
    assert got.report_kind == "UNKNOWN"
    assert "report_kind" not in {r.field for r in got.refs}


@pytest.mark.parametrize("field", BUREAU_FIELDS)
def test_bur_04_each_deleted_line_leaves_every_other_value(field: str) -> None:
    rendered = render_bureau_report(A, Variant.DELETED, field=field)
    got = ok(rendered.pdf)
    assert getattr(got, field) == ("UNKNOWN" if field == "report_kind" else None)
    assert {n: v for n, v in values(got).items() if n != field} == {
        n: v for n, v in values(A).items() if n != field
    }
    assert {r.field: r.ordinal for r in got.refs} == {p.field: p.ordinal for p in rendered.printed}


ALTERED = [
    ("report_kind", "Commercial", bp.FIELD_INVALID_CODE),
    ("report_kind", "UNKNOWN", bp.FIELD_INVALID_CODE),
    ("pan", "syncs1234x", bp.FIELD_INVALID_CODE),
    ("report_date", "2026-11-20", bp.AMBIGUOUS_CODE),
    ("report_date", "31/11/2026", bp.FIELD_INVALID_CODE),
    ("bureau_score", "-1", bp.FIELD_INVALID_CODE),
    ("bureau_score", "0760", bp.FIELD_INVALID_CODE),
    ("bureau_score", "7 60", bp.FIELD_INVALID_CODE),
    ("bureau_score", "NA", bp.FIELD_INVALID_CODE),
    ("history_months", "60 months", bp.FIELD_INVALID_CODE),
    ("account_count", "1,000", bp.FIELD_INVALID_CODE),
    ("dpd30_12m_count", "+0", bp.FIELD_INVALID_CODE),
    ("dpd90_24m_count", "1234567", bp.FIELD_INVALID_CODE),
    ("utilisation_bp", "20", bp.FIELD_INVALID_CODE),
    ("utilisation_bp", "20.0", bp.FIELD_INVALID_CODE),
    ("utilisation_bp", "20.000", bp.FIELD_INVALID_CODE),
    ("utilisation_bp", "100.01", bp.FIELD_INVALID_CODE),
    ("utilisation_bp", "20,00", bp.FIELD_INVALID_CODE),
    ("utilisation_bp", "20.00%", bp.FIELD_INVALID_CODE),
    ("enquiries_6m_count", "1.0", bp.FIELD_INVALID_CODE),
    ("name", "SYN " + chr(0xC9) + " TRADERS", bp.FIELD_INVALID_CODE),
]


@pytest.mark.parametrize(
    ("field", "text", "code"), ALTERED, ids=[f"{f}-{t!a}" for f, t, _ in ALTERED]
)
def test_bur_05_a_value_that_fails_its_rule_is_dropped_with_an_issue(
    field: str, text: str, code: str
) -> None:
    rendered = render_bureau_report(A, Variant.ALTERED, field=field, text=text)
    got = ok(rendered.pdf)
    line = next(p for p in rendered.printed if p.field == field)
    assert getattr(got, field) == ("UNKNOWN" if field == "report_kind" else None)
    assert [(i.code, i.field, i.line) for i in got.issues] == [(code, field, line.ordinal)]
    assert {n: v for n, v in values(got).items() if n != field} == {
        n: v for n, v in values(A).items() if n != field
    }
    truth = {p.field: p.ordinal for p in rendered.printed if p.field != field}
    assert {r.field: r.ordinal for r in got.refs} == truth


def test_bur_05b_the_utilisation_edges_are_read_exactly() -> None:
    assert read_value("utilisation_bp", "0.00") == (0, None)
    assert read_value("utilisation_bp", "0.01") == (1, None)
    assert read_value("utilisation_bp", "99.99") == (9999, None)
    assert read_value("utilisation_bp", "100.00") == (10000, None)
    assert read_value("utilisation_bp", "100.01") == (None, bp.FIELD_INVALID_CODE)
    assert br.percent(2000) == "20.00" and br.percent(5) == "0.05"


FULLWIDTH_7 = chr(0xFF17)
DEVANAGARI_7 = chr(0x0967 + 6)
HOSTILE = [
    ("bureau_score", "76" + DEVANAGARI_7),  # `int()` would accept it
    ("bureau_score", FULLWIDTH_7 + "60"),  # `int()` would accept it
    ("bureau_score", "760" + chr(0x200B)),
    ("account_count", chr(0x0663)),  # Arabic-Indic 3
    ("utilisation_bp", "2" + chr(0x0660) + ".00"),
    ("pan", chr(0x0410) + "BCDE1234F"),  # Cyrillic A
    ("report_kind", "C" + chr(0x041E) + "MMERCIAL"),  # Cyrillic O
    ("report_kind", "COMMERCIAL" + chr(0xA0)),
    ("name", "SYN TRADERS" + chr(0x202E)),
    ("name", ""),
]


@pytest.mark.parametrize(("field", "text"), HOSTILE, ids=[f"{f}-{t!a}" for f, t in HOSTILE])
def test_bur_06_look_alikes_and_non_ascii_digits_are_refused(field: str, text: str) -> None:
    value, code = read_value(field, text)  # type: ignore[arg-type]
    assert value is None and code == bp.FIELD_INVALID_CODE


def test_bur_06b_the_clean_values_pass_the_same_function() -> None:
    for field in BUREAU_FIELDS:
        text = printed_value(A, field)
        assert text is not None
        assert read_value(field, text) == (getattr(A, field), None)


@pytest.mark.parametrize(
    ("field", "other"),
    [
        ("bureau_score", "810"),
        ("history_months", "4"),
        ("dpd90_24m_count", "0"),
        ("pan", "SYNCS0000X"),
    ],
)
def test_bur_07_one_field_with_two_values_is_dropped_as_conflicting(field: str, other: str) -> None:
    printed = printed_value(A, field)
    rendered = render_bureau_report(A, Variant.DUPLICATED, field=field, text=other)
    got = ok(rendered.pdf)
    if printed == other:  # the same figure twice is one value, cited at its first line
        assert getattr(got, field) == getattr(A, field) and got.issues == ()
        return
    second = [p for p in rendered.printed if p.field == field][1]
    assert getattr(got, field) is None
    assert [(i.code, i.field, i.line) for i in got.issues] == [
        (bp.CONFLICT_CODE, field, second.ordinal)
    ]


def test_bur_08_a_document_that_is_not_a_bureau_report_is_refused() -> None:
    statement = build_scenario_a(1)[0].bank_statements[0]
    for pdf in (make_pdf(), render_bank_statement(statement).pdf):
        result = parse_bureau_report(pdf)
        assert (result.failure_code, result.failure_detail) == (
            bp.UNSUPPORTED_LAYOUT_CODE,
            bp.DETAIL_NOT_BUREAU,
        )


def test_bur_08b_a_title_with_no_known_field_is_refused() -> None:
    result = parse_bureau_report(make_pdf(text=br.TITLE))
    assert (result.failure_code, result.failure_detail) == (
        bp.UNSUPPORTED_LAYOUT_CODE,
        bp.DETAIL_NO_FIELDS,
    )


@pytest.mark.parametrize(
    "data",
    [b"", b"%PDF-1.7\n", render_bureau_report(A).pdf[:200]],
    ids=["empty", "header-only", "truncated"],
)
def test_bur_09_garbage_is_a_failure_never_an_exception(data: bytes) -> None:
    result = parse_bureau_report(data)
    assert (result.bureau, result.failure_code) == (None, bp.CRASH_CODE)


_GOOD = render_bureau_report(A, account_rows=3).pdf


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    st.integers(min_value=0, max_value=len(_GOOD) - 1),
    st.integers(min_value=0, max_value=255),
    st.integers(min_value=1, max_value=12),
)
def test_bur_09b_corrupted_reports_never_raise(position: int, byte: int, run: int) -> None:
    data = bytearray(_GOOD)
    data[position : position + run] = bytes([byte]) * run
    result = parse_bureau_report(bytes(data))
    assert (result.bureau is None) != (result.failure_code is None)


def test_bur_10_parsing_logs_nothing(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    parse_bureau_report(_GOOD)
    parse_bureau_report(_GOOD[: len(_GOOD) // 2])
    assert caplog.records == []


def test_bur_11_the_report_carries_no_table_or_label_text() -> None:
    dumped = ok(_GOOD).model_dump_json()
    for text in (br.NOTICE, "Term loan", "Opened", "ACCOUNT DETAILS", "Bureau Score"):
        assert text not in dumped


def test_bur_12_the_parent_s_strict_json_validation_accepts_it_and_refuses_tampering() -> None:
    result = parse_bureau_report(_GOOD)
    raw = json.loads(result.model_dump_json())
    assert BureauParseReport.model_validate_json(json.dumps(raw)) == result
    for change in (
        {"utilisation_bp": 10001},
        {"bureau_score": -1},
        {"bureau_score": "760"},
        {"report_kind": "commercial"},
        {"history_months": None},
        {"refs": []},
        {"extra": 1},
    ):
        bad = {**raw, "bureau": {**raw["bureau"], **change}}
        with pytest.raises(ValueError):
            BureauParseReport.model_validate_json(json.dumps(bad))
    with pytest.raises(ValueError):
        BureauParseReport(bureau=None, failure_code=None, failure_detail=None)
    with pytest.raises(ValueError):
        BureauParseReport(bureau=None, failure_code=bp.CRASH_CODE, failure_detail=None)
    with pytest.raises(ValueError):
        BureauParseReport(bureau=None, failure_code="E-NOT-REAL", failure_detail="x")
    summary = raw["bureau"]
    with pytest.raises(ValueError):  # one field cited twice
        BureauSummaryReport.model_validate_json(
            json.dumps({**summary, "refs": [*summary["refs"], summary["refs"][0]]})
        )
    with pytest.raises(ValueError):  # a ref on a page the document does not have
        moved = {**summary["refs"][0], "page": 2}
        BureauSummaryReport.model_validate_json(
            json.dumps({**summary, "refs": [moved, *summary["refs"][1:]]})
        )
    with pytest.raises(ValueError):
        BureauSummaryReport.model_validate_json(
            json.dumps(
                {**summary, "issues": [{"code": "E-X", "field": "pan", "page": 1, "line": 1}]}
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


def test_bur_13_the_report_and_the_conversion_import_no_pdf_library() -> None:
    assert (
        _loaded(
            "import saakshya.ingestion.parsers.bureau.report, saakshya.ingestion.bureau_evidence"
        )
        == []
    )
    assert "pdfplumber" in _loaded("import saakshya.ingestion.parsers.bureau.parse")


# T-Bureau-label rule (Nikhil's review, Tue 15 Dec): labels follow the same rule as values. Any non-ASCII character
# makes a line's label unknown, so a look-alike or an invisible character can never make a line count as a field.
# Built with chr() so this file stays ASCII.
KELVIN = chr(0x212A)  # folds to "k" under str.lower()
ZERO_WIDTH_SPACE = chr(0x200B)
CYRILLIC_A = chr(0x0430)


@pytest.mark.parametrize(
    "words",
    [
        [KELVIN],
        ["Na" + ZERO_WIDTH_SPACE + "me"],
        ["N" + CYRILLIC_A + "me"],
        ["Name" + ZERO_WIDTH_SPACE],
    ],
    ids=["kelvin", "zero-width-space", "cyrillic-a", "trailing-zero-width-space"],
)
def test_bur_14_a_label_with_any_non_ascii_character_has_no_key(words: list[str]) -> None:
    assert bp._label(words) is None


def test_bur_14b_an_ascii_label_matches_only_exactly_in_lowercase() -> None:
    assert bp.LABELS.get(bp._label(["Name"]) or "") == "name"
    assert bp.LABELS.get(bp._label(["NAME"]) or "") == "name"
    for near in (["Name."], ["Name-"]):
        assert bp.LABELS.get(bp._label(near) or "") is None, near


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
        ["Na" + ZERO_WIDTH_SPACE + "me"],
        ["N" + CYRILLIC_A + "me"],
    ],
    ids=["zero-width-space", "cyrillic-a"],
)
def test_bur_15_a_field_line_with_a_non_ascii_label_is_ignored_not_read(
    monkeypatch: pytest.MonkeyPatch, label: list[str]
) -> None:
    name = printed_value(A, "name")
    pan = printed_value(A, "pan")
    assert name is not None and pan is not None
    page = _page(br.TITLE.split(), ["PAN", ":", pan], [*label, ":", *name.split()])
    monkeypatch.setattr(bp, "extract_pages", lambda data, max_pages: (page,))
    got = ok(b"stand-in: extract_pages is replaced")
    assert (got.pan, got.name) == (pan, None)
    assert got.ignored_lines == 1
    assert [r.field for r in got.refs] == ["pan"]


def test_bur_16_a_title_with_a_non_ascii_character_is_not_a_title(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    title = br.TITLE.replace("A", CYRILLIC_A.upper(), 1).split()  # Cyrillic capital A
    assert title != br.TITLE.split()
    pan = printed_value(A, "pan")
    assert pan is not None
    page = _page(title, ["PAN", ":", pan])
    monkeypatch.setattr(bp, "extract_pages", lambda data, max_pages: (page,))
    result = parse_bureau_report(b"stand-in: extract_pages is replaced")
    assert (result.failure_code, result.failure_detail) == (
        bp.UNSUPPORTED_LAYOUT_CODE,
        bp.DETAIL_NOT_BUREAU,
    )


# T-BUR-17..19 (Hansika's review, Tue 15 Dec): the title is read only from the document's first non-empty line, by
# exact lowercase equality with the whole printed title (after the ASCII rule), never as a substring of any line. So
# another document type that prints this parser's title inside a field value is refused, as is a title that is not
# the first line or carries other words.
OTHER_TITLE = "KNOW YOUR CUSTOMER (KYC) RECORD (SYNTHETIC)"  # the first line of a KYC record


def _refused(monkeypatch: pytest.MonkeyPatch, *pages: PageWords) -> tuple[str | None, str | None]:
    monkeypatch.setattr(bp, "extract_pages", lambda data, max_pages: pages)
    result = parse_bureau_report(b"stand-in: extract_pages is replaced")
    return result.failure_code, result.failure_detail


@pytest.mark.parametrize(
    "value", [br.TITLE, "CREDIT BUREAU REPORT"], ids=["full-title", "old-title-key"]
)
def test_bur_17_another_document_with_this_title_in_a_field_value_is_refused(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    pan = printed_value(A, "pan")
    assert pan is not None
    page = _page(OTHER_TITLE.split(), ["Name", ":", *value.split()], ["PAN", ":", pan])
    assert _refused(monkeypatch, page) == (bp.UNSUPPORTED_LAYOUT_CODE, bp.DETAIL_NOT_BUREAU)


@pytest.mark.parametrize(
    "first_lines",
    [
        [["Office", "copy"], br.TITLE.split()],
        [[*br.TITLE.split(), "COPY"]],
        [["COPY", "OF", *br.TITLE.split()]],
        [["CREDIT", "BUREAU", "REPORT"]],
    ],
    ids=["exact-title-on-the-second-line", "trailing-word", "leading-words", "old-title-key-alone"],
)
def test_bur_18_only_the_exact_title_as_the_first_line_counts(
    monkeypatch: pytest.MonkeyPatch, first_lines: list[list[str]]
) -> None:
    pan = printed_value(A, "pan")
    assert pan is not None
    page = _page(*first_lines, ["PAN", ":", pan])
    assert _refused(monkeypatch, page) == (bp.UNSUPPORTED_LAYOUT_CODE, bp.DETAIL_NOT_BUREAU)


def test_bur_19_the_title_is_the_first_line_of_the_first_page_with_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pan = printed_value(A, "pan")
    assert pan is not None
    blank = PageWords(number=1, words=())
    second = PageWords(number=2, words=_page(br.TITLE.split(), ["PAN", ":", pan]).words)
    monkeypatch.setattr(bp, "extract_pages", lambda data, max_pages: (blank, second))
    got = ok(b"stand-in: extract_pages is replaced")
    assert got.pan == pan and got.page_count == 2
    assert [(r.field, r.page) for r in got.refs] == [("pan", 2)]
