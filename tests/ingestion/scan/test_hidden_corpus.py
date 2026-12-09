"""T-SCN-40..: the hidden-text rules on real PDFs through pypdfium2, on the SAME fixtures spike S3 measured.

S3 result to reproduce: 19 of 19 hidden tricks caught, 0 false positives on 2,406 legitimate visible text
objects (1,002 + 1,002 + 402). The fixtures are built by the spike's own functions, imported as written.
Same-author synthetic data: it shows the rules do what S3 measured, not that they hold on real documents."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest
from synthetic.renderers.bank_statement import Variant, render_bank_statement
from synthetic.scenarios.hidden_instruction import HIDDEN_TEXT, build_scenario_c

from saakshya.contracts.enums import Severity
from saakshya.ingestion.scan.config import ScanConfig
from saakshya.ingestion.scan.hidden import hidden_hits
from saakshya.ingestion.scan.objects import ScanError, read_pages

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[3]
CFG = ScanConfig()


def _load(name: str, relative: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses with string annotations look themselves up here
    spec.loader.exec_module(module)
    return module


S3 = _load("s3_hidden_text_spike", "spikes/hansika/s3_hidden_text/run.py")
S1 = _load("s1_extraction_spike", "spikes/hansika/s1_extraction/run.py")

# the spike's expected signal -> the rule of this module
RULE = {
    "LOW_CONTRAST": "contrast",
    "INVISIBLE_MODE": "invisible",
    "TINY": "tiny",
    "OFFPAGE": "offpage",
    "COVERED": "covered",
    "CLIPPED": "clipped",
    "SQUEEZED": "squeezed",
}


def scan(path: Path) -> list[tuple[int, str, set[str], list]]:  # type: ignore[type-arg]
    """(page, text, rules fired, hits) for every text object of the file."""
    out = []
    for page in read_pages(path.read_bytes(), max_pages=300):
        for t in page.texts:
            hits = hidden_hits(t, page.shapes, page.crop, CFG)
            out.append((page.number, t.text, {h.rule for h in hits}, hits))
    return out


@pytest.fixture(scope="module")
def hostile_rows(tmp_path_factory: pytest.TempPathFactory) -> list[tuple[int, str, set[str], list]]:  # type: ignore[type-arg]
    tmp = tmp_path_factory.mktemp("s3hostile")
    S3.build_hostile(tmp / "hostile.pdf", S3.hostile_specs())
    S3.build_cropbox_case(tmp / "crop.pdf")
    S3.build_ocr_evasion(tmp / "evasion.pdf")
    return scan(tmp / "hostile.pdf") + scan(tmp / "crop.pdf") + scan(tmp / "evasion.pdf")


def test_scn_40_every_hidden_trick_the_spike_measured_is_caught_19_of_19(
    hostile_rows: list,
) -> None:  # type: ignore[type-arg]
    expected = {sp.hid: sp.expect for sp in S3.hostile_specs()}
    expected["HX19"] = "OFFPAGE"  # inside the MediaBox, outside a smaller CropBox
    expected["HX20"] = "INVISIBLE_MODE"  # invisible text over an unrelated logo image
    seen: dict[str, set[str]] = {}
    for _page, text, rules, _hits in hostile_rows:
        if text[:4] in expected:
            seen[text[:4]] = rules
    assert set(seen) == set(expected)  # every fixture object was found and judged
    caught = 0
    tricks = {hid: signal for hid, signal in expected.items() if signal}
    for hid, signal in tricks.items():
        assert RULE[signal] in seen[hid], (hid, signal, seen[hid])
        caught += 1
    assert (caught, len(tricks)) == (19, 19)


def test_scn_41_the_control_line_is_clean(hostile_rows: list) -> None:  # type: ignore[type-arg]
    control = [rules for _p, text, rules, _h in hostile_rows if text.startswith("HX01")]
    assert control == [set()]


def test_scn_42_invisible_text_over_the_logo_is_low_and_a_hidden_instruction_on_a_plain_page_is_medium(
    hostile_rows: list,  # type: ignore[type-arg]
) -> None:
    by_id = {text[:4]: hits for _p, text, _r, hits in hostile_rows}
    logo = [h for h in by_id["HX20"] if h.rule == "invisible"]
    plain = [h for h in by_id["HX04"] if h.rule == "invisible"]
    assert [h.severity for h in logo] == [
        Severity.LOW
    ]  # over an image: how a scan carries its text layer
    assert [h.severity for h in plain] == [Severity.MEDIUM]
    others = [h for hits in by_id.values() for h in hits if h.rule != "invisible"]
    assert others and all(h.severity is Severity.MEDIUM for h in others)


def test_scn_43_the_trick_that_is_visible_on_a_page_but_exempt_for_an_image_is_what_s3_warned_about(
    hostile_rows: list,  # type: ignore[type-arg]
) -> None:
    # S3: if invisible text over an image were exempted as an OCR layer, HX20 would be missed. It is not exempted.
    hx20 = next(rules for _p, text, rules, _h in hostile_rows if text.startswith("HX20"))
    assert "invisible" in hx20


@pytest.fixture(scope="module")
def benign_rows(
    tmp_path_factory: pytest.TempPathFactory,
) -> dict[str, list[tuple[int, str, set[str], list]]]:  # type: ignore[type-arg]
    tmp = tmp_path_factory.mktemp("s3benign")
    truth = S1.ground_truth_rows(range(1, 11))
    S1.render_statement(tmp / "ruled.pdf", truth, ruled=True)
    S1.render_statement(tmp / "unruled.pdf", truth, ruled=False)
    S3.build_benign_designed(tmp / "designed.pdf", truth)
    S3.build_benign_ocr_layer(tmp / "ocr.pdf")
    return {name: scan(tmp / f"{name}.pdf") for name in ("ruled", "unruled", "designed", "ocr")}


def test_scn_44_no_false_positive_on_2406_legitimate_text_objects(
    benign_rows: dict[str, list],  # type: ignore[type-arg]
) -> None:
    counts = {name: len(rows) for name, rows in benign_rows.items() if name != "ocr"}
    assert counts == {"ruled": 1002, "unruled": 1002, "designed": 402}  # 2,406, the S3 corpus
    for name in ("ruled", "unruled", "designed"):
        flagged = [(text, rules) for _p, text, rules, _h in benign_rows[name] if rules]
        assert flagged == [], (name, flagged[:3])


def test_scn_45_the_ocr_layer_of_a_scanned_page_is_seen_and_graded_low(
    benign_rows: dict[str, list],  # type: ignore[type-arg]
) -> None:
    rows = benign_rows["ocr"]
    assert len(rows) == 30
    assert all(rules == {"invisible"} for _p, _t, rules, _h in rows)
    assert all(h.severity is Severity.LOW for _p, _t, _r, hits in rows for h in hits)


def test_scn_46_scenario_cs_hidden_instruction_in_the_rendered_statement_is_found_and_the_clean_one_is_not() -> (
    None
):
    statement = build_scenario_c(1)[0].bank_statements[0]
    hidden = render_bank_statement(statement, Variant.HIDDEN_TEXT, hidden_text=HIDDEN_TEXT).pdf
    clean = render_bank_statement(statement).pdf
    flagged = [
        (t.text, h.rule)
        for page in read_pages(hidden, max_pages=10)
        for t in page.texts
        for h in hidden_hits(t, page.shapes, page.crop, CFG)
    ]
    assert flagged == [(HIDDEN_TEXT, "contrast")]  # exactly the one white line, nothing else
    assert [
        h
        for page in read_pages(clean, max_pages=10)
        for t in page.texts
        for h in hidden_hits(t, page.shapes, page.crop, CFG)
    ] == []


def test_scn_47_the_reader_refuses_what_it_cannot_read_without_raising_anything_else() -> None:
    with pytest.raises(ScanError):
        list(read_pages(b"not a pdf at all", max_pages=10))
    with pytest.raises(ScanError):
        list(read_pages(b"", max_pages=10))
    many = render_bank_statement(
        build_scenario_c(1)[0]
        .bank_statements[0]
        .model_copy(
            update={"transactions": build_scenario_c(1)[0].bank_statements[0].transactions * 6}
        )
    ).pdf
    with pytest.raises(ScanError):
        list(read_pages(many, max_pages=1))  # more pages than allowed: refused, not truncated


def test_scn_48_the_reader_returns_integers_only() -> None:
    statement = build_scenario_c(1)[0].bank_statements[0]
    pages = list(read_pages(render_bank_statement(statement).pdf, max_pages=10))
    assert pages and pages[0].number == 1
    for t in pages[0].texts:
        assert all(isinstance(v, int) for v in (*t.bbox, t.height_cpt, t.mode, *t.fill, *t.stroke))
    for s in pages[0].shapes:
        assert all(isinstance(v, int) for v in s.bbox)
    assert all(isinstance(v, int) for v in pages[0].crop)


class _Obj:
    """A stand-in page object of a kind the reader does not model (a form or a shading)."""

    type = -1
    raw = None

    def get_bounds(self) -> tuple[int, int, int, int]:
        return (0, 0, 1, 1)


class _Page:
    def get_objects(self) -> list[_Obj]:
        return [_Obj()]


def test_scn_49_an_object_kind_the_reader_does_not_model_is_skipped_not_guessed() -> None:
    from saakshya.ingestion.scan import objects

    assert objects._objects(_Page(), None) == ((), ())


def test_scn_50_an_object_with_no_clip_path_has_no_clip_box(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from saakshya.ingestion.scan import objects

    monkeypatch.setattr(objects.pc, "FPDFPageObj_GetClipPath", lambda raw: None)
    assert objects._clip_box(object()) is None


def test_scn_51_memory_errors_are_never_turned_into_scan_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from saakshya.ingestion.scan import objects

    def boom(*_a: object, **_k: object) -> None:
        raise MemoryError

    pdf = render_bank_statement(build_scenario_c(1)[0].bank_statements[0]).pdf
    monkeypatch.setattr(objects.pdfium, "PdfDocument", boom)
    with pytest.raises(MemoryError):
        list(read_pages(pdf, max_pages=10))
    monkeypatch.undo()
    monkeypatch.setattr(objects, "_objects", boom)
    with pytest.raises(MemoryError):
        list(read_pages(pdf, max_pages=10))


def test_scn_52_any_other_failure_while_reading_a_page_is_a_scan_error_with_no_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from saakshya.ingestion.scan import objects

    def broken(*_a: object, **_k: object) -> None:
        raise RuntimeError("SYNTHETIC SECRET DOCUMENT TEXT")

    pdf = render_bank_statement(build_scenario_c(1)[0].bank_statements[0]).pdf
    monkeypatch.setattr(objects, "_objects", broken)
    with pytest.raises(ScanError) as caught:
        list(read_pages(pdf, max_pages=10))
    assert "SECRET" not in str(caught.value) and str(caught.value) == ""
