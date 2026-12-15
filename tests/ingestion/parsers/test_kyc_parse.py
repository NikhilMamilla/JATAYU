"""T-KYC-01..: the KYC record parser (W3-RS-07) against rendered PDFs with known ground truth.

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
from synthetic.renderers import kyc_pack as kr
from synthetic.renderers.bank_statement import render_bank_statement
from synthetic.renderers.kyc_pack import Variant, printed_value, render_kyc_pack
from synthetic.scenarios.circular import build_scenario_b
from synthetic.scenarios.clean import build_scenario_a
from synthetic.scenarios.hidden_instruction import build_scenario_c
from tests.ingestion.conftest import make_pdf

from saakshya.contracts.parsed import KycPack
from saakshya.ingestion.parsers.bank.extract import PageWords, Word
from saakshya.ingestion.parsers.kyc import parse as kp
from saakshya.ingestion.parsers.kyc.parse import parse_kyc, read_value
from saakshya.ingestion.parsers.kyc.report import KYC_FIELDS, KycParseReport, KycReport

pytestmark = pytest.mark.unit

BUILDERS = {"A": build_scenario_a, "B": build_scenario_b, "C": build_scenario_c}
ALL = [(n, p) for n in BUILDERS for p in BUILDERS[n](1)[0].kyc_packs]
IDS = [f"{n}-{i}" for i, (n, _) in enumerate(ALL)]
A = ALL[0][1]
GSTIN = "36SYNCS1234X1Z5"
"""Structure-valid, made-up GSTIN (state 36, the PAN, entity 1, Z, a check character never verified)."""
FULL = A.model_copy(update={"gstin": GSTIN})


def ok(pdf: bytes) -> KycReport:
    result = parse_kyc(pdf)
    assert result.failure_code is None and result.kyc is not None, result.failure_detail
    return result.kyc


def values(report: KycReport | KycPack) -> dict[str, object]:
    return {name: getattr(report, name) for name in KYC_FIELDS}


def test_kyc_00_scenarios_a_and_c_carry_a_kyc_pack() -> None:
    assert {n for n, _ in ALL} >= {"A", "C"}


@pytest.mark.parametrize(("name", "pack"), ALL, ids=IDS)
def test_kyc_01_every_field_equals_the_seeded_fixture(name: str, pack: KycPack) -> None:
    rendered = render_kyc_pack(pack)
    got = ok(rendered.pdf)
    assert values(got) == values(pack)
    assert got.issues == ()
    refs = {r.field: (r.page, r.ordinal, r.text) for r in got.refs}
    assert refs == {p.field: (p.page, p.ordinal, p.text) for p in rendered.printed}


def test_kyc_02_a_printed_gstin_is_read_with_a_ref() -> None:
    got = ok(render_kyc_pack(FULL).pdf)
    assert got.gstin == GSTIN
    assert {r.field for r in got.refs} == set(KYC_FIELDS)


def test_kyc_02b_the_subject_is_not_on_the_page_and_not_in_the_report() -> None:
    assert "subject" not in KycReport.model_fields
    assert "subject" not in kr.FIELD_NAMES


@pytest.mark.parametrize("field", KYC_FIELDS)
def test_kyc_03_each_deleted_line_gives_none_and_leaves_the_rest(field: str) -> None:
    rendered = render_kyc_pack(FULL, Variant.DELETED, field=field)
    got = ok(rendered.pdf)
    assert getattr(got, field) is None and got.issues == ()
    assert {n: v for n, v in values(got).items() if n != field} == {
        n: v for n, v in values(FULL).items() if n != field
    }
    assert {r.field: r.ordinal for r in got.refs} == {p.field: p.ordinal for p in rendered.printed}


ALTERED = [
    ("pan", "syncs1234x", kp.FIELD_INVALID_CODE),
    ("pan", "SYNCS1234", kp.FIELD_INVALID_CODE),
    ("gstin", "36syncs1234x1z5", kp.FIELD_INVALID_CODE),
    ("gstin", "36SYNCS1234X0Z5", kp.FIELD_INVALID_CODE),  # entity 0 is not allowed
    ("gstin", "36SYNCS1234X1Y5", kp.FIELD_INVALID_CODE),  # 14th character must be Z
    ("gstin", "36SYNCS1234X1Z", kp.FIELD_INVALID_CODE),
    ("date_of_birth_or_incorporation", "2015-06-01", kp.AMBIGUOUS_CODE),
    ("date_of_birth_or_incorporation", "30/02/2015", kp.FIELD_INVALID_CODE),
    ("name", "SYN " + chr(0xC9) + " TRADERS", kp.FIELD_INVALID_CODE),
]


@pytest.mark.parametrize(
    ("field", "text", "code"), ALTERED, ids=[f"{f}-{t!a}" for f, t, _ in ALTERED]
)
def test_kyc_04_a_value_that_fails_its_rule_is_dropped_with_an_issue(
    field: str, text: str, code: str
) -> None:
    rendered = render_kyc_pack(FULL, Variant.ALTERED, field=field, text=text)
    got = ok(rendered.pdf)
    line = next(p for p in rendered.printed if p.field == field)
    assert getattr(got, field) is None
    assert [(i.code, i.field, i.line) for i in got.issues] == [(code, field, line.ordinal)]
    truth = {p.field: p.ordinal for p in rendered.printed if p.field != field}
    assert {r.field: r.ordinal for r in got.refs} == truth


HOSTILE = [
    ("pan", chr(0x0410) + "BCDE1234F"),  # Cyrillic A
    ("pan", "ABCDE123" + chr(0x0967) + "F"),  # Devanagari digit
    ("pan", "ABCDE1234F" + chr(0x200B)),
    ("gstin", "3" + chr(0xFF16) + "SYNCS1234X1Z5"),  # full-width 6
    ("gstin", "36SYNCS1234X1" + chr(0x0396) + "5"),  # Greek capital zeta
    ("name", "SYN TRADERS" + chr(0x202E)),
    ("name", ""),
    ("date_of_birth_or_incorporation", "01/06/" + chr(0x0662) + "015"),
]


@pytest.mark.parametrize(("field", "text"), HOSTILE, ids=[f"{f}-{t!a}" for f, t in HOSTILE])
def test_kyc_05_look_alikes_and_non_ascii_are_refused(field: str, text: str) -> None:
    value, code = read_value(field, text)  # type: ignore[arg-type]
    assert value is None and code in (kp.FIELD_INVALID_CODE, kp.AMBIGUOUS_CODE)


def test_kyc_05b_the_clean_values_pass_the_same_function() -> None:
    for field in KYC_FIELDS:
        text = printed_value(FULL, field)
        assert text is not None
        assert read_value(field, text) == (getattr(FULL, field), None)


def test_kyc_06_one_field_with_two_values_is_dropped_and_one_value_twice_is_kept() -> None:
    rendered = render_kyc_pack(FULL, Variant.DUPLICATED, field="pan", text="SYNCS0000X")
    got = ok(rendered.pdf)
    second = [p for p in rendered.printed if p.field == "pan"][1]
    assert got.pan is None
    assert [(i.code, i.line) for i in got.issues] == [(kp.CONFLICT_CODE, second.ordinal)]
    assert FULL.pan is not None
    same = ok(render_kyc_pack(FULL, Variant.DUPLICATED, field="pan", text=FULL.pan).pdf)
    assert same.pan == FULL.pan and same.issues == ()


def test_kyc_07_a_document_that_is_not_a_kyc_record_is_refused() -> None:
    statement = build_scenario_a(1)[0].bank_statements[0]
    for pdf in (make_pdf(), render_bank_statement(statement).pdf):
        result = parse_kyc(pdf)
        assert (result.failure_code, result.failure_detail) == (
            kp.UNSUPPORTED_LAYOUT_CODE,
            kp.DETAIL_NOT_KYC,
        )
    result = parse_kyc(make_pdf(text=kr.TITLE))
    assert (result.failure_code, result.failure_detail) == (
        kp.UNSUPPORTED_LAYOUT_CODE,
        kp.DETAIL_NO_FIELDS,
    )


@pytest.mark.parametrize(
    "data", [b"", b"%PDF-1.7\n", render_kyc_pack(A).pdf[:200]], ids=["empty", "header", "truncated"]
)
def test_kyc_08_garbage_is_a_failure_never_an_exception(data: bytes) -> None:
    result = parse_kyc(data)
    assert (result.kyc, result.failure_code) == (None, kp.CRASH_CODE)


_GOOD = render_kyc_pack(FULL).pdf


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    st.integers(min_value=0, max_value=len(_GOOD) - 1),
    st.integers(min_value=0, max_value=255),
    st.integers(min_value=1, max_value=12),
)
def test_kyc_08b_corrupted_records_never_raise(position: int, byte: int, run: int) -> None:
    data = bytearray(_GOOD)
    data[position : position + run] = bytes([byte]) * run
    result = parse_kyc(bytes(data))
    assert (result.kyc is None) != (result.failure_code is None)


def test_kyc_09_parsing_logs_nothing_and_keeps_no_label_text(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    got = ok(_GOOD)
    parse_kyc(_GOOD[: len(_GOOD) // 2])
    assert caplog.records == []
    dumped = got.model_dump_json()
    for text in (kr.NOTICE, "Page 1 of 1", "Date of Birth"):
        assert text not in dumped


def test_kyc_10_the_parent_s_strict_json_validation_accepts_it_and_refuses_tampering() -> None:
    result = parse_kyc(_GOOD)
    raw = json.loads(result.model_dump_json())
    assert KycParseReport.model_validate_json(json.dumps(raw)) == result
    for change in (
        {"pan": "syncs1234x"},
        {"gstin": "36SYNCS1234X0Z5"},
        {"gstin": None},
        {"refs": []},
        {"subject": "APPLICANT"},
        {"extra": 1},
    ):
        bad = {**raw, "kyc": {**raw["kyc"], **change}}
        with pytest.raises(ValueError):
            KycParseReport.model_validate_json(json.dumps(bad))
    for args in (
        {"kyc": None, "failure_code": None, "failure_detail": None},
        {"kyc": None, "failure_code": kp.CRASH_CODE, "failure_detail": None},
        {"kyc": None, "failure_code": "E-NOT-REAL", "failure_detail": "x"},
    ):
        with pytest.raises(ValueError):
            KycParseReport(**args)  # type: ignore[arg-type]
    report = raw["kyc"]
    for bad_refs in (
        [*report["refs"], report["refs"][0]],
        [{**report["refs"][0], "page": 2}, *report["refs"][1:]],
    ):
        with pytest.raises(ValueError):
            KycReport.model_validate_json(json.dumps({**report, "refs": bad_refs}))
    with pytest.raises(ValueError):
        KycReport.model_validate_json(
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


def test_kyc_11_the_report_and_the_conversion_import_no_pdf_library() -> None:
    assert (
        _loaded("import saakshya.ingestion.parsers.kyc.report, saakshya.ingestion.kyc_evidence")
        == []
    )
    assert "pdfplumber" in _loaded("import saakshya.ingestion.parsers.kyc.parse")


# T-KYC-label rule (Nikhil's review, Tue 15 Dec): labels follow the same rule as values. Any non-ASCII character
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
def test_kyc_12_a_label_with_any_non_ascii_character_has_no_key(words: list[str]) -> None:
    assert kp._label(words) is None


def test_kyc_12b_an_ascii_label_matches_only_exactly_in_lowercase() -> None:
    assert kp.LABELS.get(kp._label(["Name"]) or "") == "name"
    assert kp.LABELS.get(kp._label(["NAME"]) or "") == "name"
    for near in (["Name."], ["Name-"]):
        assert kp.LABELS.get(kp._label(near) or "") is None, near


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
def test_kyc_13_a_field_line_with_a_non_ascii_label_is_ignored_not_read(
    monkeypatch: pytest.MonkeyPatch, label: list[str]
) -> None:
    name = printed_value(FULL, "name")
    pan = printed_value(FULL, "pan")
    assert name is not None and pan is not None
    page = _page(kr.TITLE.split(), ["PAN", ":", pan], [*label, ":", *name.split()])
    monkeypatch.setattr(kp, "extract_pages", lambda data, max_pages: (page,))
    got = ok(b"stand-in: extract_pages is replaced")
    assert (got.pan, got.name) == (pan, None)
    assert got.ignored_lines == 1
    assert [r.field for r in got.refs] == ["pan"]


def test_kyc_14_a_title_with_a_non_ascii_character_is_not_a_title(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    title = kr.TITLE.replace("O", chr(0x041E), 1).split()  # Cyrillic capital O (the title has no A)
    assert title != kr.TITLE.split()
    pan = printed_value(FULL, "pan")
    assert pan is not None
    page = _page(title, ["PAN", ":", pan])
    monkeypatch.setattr(kp, "extract_pages", lambda data, max_pages: (page,))
    result = parse_kyc(b"stand-in: extract_pages is replaced")
    assert (result.failure_code, result.failure_detail) == (
        kp.UNSUPPORTED_LAYOUT_CODE,
        kp.DETAIL_NOT_KYC,
    )


def test_kyc_15_a_title_with_the_kelvin_sign_is_not_a_title(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # "\u212aNOW YOUR CUSTOMER".lower() is "know your customer": the old key would have accepted it as the title.
    title = kr.TITLE.replace("K", KELVIN, 1).split()
    pan = printed_value(FULL, "pan")
    assert pan is not None
    page = _page(title, ["PAN", ":", pan])
    monkeypatch.setattr(kp, "extract_pages", lambda data, max_pages: (page,))
    result = parse_kyc(b"stand-in: extract_pages is replaced")
    assert (result.failure_code, result.failure_detail) == (
        kp.UNSUPPORTED_LAYOUT_CODE,
        kp.DETAIL_NOT_KYC,
    )


# T-KYC-16..18 (Hansika's review, Tue 15 Dec): the title is read only from the document's first non-empty line, by
# exact lowercase equality with the whole printed title (after the ASCII rule), never as a substring of any line. So
# another document type that prints this parser's title inside a field value is refused, as is a title that is not
# the first line or carries other words.
OTHER_TITLE = "UDYAM REGISTRATION CERTIFICATE (SYNTHETIC)"  # the first line of a Udyam certificate


def _refused(monkeypatch: pytest.MonkeyPatch, *pages: PageWords) -> tuple[str | None, str | None]:
    monkeypatch.setattr(kp, "extract_pages", lambda data, max_pages: pages)
    result = parse_kyc(b"stand-in: extract_pages is replaced")
    return result.failure_code, result.failure_detail


@pytest.mark.parametrize(
    "value", [kr.TITLE, "KNOW YOUR CUSTOMER"], ids=["full-title", "old-title-key"]
)
def test_kyc_16_another_document_with_this_title_in_a_field_value_is_refused(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    pan = printed_value(FULL, "pan")
    assert pan is not None
    page = _page(OTHER_TITLE.split(), ["Name", ":", *value.split()], ["PAN", ":", pan])
    assert _refused(monkeypatch, page) == (kp.UNSUPPORTED_LAYOUT_CODE, kp.DETAIL_NOT_KYC)


@pytest.mark.parametrize(
    "first_lines",
    [
        [["Office", "copy"], kr.TITLE.split()],
        [[*kr.TITLE.split(), "COPY"]],
        [["COPY", "OF", *kr.TITLE.split()]],
        [["KNOW", "YOUR", "CUSTOMER"]],
    ],
    ids=["exact-title-on-the-second-line", "trailing-word", "leading-words", "old-title-key-alone"],
)
def test_kyc_17_only_the_exact_title_as_the_first_line_counts(
    monkeypatch: pytest.MonkeyPatch, first_lines: list[list[str]]
) -> None:
    pan = printed_value(FULL, "pan")
    assert pan is not None
    page = _page(*first_lines, ["PAN", ":", pan])
    assert _refused(monkeypatch, page) == (kp.UNSUPPORTED_LAYOUT_CODE, kp.DETAIL_NOT_KYC)


def test_kyc_18_the_title_is_the_first_line_of_the_first_page_with_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pan = printed_value(FULL, "pan")
    assert pan is not None
    blank = PageWords(number=1, words=())
    second = PageWords(number=2, words=_page(kr.TITLE.split(), ["PAN", ":", pan]).words)
    monkeypatch.setattr(kp, "extract_pages", lambda data, max_pages: (blank, second))
    got = ok(b"stand-in: extract_pages is replaced")
    assert got.pan == pan and got.page_count == 2
    assert [(r.field, r.page) for r in got.refs] == [("pan", 2)]
