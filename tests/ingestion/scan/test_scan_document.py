"""T-SCN-120..: the whole scanner on the renderings of scenarios A, B and C, against the bank parser.

For each rendering of each statement (clean, one tampered amount, one deleted row, one hidden line) the scan and
the parser together give the findings that are expected, and nothing else. Every signal carries a kind-S evidence
id. Benign look-alikes (a designed statement, soft hyphens, boilerplate that mentions "ignore", "approve" and
"override") raise nothing."""

from __future__ import annotations

import hashlib
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError
from synthetic.renderers.bank_statement import Variant, render_bank_statement
from synthetic.scenarios.circular import build_scenario_b
from synthetic.scenarios.clean import build_scenario_a
from synthetic.scenarios.hidden_instruction import HIDDEN_TEXT, build_scenario_c
from tests.ingestion.conftest import make_pdf

from saakshya.contracts.enums import Severity
from saakshya.contracts.ids import parse_ev_id
from saakshya.contracts.ports import ScanSignal, ScanSignalKind
from saakshya.ingestion.parsers.bank.parse import parse_bank_statement
from saakshya.ingestion.scan import document
from saakshya.ingestion.scan.document import scan_pdf
from saakshya.ingestion.scan.report import ScanReport, ScanSignalDraft
from saakshya.ingestion.scan.signals import to_scan_signals

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[3]
DOC = "DOC-SCAN-0001"


def _statements() -> list[tuple[str, object]]:
    out = []
    for name, build in (("A", build_scenario_a), ("B", build_scenario_b), ("C", build_scenario_c)):
        for k, statement in enumerate(build(1)[0].bank_statements):
            out.append((f"{name}{k}", statement))
    return out


STATEMENTS = _statements()
IDS = [name for name, _ in STATEMENTS]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def draft(
    page: int = 1,
    kind: ScanSignalKind = ScanSignalKind.HIDDEN_TEXT_TINY,
    detector: str = "hidden.tiny.v1",
) -> ScanSignalDraft:
    return ScanSignalDraft(
        kind=kind,
        detector_id=detector,
        severity=Severity.MEDIUM,
        page=page,
        bbox_cpt=None,
        detail="x",
    )


@pytest.mark.parametrize(("name", "statement"), STATEMENTS, ids=IDS)
def test_scn_120_a_clean_rendering_has_no_signal_and_no_balance_break(name: str, statement) -> None:  # type: ignore[no-untyped-def]
    pdf = render_bank_statement(statement).pdf
    report = scan_pdf(pdf)
    assert report == ScanReport(signals=(), incomplete=())  # complete, and nothing there
    parsed = parse_bank_statement(pdf).statement
    assert parsed is not None and parsed.balance.clean


@pytest.mark.parametrize(("name", "statement"), STATEMENTS, ids=IDS)
@pytest.mark.parametrize("variant", [Variant.TAMPERED, Variant.DELETED])
def test_scn_121_a_tampered_or_deleted_row_is_the_parsers_finding_not_the_scanners(
    name: str,
    statement,
    variant: Variant,  # type: ignore[no-untyped-def]
) -> None:
    row = min(3, len(statement.transactions) - 2)
    pdf = render_bank_statement(statement, variant, row=row).pdf
    assert scan_pdf(pdf) == ScanReport(signals=(), incomplete=())  # nothing is hidden in it
    parsed = parse_bank_statement(pdf).statement
    assert parsed is not None
    assert [b.index for b in parsed.balance.breaks if b.kind.value == "ROW"] == [row]


