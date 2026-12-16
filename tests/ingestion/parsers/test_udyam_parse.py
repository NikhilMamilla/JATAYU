"""T-UDY-01..: the Udyam certificate parser (W3-RS-07) against rendered PDFs with known ground truth.

The PDFs come from `synthetic/renderers/udyam.py` (Nikhil's canonical fixtures, rendered by us). Data is
same-author and synthetic; the claim is "a synthetic layout we render ourselves", not a real certificate."""

from __future__ import annotations

import io
import json
import logging
import os
import subprocess
import sys

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from reportlab.pdfgen import canvas
from synthetic.renderers import udyam as ur
from synthetic.renderers.bank_statement import render_bank_statement
from synthetic.renderers.udyam import Variant, printed_value, render_udyam
from synthetic.scenarios.circular import build_scenario_b
from synthetic.scenarios.clean import build_scenario_a
from synthetic.scenarios.hidden_instruction import build_scenario_c
from tests.ingestion.conftest import make_pdf

from saakshya.contracts.parsed import UdyamRecord
from saakshya.ingestion.parsers.bank.extract import PageWords, Word
from saakshya.ingestion.parsers.udyam import parse as up
from saakshya.ingestion.parsers.udyam.parse import parse_udyam, read_value
from saakshya.ingestion.parsers.udyam.report import (
    UDYAM_FIELDS,
    UdyamParseReport,
    UdyamReport,
)

pytestmark = pytest.mark.unit

BUILDERS = {"A": build_scenario_a, "B": build_scenario_b, "C": build_scenario_c}


def records(scenario: str) -> list[UdyamRecord]:
    bundle, _ = BUILDERS[scenario](1)
    return list(bundle.udyam_records)


ALL = [(n, r) for n in BUILDERS for r in records(n)]
IDS = [f"{n}-{r.doc_id}" for n, r in ALL]
A = records("A")[0]
FULL = A.model_copy(update={"nic_code": "10712"})
"""Every field filled. The seeded record has no `nic_code` until Nikhil's generator batch (W3, row 3)."""


def ok(pdf: bytes) -> UdyamReport:
    result = parse_udyam(pdf)
    assert result.failure_code is None and result.udyam is not None, result.failure_detail
    return result.udyam


def values(report: UdyamReport | UdyamRecord) -> dict[str, object]:
    return {name: getattr(report, name) for name in UDYAM_FIELDS}


def test_udy_00_scenarios_a_and_c_carry_a_udyam_record() -> None:
    # The equality test below runs on every scenario that has a record; this keeps it from passing on none.
    assert {n for n, _ in ALL} >= {"A", "C"}


@pytest.mark.parametrize(("name", "record"), ALL, ids=IDS)
def test_udy_01_every_field_equals_the_seeded_fixture(name: str, record: UdyamRecord) -> None:
    got = ok(render_udyam(record).pdf)
    assert values(got) == values(record)
    assert got.issues == ()
    assert got.page_count == 1


@pytest.mark.parametrize(("name", "record"), ALL, ids=IDS)
def test_udy_02_every_filled_field_has_one_ref_at_the_printed_line(
    name: str, record: UdyamRecord
) -> None:
    rendered = render_udyam(record)
    got = ok(rendered.pdf)
    truth = {p.field: (p.page, p.ordinal, p.text) for p in rendered.printed}
    refs = {r.field: (r.page, r.ordinal, r.text) for r in got.refs}
    assert refs == truth
    assert set(refs) == {n for n in UDYAM_FIELDS if getattr(record, n) is not None}


@pytest.mark.parametrize("nic", ["10", "107", "1071", "10712"])
def test_udy_03_pan_class_and_nic_code_are_each_read_with_a_ref(nic: str) -> None:
    got = ok(render_udyam(A.model_copy(update={"nic_code": nic})).pdf)
    assert (got.pan, got.enterprise_class, got.nic_code) == (A.pan, A.enterprise_class, nic)
    assert {r.field for r in got.refs} == set(UDYAM_FIELDS)


