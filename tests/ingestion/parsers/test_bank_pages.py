"""H4: a bank statement with a page missing, repeated or out of order, and one with a page that is a picture.

The printed "Page x of y" numbers say when pages are missing, repeated or swapped: the reader counts them
(`PAGE_SEQUENCE`), it never fills in or reorders a page. A page that is a picture (no text, an image over most of
the page) is never read (no OCR: a wrongly read digit is worse than a refusal), so the whole statement is refused
with E-ING-011."""

from __future__ import annotations

import io
import tempfile
from collections.abc import Callable, Sequence
from functools import cache
from pathlib import Path

import benchmarks.independent.documents as benchmark
import pypdfium2 as pdfium
import pytest
from PIL import Image
from pypdf import PdfReader, PdfWriter, Transformation
from pypdf.generic import RectangleObject
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from synthetic.lab import make as lab
from tests.ingestion.parsers.test_bank_profiles import S4

from saakshya.ingestion.parsers.bank.parse import (
    DETAIL_PICTURE,
    PageSequence,
    page_sequence,
    parse_bank_statement,
)

pytestmark = pytest.mark.unit


@cache
def _s4(layout: str) -> bytes:
    path = Path(tempfile.mkdtemp()) / "statement.pdf"
    S4.render(path, S4.make_statement(7, 150), getattr(S4, layout))
    return path.read_bytes()


@cache
def _lab() -> bytes:
    files = lab.make(lab.Choice("none", business="Sampurna Foods"))[0]
    return next(f.pdf for f in files if f.slot == "BANK_STATEMENT")


@cache
def _c2() -> bytes:
    rows = benchmark._steady("C2", 5_00_000_00)
    return benchmark.bank_statement(
        benchmark.Statement(benchmark.case_c2().business.name, rows, 6_00_000_00)
    )


def _count(pdf: bytes) -> int:
    return len(PdfReader(io.BytesIO(pdf)).pages)


def _pages(pdf: bytes, order: Sequence[int]) -> bytes:
    """The same file with its pages in `order` (0-based), as a page removed, repeated or swapped."""
    reader, writer = PdfReader(io.BytesIO(pdf)), PdfWriter()
    for index in order:
        writer.add_page(reader.pages[index])
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def _pictures(pdf: bytes, which: Sequence[int] | None = None) -> bytes:
    """Pages turned into pictures, as a scanner or a phone makes them: all of them, or the `which` (0-based) only."""
    document = pdfium.PdfDocument(pdf)
    images = [document[i].render(scale=2).to_pil().convert("RGB") for i in range(len(document))]
    reader, writer = PdfReader(io.BytesIO(pdf)), PdfWriter()
    for index, page in enumerate(reader.pages):
        if which is None or index in which:
            one = io.BytesIO()
            images[index].save(one, "PDF", resolution=144)
            writer.add_page(PdfReader(io.BytesIO(one.getvalue())).pages[0])
        else:
            writer.add_page(page)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def _stamped(pdf: bytes, line: Callable[[int, int], str | None], *, top: bool = False) -> bytes:
    """Each page with `line(page, pages)` drawn on a line of its own, at the bottom (or the top), as a bank prints its
    page numbers. None draws nothing on that page."""
    reader, writer = PdfReader(io.BytesIO(pdf)), PdfWriter()
    for index, page in enumerate(reader.pages):
        writer.add_page(page)
        text = line(index + 1, len(reader.pages))
        if text is None:
            continue
        width, height = float(page.mediabox.width), float(page.mediabox.height)
        one = io.BytesIO()
        drawn = canvas.Canvas(one, pagesize=(width, height))
        drawn.setFont("Helvetica", 7)
        drawn.drawString(width / 2 - 25, height - 12 if top else 8, text)
        drawn.save()
        writer.pages[index].merge_page(PdfReader(io.BytesIO(one.getvalue())).pages[0])
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


@cache
def _numbered_lab() -> bytes:
    """The lab statement, which prints no page numbers, with "Page x of y" at the bottom of every page."""
    return _stamped(_lab(), lambda page, pages: f"Page {page} of {pages}")


