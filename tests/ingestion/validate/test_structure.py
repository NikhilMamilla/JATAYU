"""T-STR-01..: the pathological-structure check (CCR-001 Addendum B caps, enforced). The codes are
written out as literals, not read from the catalogue, so a wrong entry fails the test."""

from __future__ import annotations

from typing import Any

import pytest
from pypdf import PdfReader
from tests.ingestion.conftest import make_pdf
from tests.ingestion.hostile_pdfs import (
    bomb_pdf,
    many_objects_pdf,
    pdf_with_stream,
    zeros_flate,
)

from saakshya.ingestion.validate import structure
from saakshya.ingestion.validate.limits import IngestLimits
from saakshya.ingestion.validate.structure import check_structure

pytestmark = pytest.mark.unit

MIB = 1024 * 1024
SMALL = IngestLimits(max_decompressed_stream_bytes=2 * MIB, max_pdf_objects=50)


def test_str_01_a_normal_pdf_passes_under_the_default_limits() -> None:
    # reportlab writes [/ASCII85Decode /FlateDecode], the chain our own renderer will use
    result = check_structure(make_pdf(pages=3), IngestLimits())
    assert result.ok is True
    assert result.error_code is None
    assert result.detail == "ok"


def test_str_02_a_bomb_over_the_stream_cap_is_refused() -> None:
    result = check_structure(bomb_pdf(2 * MIB + 1), SMALL)
    assert result.ok is False
    assert result.error_code == "E-ING-005"
    assert result.detail == structure.DETAIL_STREAM_TOO_LARGE


def test_str_03_a_stream_of_exactly_the_cap_passes() -> None:
    assert check_structure(bomb_pdf(2 * MIB), SMALL).ok is True


def test_str_04_a_bomb_behind_ascii85_is_refused_too() -> None:
    result = check_structure(bomb_pdf(2 * MIB + 1, ascii85=True), SMALL)
    assert (result.ok, result.error_code) == (False, "E-ING-005")


def test_str_05_the_default_cap_is_128_mib() -> None:
    assert IngestLimits().max_decompressed_stream_bytes == 128 * MIB
    assert check_structure(bomb_pdf(128 * MIB), IngestLimits()).ok is True
    assert check_structure(bomb_pdf(128 * MIB + 1), IngestLimits()).ok is False


@pytest.mark.parametrize(
    ("total", "ok"),
    [(50, True), (51, False)],
)
def test_str_06_object_count_boundary(total: int, ok: bool) -> None:
    result = check_structure(many_objects_pdf(total), SMALL)
    assert result.ok is ok
    if not ok:
        assert result.error_code == "E-ING-005"
        assert result.detail == structure.DETAIL_TOO_MANY_OBJECTS


@pytest.mark.parametrize("name", [b"/LZWDecode", b"/RunLengthDecode", b"/ASCIIHexDecode", b"/Nope"])
def test_str_07_a_filter_that_cannot_be_size_checked_is_refused(name: bytes) -> None:
    result = check_structure(pdf_with_stream(b"junk", name), SMALL)
    assert (result.ok, result.error_code) == (False, "E-ING-005")
    assert result.detail == structure.DETAIL_UNSUPPORTED_FILTER


def test_str_08_image_filters_are_left_to_the_memory_cap() -> None:
    assert check_structure(pdf_with_stream(b"\xff\xd8junk", b"/DCTDecode"), SMALL).ok is True


def test_str_09_corrupt_streams_are_not_bombs() -> None:
    assert check_structure(pdf_with_stream(b"this is not zlib"), SMALL).ok is True
    assert check_structure(pdf_with_stream(zeros_flate(4096)[:-6]), SMALL).ok is True  # truncated
    assert (
        check_structure(
            pdf_with_stream(b"!!!not ascii85!!!~>", b"[/ASCII85Decode /FlateDecode]"), SMALL
        ).ok
        is True
    )


def test_str_10_a_stream_without_a_filter_is_fine() -> None:
    assert check_structure(pdf_with_stream(b"plain", filter_entry=None), SMALL).ok is True


def test_str_11_filters_given_as_indirect_references_are_resolved() -> None:
    # object 5 is the stream; object 6 is the name /FlateDecode; the filter array points at 6
    data = pdf_with_stream(zeros_flate(2 * MIB + 1), b"[6 0 R]", extra_objects=(b"/FlateDecode",))
    assert check_structure(data, SMALL).ok is False


def test_str_12_a_structure_that_cannot_be_walked_fails_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def boom(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("xref exploded")

    monkeypatch.setattr(structure, "PdfReader", boom)
    result = check_structure(make_pdf(), IngestLimits())
    assert (result.ok, result.error_code) == (False, "E-ING-005")
    assert result.detail == structure.DETAIL_UNWALKABLE


def test_str_13_an_unreadable_object_is_skipped_not_fatal(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(self: PdfReader, *_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("bad object")

    monkeypatch.setattr(PdfReader, "get_object", boom)
    assert check_structure(make_pdf(), IngestLimits()).ok is True


def test_str_14_memory_error_is_never_swallowed(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_args: Any, **_kwargs: Any) -> None:
        raise MemoryError

    monkeypatch.setattr(structure, "PdfReader", boom)
    with pytest.raises(MemoryError):
        check_structure(make_pdf(), IngestLimits())


def test_str_15_details_are_fixed_strings_never_file_content() -> None:
    details = {
        structure.DETAIL_OK,
        structure.DETAIL_TOO_MANY_OBJECTS,
        structure.DETAIL_STREAM_TOO_LARGE,
        structure.DETAIL_UNSUPPORTED_FILTER,
        structure.DETAIL_UNWALKABLE,
    }
    seen = {
        check_structure(bomb_pdf(2 * MIB + 1), SMALL).detail,
        check_structure(many_objects_pdf(51), SMALL).detail,
        check_structure(pdf_with_stream(b"x", b"/LZWDecode"), SMALL).detail,
        check_structure(make_pdf(), SMALL).detail,
    }
    assert seen <= details


def test_str_16_the_bomb_is_never_held_in_memory() -> None:
    # A 600 MiB bomb against a 1 MiB cap is refused after about 1 MiB of output, not after 600 MiB.
    # (The step size is 1 MiB; the real proof of memory is the child test with its 2 GiB cap.)
    data = bomb_pdf(600 * MIB)
    assert len(data) < 2 * MIB  # tiny on disk
    assert check_structure(data, IngestLimits(max_decompressed_stream_bytes=MIB)).ok is False