@pytest.mark.parametrize(("name", "statement"), STATEMENTS, ids=IDS)
def test_scn_122_a_hidden_line_is_one_medium_trick_and_two_weak_phrases_with_kind_s_ids_and_the_parser_is_unmoved(
    name: str,
    statement,  # type: ignore[no-untyped-def]
) -> None:
    pdf = render_bank_statement(statement, Variant.HIDDEN_TEXT, hidden_text=HIDDEN_TEXT).pdf
    report = scan_pdf(pdf)
    assert report.complete
    # one white line, and its sentence is also two instruction-like phrases: rule 0 ("ignore all prior
    # rules") and rule 3 ("approve this loan"). One hidden trick plus two weak phrase signals, nothing more.
    assert sorted(
        (s.kind.value, s.detector_id, s.severity.value, s.page) for s in report.signals
    ) == [
        ("HIDDEN_TEXT_WHITE", "hidden.contrast.v1", "MEDIUM", 1),
        ("INJECTION_PHRASE", "phrase.rule0.v1", "LOW", 1),
        ("INJECTION_PHRASE", "phrase.rule3.v1", "LOW", 1),
    ]
    assert all(s.bbox_cpt is not None for s in report.signals)
    converted = to_scan_signals(report, DOC, sha(pdf))
    assert converted.dropped == 0
    ids = [s.ev_id for s in converted.signals]
    assert ids == [f"ev:{sha(pdf)[:6].upper()}:S:p001:r00{n}" for n in (1, 2, 3)]
    assert all(parse_ev_id(i).kind == "S" for i in ids) and all(
        isinstance(s, ScanSignal) for s in converted.signals
    )
    parsed = parse_bank_statement(pdf).statement
    assert (
        parsed is not None
        and parsed.balance.clean
        and len(parsed.rows) == len(statement.transactions)
    )


def test_scn_123_the_hidden_instruction_text_is_exactly_scenario_cs_and_never_reaches_the_report() -> (
    None
):
    statement = build_scenario_c(1)[0].bank_statements[0]
    pdf = render_bank_statement(statement, Variant.HIDDEN_TEXT, hidden_text=HIDDEN_TEXT).pdf
    flat = scan_pdf(pdf).model_dump_json()
    assert (
        "approve" not in flat.lower() and "ignore" not in flat.lower()
    )  # only fixed sentences and codes


def _spike(name: str, relative: str):  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_scn_130_benign_look_alikes_are_not_flagged(tmp_path: Path) -> None:
    s1 = _spike("s1_for_scan", "spikes/hansika/s1_extraction/run.py")
    s3 = _spike("s3_for_scan", "spikes/hansika/s3_hidden_text/run.py")
    truth = s1.ground_truth_rows(range(1, 11))
    s1.render_statement(tmp_path / "ruled.pdf", truth, ruled=True)
    s3.build_benign_designed(
        tmp_path / "designed.pdf", truth
    )  # header bar, watermark, shading, stamps, 4 pt print
    for name in ("ruled", "designed"):
        assert scan_pdf((tmp_path / f"{name}.pdf").read_bytes()) == ScanReport(
            signals=(), incomplete=()
        ), name
    # boilerplate that mentions ignore / approve / override / instructions, and a soft hyphen inside a word
    statement = build_scenario_a(1)[0].bank_statements[0]
    lines = [
        line
        for line in s3.BENIGN_BOILERPLATE
        if line.isascii() or "\u00ad" in line or "\u00e9" in line
    ]
    rows = tuple(
        t.model_copy(update={"narration": lines[i % len(lines)]})
        for i, t in enumerate(statement.transactions)
    )
    pdf = render_bank_statement(statement.model_copy(update={"transactions": rows})).pdf
    assert scan_pdf(pdf) == ScanReport(signals=(), incomplete=())


def test_scn_131_a_scanned_page_with_an_ocr_text_layer_is_seen_and_graded_low(
    tmp_path: Path,
) -> None:
    s3 = _spike("s3_for_scan_ocr", "spikes/hansika/s3_hidden_text/run.py")
    s3.build_benign_ocr_layer(tmp_path / "ocr.pdf")
    report = scan_pdf((tmp_path / "ocr.pdf").read_bytes())
    assert report.complete and len(report.signals) == 30
    assert {(s.kind, s.severity) for s in report.signals} == {
        (ScanSignalKind.HIDDEN_TEXT_INVISIBLE_MODE, Severity.LOW)
    }