def _strips(pdf: bytes, which: int, strips: int = 3) -> bytes:
    """Page `which` (0-based) turned into a scan stored as `strips` images, none of them over half the page."""
    document = pdfium.PdfDocument(pdf)
    picture = document[which].render(scale=2).to_pil().convert("RGB")
    reader, writer = PdfReader(io.BytesIO(pdf)), PdfWriter()
    for index, page in enumerate(reader.pages):
        if index != which:
            writer.add_page(page)
            continue
        width, height = float(page.mediabox.width), float(page.mediabox.height)
        one = io.BytesIO()
        drawn = canvas.Canvas(one, pagesize=(width, height))
        step = picture.height // strips
        for i in range(strips):
            part: Image.Image = picture.crop((0, i * step, picture.width, picture.height if i == strips - 1 else (i + 1) * step))  # fmt: skip
            tall = height * part.height / picture.height
            drawn.drawImage(ImageReader(part), 0, height - height * (i * step) / picture.height - tall, width, tall)  # fmt: skip
        drawn.save()
        writer.add_page(PdfReader(io.BytesIO(one.getvalue())).pages[0])
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def _moved(pdf: bytes, which: int, by: float = 100) -> bytes:
    """Page `which` (0-based) with its corner at (by, by) instead of (0, 0): the same page, drawn and framed there."""
    reader, writer = PdfReader(io.BytesIO(pdf)), PdfWriter()
    for index, page in enumerate(reader.pages):
        writer.add_page(page)
        if index == which:
            moved = writer.pages[index]
            width, height = float(moved.mediabox.width), float(moved.mediabox.height)
            moved.add_transformation(Transformation().translate(by, by))
            moved.mediabox = moved.cropbox = RectangleObject([by, by, by + width, by + height])
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def _sequence(pdf: bytes) -> PageSequence | None:
    result = parse_bank_statement(pdf)
    assert result.failure is None and result.statement is not None, result.failure
    return result.statement.page_sequence


# ------------------------------------------------------------------- the printed page numbers
@pytest.mark.parametrize("layout", ["L1", "L2"])
def test_h4_01_the_last_page_removed_is_seen_from_page_x_of_y(layout: str) -> None:
    pdf = _s4(layout)
    n = _count(pdf)
    assert _sequence(_pages(pdf, range(n - 1))) == PageSequence("MISSING", "1, 2, 3, 4 of 5", (4,))


def test_h4_01b_c2_whose_totals_were_on_its_last_page_is_seen_too() -> None:
    pdf = _c2()
    n = _count(pdf)
    seen = _sequence(_pages(pdf, range(n - 1)))
    assert seen is not None and seen.issue == "MISSING" and seen.pages == (n - 1,)


def test_h4_02_the_first_page_removed_is_seen() -> None:
    pdf = _s4("L2")
    assert _sequence(_pages(pdf, range(1, _count(pdf)))) == PageSequence(
        "MISSING", "2, 3, 4, 5 of 5", (1,)
    )


def test_h4_03_a_page_repeated_is_seen_and_both_copies_are_named() -> None:
    pdf = _s4("L1")
    order = [0, 1, 1, *range(2, _count(pdf))]
    assert _sequence(_pages(pdf, order)) == PageSequence(
        "DUPLICATE_PAGE", "1, 2, 2, 3, 4, 5 of 5", (2, 3)
    )


def test_h4_04_two_pages_swapped_are_seen() -> None:
    pdf = _s4("L1")
    order = [0, 2, 1, *range(3, _count(pdf))]
    assert _sequence(_pages(pdf, order)) == PageSequence(
        "OUT_OF_ORDER", "1, 3, 2, 4, 5 of 5", (2, 3)
    )


@pytest.mark.parametrize("name", ["L1", "L2", "L3", "lab", "C2"])
def test_h4_05_a_whole_statement_has_no_page_finding(name: str) -> None:
    pdf = {"lab": _lab, "C2": _c2}.get(name, lambda: _s4(name))()
    assert _sequence(pdf) is None


def test_h4_06_without_a_page_total_or_any_page_number_a_lost_last_page_cannot_be_seen() -> None:
    """Pinned limit, not a wish: "Page 1".."Page 3" of 4, or no number at all, is whole as far as the paper says.
    The next statement of the account shows it (its opening does not follow this closing)."""
    for pdf in (_s4("L3"), _lab()):
        assert _sequence(_pages(pdf, range(_count(pdf) - 1))) is None


def test_h4_07_a_refused_statement_stays_refused() -> None:
    """Swapping pages of an unprofiled layout breaks its balance in more than one place: refused as before."""
    pdf = _s4("L2")
    result = parse_bank_statement(_pages(pdf, [0, 2, 1, *range(3, _count(pdf))]))
    assert result.statement is None and result.failure is not None