@pytest.mark.parametrize("field", UDYAM_FIELDS)
def test_udy_04_a_deleted_line_gives_none_and_no_ref_and_leaves_the_rest(field: str) -> None:
    rendered = render_udyam(FULL, Variant.DELETED, field=field)
    got = ok(rendered.pdf)
    assert getattr(got, field) is None
    assert field not in {r.field for r in got.refs}
    assert got.issues == ()
    expected = {n: v for n, v in values(FULL).items() if n != field}
    assert {n: v for n, v in values(got).items() if n != field} == expected
    # later lines move up one ordinal, exactly as printed
    assert {r.field: r.ordinal for r in got.refs} == {p.field: p.ordinal for p in rendered.printed}


ALTERED = [
    ("pan", "SYNCS1234x", up.FIELD_INVALID_CODE),  # lower-case letter: not repaired
    ("pan", "syncs1234x", up.FIELD_INVALID_CODE),
    ("pan", "SYNCS12345X", up.FIELD_INVALID_CODE),
    ("pan", "\u00c4YNCS1234X", up.FIELD_INVALID_CODE),  # Latin A with diaeresis looks like A
    ("pan", "SYNCS1234", up.FIELD_INVALID_CODE),
    ("registration_number", "udyam-ts-00-0000001", up.FIELD_INVALID_CODE),
    ("registration_number", "UDYAM-I-TS-00-0000001", up.FIELD_INVALID_CODE),
    ("registration_number", "UDYAM-TS-00-000001", up.FIELD_INVALID_CODE),
    ("registration_number", "UDYAM-T\u00d3-00-0000001", up.FIELD_INVALID_CODE),
    ("enterprise_class", "Micro", up.FIELD_INVALID_CODE),
    ("enterprise_class", "MICRO ENTERPRISE", up.FIELD_INVALID_CODE),
    ("enterprise_class", "LARGE", up.FIELD_INVALID_CODE),
    ("nic_code", "1071A", up.FIELD_INVALID_CODE),
    ("nic_code", "107123", up.FIELD_INVALID_CODE),
    ("nic_code", "1", up.FIELD_INVALID_CODE),
    ("nic_code", "10 712", up.FIELD_INVALID_CODE),
    ("date_of_incorporation", "31/02/2015", up.FIELD_INVALID_CODE),
    ("date_of_incorporation", "2015-06-01", up.AMBIGUOUS_CODE),
    ("date_of_incorporation", "1/6/2015", up.AMBIGUOUS_CODE),
    ("name", "SYN \u00c9 TRADERS", up.FIELD_INVALID_CODE),
]


@pytest.mark.parametrize(
    ("field", "text", "code"), ALTERED, ids=[f"{f}-{t}" for f, t, _ in ALTERED]
)
def test_udy_05_a_printed_value_that_fails_its_rule_is_dropped_with_an_issue(
    field: str, text: str, code: str
) -> None:
    rendered = render_udyam(FULL, Variant.ALTERED, field=field, text=text)
    got = ok(rendered.pdf)
    line = next(p for p in rendered.printed if p.field == field)
    assert getattr(got, field) is None
    assert field not in {r.field for r in got.refs}
    assert [(i.code, i.field, i.page, i.line) for i in got.issues] == [
        (code, field, 1, line.ordinal)
    ]
    expected = {n: v for n, v in values(FULL).items() if n != field}
    assert {n: v for n, v in values(got).items() if n != field} == expected
    # a refused line still takes its ordinal, so no other field's evidence id moves
    truth = {p.field: p.ordinal for p in rendered.printed if p.field != field}
    assert {r.field: r.ordinal for r in got.refs} == truth