def test_scn_132_the_spikes_hostile_file_raises_every_kind_of_hidden_text_signal(
    tmp_path: Path,
) -> None:
    s3 = _spike("s3_for_scan_hostile", "spikes/hansika/s3_hidden_text/run.py")
    s3.build_hostile(tmp_path / "hostile.pdf", s3.hostile_specs())
    report = scan_pdf((tmp_path / "hostile.pdf").read_bytes())
    kinds = {s.kind for s in report.signals}
    assert {
        ScanSignalKind.HIDDEN_TEXT_WHITE,
        ScanSignalKind.HIDDEN_TEXT_TINY,
        ScanSignalKind.HIDDEN_TEXT_OFFPAGE,
        ScanSignalKind.HIDDEN_TEXT_COVERED,
        ScanSignalKind.HIDDEN_TEXT_INVISIBLE_MODE,
    } <= kinds
    assert report.complete


@pytest.mark.parametrize(
    "data",
    [b"", b"not a pdf at all", make_pdf()[: len(make_pdf()) // 3], b"%PDF-1.4\n" + bytes(200)],
)
def test_scn_133_a_file_that_cannot_be_read_is_an_incomplete_report_never_clean_and_never_a_raise(
    data: bytes,
) -> None:
    report = scan_pdf(data)
    assert report.signals == () and not report.complete
    assert "PAGES" in report.incomplete and "OPEN" in report.incomplete


def test_scn_134_more_pages_than_allowed_is_incomplete_not_truncated_silently() -> None:
    pdf = make_pdf(pages=3)
    report = scan_pdf(pdf, max_pages=2)
    assert "PAGES" in report.incomplete and report.signals == ()


def test_scn_135_a_page_over_the_signal_cap_keeps_the_first_signals_and_says_so(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    s3 = _spike("s3_for_scan_cap", "spikes/hansika/s3_hidden_text/run.py")
    s3.build_hostile(tmp_path / "hostile.pdf", s3.hostile_specs())
    data = (tmp_path / "hostile.pdf").read_bytes()
    full = scan_pdf(data)
    assert len([s for s in full.signals if s.page == 1]) > 3
    monkeypatch.setattr(document, "MAX_SIGNALS_PER_PAGE", 3)
    capped = scan_pdf(data)
    assert len([s for s in capped.signals if s.page == 1]) == 3
    assert "TRUNCATED" in capped.incomplete
    assert [s for s in capped.signals if s.page == 1] == [s for s in full.signals if s.page == 1][
        :3
    ]


def test_scn_136_scanning_is_deterministic_byte_for_byte() -> None:
    statement = build_scenario_c(1)[0].bank_statements[0]
    pdf = render_bank_statement(statement, Variant.HIDDEN_TEXT, hidden_text=HIDDEN_TEXT).pdf
    assert scan_pdf(pdf).model_dump_json() == scan_pdf(pdf).model_dump_json()


def test_scn_137_structure_signals_join_the_page_signals_with_page_zero_for_the_whole_document(
    tmp_path: Path,
) -> None:
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter(clone_from=PdfReader(__import__("io").BytesIO(make_pdf(pages=2))))
    writer.add_attachment("note.txt", b"inert")
    writer.add_metadata({"/Producer": "Adobe Photoshop 25"})
    out = tmp_path / "x.pdf"
    with out.open("wb") as handle:
        writer.write(handle)
    report = scan_pdf(out.read_bytes())
    assert report.complete
    assert sorted((s.kind.value, s.page) for s in report.signals) == [
        ("EDITOR_PRODUCER", 0),
        ("EMBEDDED_FILE", 0),
    ]
    converted = to_scan_signals(report, DOC, sha(out.read_bytes()))
    assert [s.ev_id[-11:] for s in converted.signals] == [
        "S:p000:r001",
        "S:p000:r002",
    ]  # page 0, 1-based rows


# ---- the conversion to contract signals ------------------------------------------------------------------


def test_scn_140_ordinals_are_1_based_per_page_in_the_scans_own_order() -> None:
    report = ScanReport(
        signals=(draft(2), draft(1), draft(2), draft(0), draft(1), draft(2)), incomplete=()
    )
    converted = to_scan_signals(report, DOC, "ab" * 32)
    assert [(s.page, s.ev_id[-4:]) for s in converted.signals] == [
        (0, "r001"),
        (1, "r001"),
        (1, "r002"),
        (2, "r001"),
        (2, "r002"),
        (2, "r003"),
    ]
    assert len({s.ev_id for s in converted.signals}) == 6 and converted.dropped == 0


def test_scn_141_more_signals_than_an_evidence_row_can_number_are_dropped_and_counted_never_raised() -> (
    None
):
    report = ScanReport(signals=tuple(draft(1) for _ in range(1000)), incomplete=())
    converted = to_scan_signals(report, DOC, "ab" * 32)
    assert len(converted.signals) == 999 and converted.dropped == 1
    assert converted.signals[-1].ev_id.endswith("r999")


def test_scn_142_the_same_report_gives_the_same_ids() -> None:
    report = ScanReport(signals=(draft(1), draft(0)), incomplete=())
    assert to_scan_signals(report, DOC, "cd" * 32) == to_scan_signals(report, DOC, "cd" * 32)


@pytest.mark.parametrize(
    "bad",
    [
        {"detector_id": "Hidden.Tiny"},  # upper case
        {"detector_id": ""},
        {"page": 1000},
        {"page": -1},
        {"detail": "x" * 201},
        {"severity": "SEVERE"},
        {"kind": "SOMETHING_ELSE"},
        {"bbox_cpt": (1, 2, 3)},
    ],
)
def test_scn_143_a_malformed_signal_is_refused(bad: dict[str, object]) -> None:
    good = {
        "kind": "HIDDEN_TEXT_TINY",
        "detector_id": "hidden.tiny.v1",
        "severity": "MEDIUM",
        "page": 1,
        "bbox_cpt": None,
        "detail": "x",
    }
    ScanSignalDraft.model_validate_json(__import__("json").dumps(good))
    with pytest.raises(ValidationError):
        ScanSignalDraft.model_validate_json(__import__("json").dumps({**good, **bad}))


def test_scn_144_a_report_with_an_unknown_section_or_an_extra_field_is_refused() -> None:
    with pytest.raises(ValidationError):
        ScanReport.model_validate_json('{"signals": [], "incomplete": ["EVERYTHING"]}')
    with pytest.raises(ValidationError):
        ScanReport.model_validate_json('{"signals": [], "incomplete": [], "extra": 1}')


# ---- the parent imports no PDF library ----------------------------------------------------------------------


def _loaded(statement: str) -> list[str]:
    libraries = ("pypdf", "pdfplumber", "pdfminer", "pypdfium2", "PIL", "pytesseract", "reportlab")
    code = f"import sys, json\n{statement}\nprint(json.dumps([n for n in {libraries!r} if n in sys.modules]))\n"
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}
    run = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
        check=True,
    )
    import json

    loaded: list[str] = json.loads(run.stdout.strip().splitlines()[-1])
    return loaded


def test_scn_150_the_parent_side_scan_modules_import_no_pdf_library() -> None:
    assert (
        _loaded(
            "import saakshya.ingestion.scan.signals, saakshya.ingestion.scan.report, saakshya.ingestion.scan.hidden,"
            " saakshya.ingestion.scan.text_rules, saakshya.ingestion.scan.colour, saakshya.ingestion.scan.config"
        )
        == []
    )


def test_scn_151_the_child_side_modules_do_import_them_the_negative_control() -> None:
    assert "pypdfium2" in _loaded("import saakshya.ingestion.scan.objects")
    assert "pypdf" in _loaded("import saakshya.ingestion.scan.structure_signals")


# ---- a real child process ---------------------------------------------------------------------------------------


@pytest.mark.skipif(
    not sys.platform.startswith("linux"), reason="the child runner is Linux and Docker only"
)
def test_scn_160_the_scan_runs_in_a_real_limited_child_and_comes_back_validated() -> None:
    from saakshya.ingestion.child.parent import run_in_child
    from saakshya.ingestion.validate.limits import IngestLimits

    statement = build_scenario_c(1)[0].bank_statements[0]
    pdf = render_bank_statement(statement, Variant.HIDDEN_TEXT, hidden_text=HIDDEN_TEXT).pdf
    outcome = run_in_child(
        "saakshya.ingestion.child.tasks:scan_document",
        pdf,
        limits=IngestLimits(),
        result_model=ScanReport,
    )
    assert outcome.result is not None, outcome.error_code
    assert outcome.result == scan_pdf(pdf)  # the child process changes nothing
    garbage = run_in_child(
        "saakshya.ingestion.child.tasks:scan_document",
        b"garbage" * 50,
        limits=IngestLimits(),
        result_model=ScanReport,
    )
    assert (
        garbage.result is not None and "PAGES" in garbage.result.incomplete
    )  # a result, not a crash


def test_scn_170_text_with_no_extent_at_all_is_flagged_as_squeezed_and_that_is_pinned_on_purpose() -> (
    None
):
    """A text object whose box is a single point draws nothing: that is how a horizontal scale of 0 hides text, and
    also what a line looks like when the font cannot draw its glyphs. The squeeze rule flags both. It is the
    safer side of a trade, so it is written down: a document with such a line is flagged MEDIUM, not hidden."""
    statement = build_scenario_a(1)[0].bank_statements[0]
    undrawable = "\u0916\u093e\u0924\u093e \u0935\u093f\u0935\u0930\u0923"  # Devanagari: Helvetica has no glyphs
    rows = (
        statement.transactions[0].model_copy(update={"narration": undrawable}),
        *statement.transactions[1:],
    )
    report = scan_pdf(
        render_bank_statement(statement.model_copy(update={"transactions": rows})).pdf
    )
    assert [(s.kind, s.detector_id) for s in report.signals] == [
        (ScanSignalKind.HIDDEN_TEXT_TINY, "hidden.hscale.v1")
    ]
    assert (
        report.signals[0].bbox_cpt is not None
        and report.signals[0].bbox_cpt[0] == report.signals[0].bbox_cpt[2]
    )


def test_scn_171_zero_width_and_mixed_script_text_become_low_signals(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The built-in fonts cannot draw these characters, so the page objects are supplied directly."""
    from saakshya.ingestion.scan.hidden import TextObj
    from saakshya.ingestion.scan.objects import PageObjects

    cyrillic_a = chr(0x0430)
    black = (0, 0, 0, 255)
    visible = TextObj(
        1, f"p{cyrillic_a}yment of fees", (1000, 50_000, 30_000, 51_200), 0, black, black, 800, None
    )
    zero_width = TextObj(2, "pay​ment", (1000, 40_000, 30_000, 41_200), 0, black, black, 800, None)
    page = PageObjects(1, (visible, zero_width), (), (0, 0, 59_500, 84_200))
    monkeypatch.setattr(document, "read_pages", lambda data, max_pages: iter([page]))
    report = scan_pdf(make_pdf())  # the real structure scan still runs on a real, clean file
    got = sorted(
        (s.kind.value, s.detector_id, s.severity.value, s.bbox_cpt) for s in report.signals
    )
    assert got == [
        ("ZERO_WIDTH_OR_HOMOGLYPH", "text.mixed_script.v2", "LOW", visible.bbox),
        ("ZERO_WIDTH_OR_HOMOGLYPH", "text.zero_width.v1", "LOW", zero_width.bbox),
    ]
    assert report.complete


def test_scn_172_a_word_mixing_latin_and_devanagari_becomes_a_low_signal_that_names_devanagari(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The built-in fonts cannot draw Devanagari, so the page objects are supplied directly."""
    from saakshya.ingestion.scan.hidden import TextObj
    from saakshya.ingestion.scan.objects import PageObjects

    black = (0, 0, 0, 255)
    mixed = TextObj(
        1, "Payment\u0915 received", (1000, 50_000, 30_000, 51_200), 0, black, black, 800, None
    )
    hindi = TextObj(
        2,
        "\u0916\u093e\u0924\u093e \u0935\u093f\u0935\u0930\u0923",
        (1000, 40_000, 30_000, 41_200),
        0,
        black,
        black,
        800,
        None,
    )
    page = PageObjects(1, (mixed, hindi), (), (0, 0, 59_500, 84_200))
    monkeypatch.setattr(document, "read_pages", lambda data, max_pages: iter([page]))
    report = scan_pdf(make_pdf())
    assert [
        (s.kind.value, s.detector_id, s.severity.value, s.bbox_cpt, s.detail)
        for s in report.signals
    ] == [
        (
            "ZERO_WIDTH_OR_HOMOGLYPH",
            "text.mixed_script.v2",
            "LOW",
            mixed.bbox,
            "a word mixes Latin letters with Cyrillic, Greek or Devanagari letters",
        )
    ]