@pytest.mark.parametrize(
    ("printed", "expected"),
    [
        ([], None),
        ([(1, 1, 3), (2, 2, 3), (3, 3, 3)], None),
        ([(1, 1, None), (2, 2, None)], None),
        ([(1, 1, 3), (2, 2, 3)], PageSequence("MISSING", "1, 2 of 3", (2,))),
        ([(1, 1, None), (2, 3, None)], PageSequence("MISSING", "1, 3", (1, 2))),
        ([(1, 2, None), (2, 3, None)], PageSequence("MISSING", "2, 3", (1,))),
        ([(1, 1, 2), (2, 1, 2), (3, 2, 2)], PageSequence("DUPLICATE_PAGE", "1, 1, 2 of 2", (1, 2))),
        ([(1, 2, 2), (2, 1, 2)], PageSequence("OUT_OF_ORDER", "2, 1 of 2", (1, 2))),
        (
            [(1, 1, 2), (3, 2, 2)],
            None,
        ),  # page 2 printed no number: the numbers that are printed agree
        # the same number printed twice on one page (at the top and at the bottom) is one page
        ([(1, 1, 2), (1, 1, 2), (2, 2, 2), (2, 2, 2)], None),
        (
            [(1, 1, 2), (1, 1, 2), (2, 1, 2), (2, 1, 2)],
            PageSequence("DUPLICATE_PAGE", "1, 1 of 2", (1, 2)),
        ),
        # a page that prints no number is not missing: compared with the physical pages, nothing is skipped
        ([(2, 2, 3), (3, 3, 3)], None),
        ([(1, 1, 3), (3, 3, 3)], None),
        ([(1, 1, 3), (2, 3, 3)], PageSequence("MISSING", "1, 3 of 3", (1, 2))),
    ],
)
def test_h4_08_page_numbers(
    printed: list[tuple[int, int, int | None]], expected: PageSequence | None
) -> None:
    assert page_sequence(printed) == expected


def test_h4_08c_a_last_page_that_prints_no_number_is_not_missing() -> None:
    """Page 3 of 3 prints no number: the file still has a page after the last number, so nothing is missing."""
    assert page_sequence([(1, 1, 3), (2, 2, 3)], pages=3) is None
    assert page_sequence([(1, 1, 3), (2, 2, 3)], pages=2) == PageSequence(
        "MISSING", "1, 2 of 3", (2,)
    )


def test_h4_08b_a_long_run_of_numbers_shows_the_pages_around_the_problem() -> None:
    seen = page_sequence([(i, i, 999) for i in range(1, 101)])
    assert seen == PageSequence("MISSING", "... 98, 99, 100 of 999", (100,))
    swapped = [(i, i, 30) for i in range(1, 31)]
    swapped[19], swapped[20] = (20, 21, 30), (21, 20, 30)
    assert page_sequence(swapped) == PageSequence(
        "OUT_OF_ORDER", "... 18, 19, 21, 20, 22, 23 ... of 30", (20, 21)
    )


@pytest.mark.parametrize("name", ["L1", "L2"])
def test_h4_13_the_number_printed_at_the_top_and_the_bottom_is_one_page(name: str) -> None:
    """Sathwik's review of 488: a whole statement was told "a page appears twice". A page really repeated still is."""
    pdf = _stamped(_s4(name), lambda page, pages: f"Page {page} of {pages}", top=True)
    assert _sequence(pdf) is None
    again = _sequence(_pages(pdf, [0, 1, 1, *range(2, _count(pdf))]))
    assert again is not None and (again.issue, again.pages) == ("DUPLICATE_PAGE", (2, 3))


def test_h4_13b_the_lab_statement_numbered_at_the_top_and_the_bottom_is_one_page() -> None:
    pdf = _stamped(_numbered_lab(), lambda page, pages: f"Page {page} of {pages}", top=True)
    assert _sequence(_numbered_lab()) is None
    assert _sequence(pdf) is None


@pytest.mark.parametrize("bare", ["first", "middle", "last", "more words"])
def test_h4_14_a_whole_statement_where_one_page_prints_no_number_is_not_missing_a_page(
    bare: str,
) -> None:
    pages = _count(_lab())
    at = {"first": 1, "middle": 4, "last": pages, "more words": pages}[bare]

    def line(page: int, count: int) -> str | None:
        if page != at:
            return f"Page {page} of {count}"
        return f"Page {page} of {count} End of statement" if bare == "more words" else None

    assert _sequence(_stamped(_lab(), line)) is None