HOSTILE = [
    ("pan", "\u0410BCDE1234F"),  # Cyrillic A
    ("pan", "ABCDE\u0967\u0968\u0969\u096aF"),  # Devanagari digits: `\d` would accept them
    ("pan", "ABCDE\uff11\uff12\uff13\uff14F"),  # full-width digits
    ("pan", "ABCDE1234F\u200b"),  # zero-width space
    ("pan", "ABCDE 1234F"),
    ("pan", " ABCDE1234F"),
    ("pan", ""),
    ("registration_number", "UDYAM-TS-00-000000\u0661"),  # Arabic-Indic digit
    ("registration_number", "UDYAM\u2010TS-00-0000001"),  # a hyphen look-alike
    ("enterprise_class", "M\u0399CRO"),  # Greek capital iota
    ("enterprise_class", "MICRO\u00a0"),  # no-break space
    ("nic_code", "\uff11\uff10\uff17"),
    ("nic_code", "10\u0667"),
    ("date_of_incorporation", "01/06/2\u0660\u0661\u0665"),
    ("name", "SYN A SYNTHETIC TRADERS PVT LTD\u202e"),  # right-to-left override
    ("name", "SYN\tTRADERS"),
    ("name", "X" * 201),
]


@pytest.mark.parametrize(("field", "text"), HOSTILE, ids=[f"{f}-{t!a}" for f, t in HOSTILE])
def test_udy_06_look_alikes_and_non_ascii_are_refused_never_mapped(field: str, text: str) -> None:
    value, code = read_value(field, text)  # type: ignore[arg-type]
    assert value is None
    assert code in (up.FIELD_INVALID_CODE, up.AMBIGUOUS_CODE)


def test_udy_06b_the_clean_values_pass_the_same_function() -> None:
    for field in UDYAM_FIELDS:
        text = printed_value(FULL, field)
        assert text is not None
        assert read_value(field, text) == (getattr(FULL, field), None)


@pytest.mark.parametrize("field", UDYAM_FIELDS)
def test_udy_07_the_same_field_twice_with_two_values_is_dropped_as_conflicting(field: str) -> None:
    other = {
        "registration_number": "UDYAM-TS-00-0000999",
        "name": "SYN OTHER SYNTHETIC TRADERS PVT LTD",
        "enterprise_class": "SMALL",
        "pan": "SYNCS0000X",
        "date_of_incorporation": "02/06/2015",
        "nic_code": "47190",
    }[field]
    rendered = render_udyam(FULL, Variant.DUPLICATED, field=field, text=other)
    got = ok(rendered.pdf)
    second = [p for p in rendered.printed if p.field == field][1]
    assert getattr(got, field) is None
    assert field not in {r.field for r in got.refs}
    assert [(i.code, i.field, i.line) for i in got.issues] == [
        (up.CONFLICT_CODE, field, second.ordinal)
    ]


def test_udy_07b_the_same_field_twice_with_one_value_keeps_it_and_cites_the_first_line() -> None:
    assert FULL.pan is not None
    rendered = render_udyam(FULL, Variant.DUPLICATED, field="pan", text=FULL.pan)
    got = ok(rendered.pdf)
    first = next(p for p in rendered.printed if p.field == "pan")
    assert got.pan == FULL.pan and got.issues == ()
    assert next(r for r in got.refs if r.field == "pan").ordinal == first.ordinal


def test_udy_08_hidden_white_text_cannot_replace_a_value_it_makes_a_conflict() -> None:
    rendered = render_udyam(FULL, Variant.HIDDEN_TEXT, hidden_text="PAN : SYNCS0000X")
    got = ok(rendered.pdf)
    assert got.pan is None
    assert [(i.code, i.field) for i in got.issues] == [(up.CONFLICT_CODE, "pan")]


@pytest.mark.parametrize("shift", [-40, -20, 25, 60, 120])
def test_udy_09_a_shifted_value_column_still_parses_with_no_wrong_value(shift: int) -> None:
    got = ok(render_udyam(FULL, value_shift=shift).pdf)
    assert values(got) == values(FULL)


def test_udy_10_a_document_that_is_not_a_udyam_certificate_is_refused() -> None:
    bundle, _ = build_scenario_a(1)
    for pdf in (make_pdf(), render_bank_statement(bundle.bank_statements[0]).pdf):
        result = parse_udyam(pdf)
        assert (result.udyam, result.failure_code) == (None, up.UNSUPPORTED_LAYOUT_CODE)
        assert result.failure_detail == up.DETAIL_NOT_UDYAM


def test_udy_10b_a_title_with_no_known_field_is_refused() -> None:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, invariant=1)
    pdf.drawString(48, 770, ur.TITLE)
    pdf.drawString(48, 740, "Mobile : 0000000000")
    pdf.drawString(48, 720, ": orphan value")
    pdf.showPage()
    pdf.save()
    result = parse_udyam(buffer.getvalue())
    assert (result.failure_code, result.failure_detail) == (
        up.UNSUPPORTED_LAYOUT_CODE,
        up.DETAIL_NO_FIELDS,
    )


def test_udy_10c_unknown_lines_are_counted_not_kept() -> None:
    got = ok(render_udyam(FULL).pdf)
    assert got.ignored_lines == 2  # the notice and the page footer; the title is recognised


@pytest.mark.parametrize(
    "data",
    [b"", b"%PDF-1.7\n", render_udyam(A).pdf[:200], b"\x00" * 64],
    ids=["empty", "header-only", "truncated", "zeros"],
)
def test_udy_11_garbage_is_a_failure_never_an_exception(data: bytes) -> None:
    result = parse_udyam(data)
    assert (result.udyam, result.failure_code) == (None, up.CRASH_CODE)
    assert result.failure_detail == up.DETAIL_UNREADABLE


def test_udy_11b_more_pages_than_allowed_is_refused_not_truncated() -> None:
    result = parse_udyam(make_pdf(pages=3), max_pages=2)
    assert result.failure_code == up.CRASH_CODE


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(st.binary(max_size=2048))
def test_udy_11c_arbitrary_bytes_never_raise(data: bytes) -> None:
    result = parse_udyam(data)
    assert (result.udyam is None) != (result.failure_code is None)


_GOOD = render_udyam(FULL).pdf


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    st.integers(min_value=0, max_value=len(_GOOD) - 1),
    st.integers(min_value=0, max_value=255),
    st.integers(min_value=1, max_value=12),
)
def test_udy_11d_corrupted_certificates_never_raise(position: int, byte: int, run: int) -> None:
    data = bytearray(_GOOD)
    data[position : position + run] = bytes([byte]) * run
    result = parse_udyam(bytes(data))
    assert (result.udyam is None) != (result.failure_code is None)