@pytest.mark.parametrize("lost", ["first", "middle", "last"])
def test_h4_14b_a_page_really_missing_from_the_numbered_lab_statement_is_still_seen(
    lost: str,
) -> None:
    pdf = _numbered_lab()
    gone = {"first": 0, "middle": 4, "last": _count(pdf) - 1}[lost]
    found = _sequence(_pages(pdf, [i for i in range(_count(pdf)) if i != gone]))
    assert found is not None and found.issue == "MISSING"


@pytest.mark.parametrize("digits", [5, 4_400])
def test_h4_15_a_page_number_too_long_to_judge_never_loses_the_statement(digits: int) -> None:
    """Sathwik's review of 488: "Page 10001 of 99999" refused a statement that main reads. Such numbers are not judged."""
    from saakshya.ingestion.child.tasks import _statement_report

    start = "1" + "0" * (digits - 2)
    pdf = _stamped(_lab(), lambda page, pages: f"Page {start}{page} of {start}{pages}")
    plain = parse_bank_statement(_lab())
    result = parse_bank_statement(pdf)
    assert result.failure is None and result.statement is not None, result.failure
    assert plain.statement is not None and result.statement.rows == plain.statement.rows
    assert result.statement.page_sequence is None
    assert (
        _statement_report(result.statement).page_sequence is None
    )  # the report the child sends is built


# ------------------------------------------------------------------- pages that are pictures
@pytest.mark.parametrize("name", ["lab", "L1"])
def test_h4_09_a_statement_of_pictures_is_refused_as_pictures(name: str) -> None:
    pdf = _lab() if name == "lab" else _s4("L1")
    result = parse_bank_statement(_pictures(pdf))
    assert result.statement is None and result.failure is not None
    assert (result.failure.code, result.failure.detail) == ("E-ING-011", DETAIL_PICTURE)


def test_h4_10_one_picture_page_refuses_the_whole_statement() -> None:
    """Today it is read, and the page's rows missing look like a changed number: never say that of a picture."""
    result = parse_bank_statement(_pictures(_lab(), which=[4]))
    assert result.statement is None and result.failure is not None
    assert (result.failure.code, result.failure.detail) == ("E-ING-011", DETAIL_PICTURE)


def test_h4_11_a_page_with_text_over_a_picture_is_read() -> None:
    """A background image or a logo under the text is not a scan: the words are there and are read."""
    pdf = _s4("L1")
    text, picture = PdfReader(io.BytesIO(pdf)), PdfReader(io.BytesIO(_pictures(pdf, which=[0])))
    writer = PdfWriter()
    writer.add_page(picture.pages[0])
    writer.pages[0].merge_page(text.pages[0])  # the words drawn over the picture of the same page
    for page in text.pages[1:]:
        writer.add_page(page)
    out = io.BytesIO()
    writer.write(out)
    result = parse_bank_statement(out.getvalue())
    assert result.failure is None and result.statement is not None
    assert result.statement.balance.clean


def test_h4_12_a_blank_page_is_not_a_picture() -> None:
    pdf = _s4("L2")
    reader, writer = PdfReader(io.BytesIO(pdf)), PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    writer.add_blank_page()
    out = io.BytesIO()
    writer.write(out)
    result = parse_bank_statement(out.getvalue())
    assert result.failure is None, result.failure


def test_h4_16_a_scan_stored_as_strips_is_a_picture() -> None:
    """Sathwik's review of 488: three strips, none over half the page, together cover all of it."""
    result = parse_bank_statement(_strips(_lab(), which=_count(_lab()) - 1))
    assert result.statement is None and result.failure is not None
    assert (result.failure.code, result.failure.detail) == ("E-ING-011", DETAIL_PICTURE)


def test_h4_17_a_scan_on_a_page_whose_corner_is_not_at_zero_is_a_picture() -> None:
    pdf = _pictures(_lab(), which=[_count(_lab()) - 1])
    result = parse_bank_statement(_moved(pdf, which=_count(pdf) - 1, by=1_000))
    assert result.statement is None and result.failure is not None
    assert (result.failure.code, result.failure.detail) == ("E-ING-011", DETAIL_PICTURE)


def test_h4_17b_a_text_page_whose_corner_is_not_at_zero_is_read_as_before() -> None:
    pdf = _lab()
    moved = parse_bank_statement(_moved(pdf, which=0, by=1_000))
    plain = parse_bank_statement(pdf)
    assert moved.statement is not None and plain.statement is not None, moved.failure
    assert len(moved.statement.rows) == len(plain.statement.rows)