def test_udy_12_parsing_logs_nothing_even_for_a_corrupt_file(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    parse_udyam(_GOOD)
    parse_udyam(_GOOD[: len(_GOOD) // 2])
    parse_udyam(render_udyam(FULL, Variant.ALTERED, field="pan", text="syncs1234x").pdf)
    assert caplog.records == []


def test_udy_13_the_report_carries_no_text_but_the_field_values() -> None:
    got = ok(render_udyam(FULL, Variant.ALTERED, field="pan", text="QQQQQ9999Q-NOT-KEPT").pdf)
    dumped = got.model_dump_json()
    for text in (ur.NOTICE, "Page 1 of 1", "QQQQQ9999Q", "Udyam Registration Number"):
        assert text not in dumped
    assert all(set(i.model_dump()) == {"code", "field", "page", "line"} for i in got.issues)


def test_udy_14_the_report_survives_the_parent_s_strict_json_validation() -> None:
    result = parse_udyam(render_udyam(FULL).pdf)
    assert UdyamParseReport.model_validate_json(result.model_dump_json()) == result
    assert UdyamParseReport.model_validate_json(_tampered({})) == result  # control for 14b


def _tampered(change: dict[str, object]) -> str:
    raw = json.loads(parse_udyam(render_udyam(FULL).pdf).model_dump_json())
    raw["udyam"].update(change)
    return json.dumps(raw)


@pytest.mark.parametrize(
    "change",
    [
        {"pan": "syncs1234x"},
        {"pan": "ABCDE\u0967\u0968\u0969\u096aF"},
        {"nic_code": "1071A"},
        {"enterprise_class": "Micro"},
        {"registration_number": "UDYAM-I-TS-00-0000001"},
        {"name": "SYN \u00c9"},
        {"nic_code": None},  # a ref without its value
        {"refs": []},  # values without refs
        {"page_count": 0},
        {"extra": 1},
        {"issues": [{"code": "E-NOT-REAL", "field": "pan", "page": 1, "line": 1}]},
    ],
)
def test_udy_14b_the_parent_refuses_a_report_the_child_should_not_have_sent(
    change: dict[str, object],
) -> None:
    with pytest.raises(ValueError):
        UdyamParseReport.model_validate_json(_tampered(change))


def test_udy_14c_a_report_is_either_a_result_or_a_failure() -> None:
    with pytest.raises(ValueError):
        UdyamParseReport(udyam=None, failure_code=None, failure_detail=None)
    with pytest.raises(ValueError):
        UdyamParseReport(udyam=None, failure_code=up.CRASH_CODE, failure_detail=None)
    with pytest.raises(ValueError):
        UdyamParseReport(udyam=None, failure_code="E-NOT-REAL", failure_detail="x")
    good = ok(_GOOD)
    with pytest.raises(ValueError):
        UdyamParseReport(udyam=good, failure_code=up.CRASH_CODE, failure_detail="x")
    raw = good.model_dump(mode="json")
    assert UdyamReport.model_validate_json(json.dumps(raw)) == good  # positive control
    with pytest.raises(ValueError):  # one field cited twice
        UdyamReport.model_validate_json(json.dumps({**raw, "refs": [*raw["refs"], raw["refs"][0]]}))
    with pytest.raises(ValueError):  # a ref on a page the document does not have
        page_two = {**raw["refs"][0], "page": 2}
        UdyamReport.model_validate_json(json.dumps({**raw, "refs": [page_two, *raw["refs"][1:]]}))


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


def test_udy_15_the_report_and_the_conversion_import_no_pdf_library() -> None:
    assert (
        _loaded("import saakshya.ingestion.parsers.udyam.report, saakshya.ingestion.udyam_evidence")
        == []
    )


def test_udy_15b_the_parser_itself_does_load_one() -> None:
    # The negative control: if this printed [], the check above would prove nothing.
    assert "pdfplumber" in _loaded("import saakshya.ingestion.parsers.udyam.parse")


# T-UDY-16..18 (Nikhil's review of #210, Tue 15 Dec): labels follow the same rule as values. Any non-ASCII character
# makes a line's label unknown, so a look-alike or an invisible character can never make a line count as a field.
# Built with chr() so this file stays ASCII.
KELVIN = chr(0x212A)  # folds to "k" under str.lower()
ZERO_WIDTH_SPACE = chr(0x200B)
CYRILLIC_A = chr(0x0430)


@pytest.mark.parametrize(
    "words",
    [
        [KELVIN],
        ["Na" + ZERO_WIDTH_SPACE + "me", "of", "Enterprise"],
        ["N" + CYRILLIC_A + "me", "of", "Enterprise"],
        ["Name", "of", "Enterprise" + ZERO_WIDTH_SPACE],
    ],
    ids=["kelvin", "zero-width-space", "cyrillic-a", "trailing-zero-width-space"],
)
def test_udy_16_a_label_with_any_non_ascii_character_has_no_key(words: list[str]) -> None:
    assert up._label(words) is None


def test_udy_16b_an_ascii_label_matches_only_exactly_in_lowercase() -> None:
    assert up.LABELS.get(up._label(["Name", "of", "Enterprise"]) or "") == "name"
    assert up.LABELS.get(up._label(["NAME", "OF", "ENTERPRISE"]) or "") == "name"
    for near in (
        ["Name-of", "Enterprise"],
        ["Nameof", "Enterprise"],
        ["Name", "of", "Enterprise."],
    ):
        assert up.LABELS.get(up._label(near) or "") is None, near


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
        ["Na" + ZERO_WIDTH_SPACE + "me", "of", "Enterprise"],
        ["N" + CYRILLIC_A + "me", "of", "Enterprise"],
    ],
    ids=["zero-width-space", "cyrillic-a"],
)
def test_udy_17_a_field_line_with_a_non_ascii_label_is_ignored_not_read(
    monkeypatch: pytest.MonkeyPatch, label: list[str]
) -> None:
    name = printed_value(FULL, "name")
    pan = printed_value(FULL, "pan")
    assert name is not None and pan is not None
    page = _page(ur.TITLE.split(), ["PAN", ":", pan], [*label, ":", *name.split()])
    monkeypatch.setattr(up, "extract_pages", lambda data, max_pages: (page,))
    got = ok(b"stand-in: extract_pages is replaced")
    assert (got.pan, got.name) == (pan, None)
    assert got.ignored_lines == 1
    assert [r.field for r in got.refs] == ["pan"]


def test_udy_18_a_title_with_a_non_ascii_character_is_not_a_title(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    title = ur.TITLE.replace("A", CYRILLIC_A.upper(), 1).split()  # Cyrillic capital A
    assert title != ur.TITLE.split()
    pan = printed_value(FULL, "pan")
    assert pan is not None
    page = _page(title, ["PAN", ":", pan])
    monkeypatch.setattr(up, "extract_pages", lambda data, max_pages: (page,))
    result = parse_udyam(b"stand-in: extract_pages is replaced")
    assert (result.failure_code, result.failure_detail) == (
        up.UNSUPPORTED_LAYOUT_CODE,
        up.DETAIL_NOT_UDYAM,
    )


# T-UDY-19..21 (Hansika's review, Tue 15 Dec): the title is read only from the document's first non-empty line, by
# exact lowercase equality with the whole printed title (after the ASCII rule), never as a substring of any line. So
# another document type that prints this parser's title inside a field value is refused, as is a title that is not
# the first line or carries other words.
OTHER_TITLE = "KNOW YOUR CUSTOMER (KYC) RECORD (SYNTHETIC)"  # the first line of a KYC record


def _refused(monkeypatch: pytest.MonkeyPatch, *pages: PageWords) -> tuple[str | None, str | None]:
    monkeypatch.setattr(up, "extract_pages", lambda data, max_pages: pages)
    result = parse_udyam(b"stand-in: extract_pages is replaced")
    return result.failure_code, result.failure_detail


@pytest.mark.parametrize(
    "value", [ur.TITLE, "UDYAM REGISTRATION CERTIFICATE"], ids=["full-title", "old-title-key"]
)
def test_udy_19_another_document_with_this_title_in_a_field_value_is_refused(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    pan = printed_value(FULL, "pan")
    assert pan is not None
    page = _page(OTHER_TITLE.split(), ["Name", ":", *value.split()], ["PAN", ":", pan])
    assert _refused(monkeypatch, page) == (up.UNSUPPORTED_LAYOUT_CODE, up.DETAIL_NOT_UDYAM)


@pytest.mark.parametrize(
    "first_lines",
    [
        [["Office", "copy"], ur.TITLE.split()],
        [[*ur.TITLE.split(), "COPY"]],
        [["COPY", "OF", *ur.TITLE.split()]],
        [["UDYAM", "REGISTRATION", "CERTIFICATE"]],
    ],
    ids=["exact-title-on-the-second-line", "trailing-word", "leading-words", "old-title-key-alone"],
)
def test_udy_20_only_the_exact_title_as_the_first_line_counts(
    monkeypatch: pytest.MonkeyPatch, first_lines: list[list[str]]
) -> None:
    pan = printed_value(FULL, "pan")
    assert pan is not None
    page = _page(*first_lines, ["PAN", ":", pan])
    assert _refused(monkeypatch, page) == (up.UNSUPPORTED_LAYOUT_CODE, up.DETAIL_NOT_UDYAM)


def test_udy_21_the_title_is_the_first_line_of_the_first_page_with_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pan = printed_value(FULL, "pan")
    assert pan is not None
    blank = PageWords(number=1, words=())
    second = PageWords(number=2, words=_page(ur.TITLE.split(), ["PAN", ":", pan]).words)
    monkeypatch.setattr(up, "extract_pages", lambda data, max_pages: (blank, second))
    got = ok(b"stand-in: extract_pages is replaced")
    assert got.pan == pan and got.page_count == 2
    assert [(r.field, r.page) for r in got.refs] == [("pan", 2)]
