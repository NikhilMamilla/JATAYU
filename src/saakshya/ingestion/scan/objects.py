"""Read text and shape objects from every page with pypdfium2, as plain integers. Child process only.

This is the one module in `scan/` that imports a PDF library, so it must only run in the limited child
process (R-ING-01); the rules in `hidden.py` never see pdfium. Everything pdfium reports as a float is
converted at once to whole centipoints (`round(value * 100)`), because `ingestion/` allows no `float`.

The reader needs pdfium's page objects, not just text, for what the rules decide on: render mode, drawing
order, the clip path, the fill and stroke colour, and which shapes lie before or after a text object (spike
S1: pdfplumber exposes none of these; pypdfium2 does). It never executes or renders anything for a verdict.

`ScanError` carries no message. `MemoryError` is never converted: the child reports it as `E-ING-002`.
"""

from __future__ import annotations

import ctypes
import math
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import pypdfium2 as pdfium
import pypdfium2.raw as pc

from saakshya.ingestion.scan.hidden import RGBA, Box, ShapeObj, TextObj
from saakshya.ingestion.validate import _quiet_libraries  # noqa: F401  (silences parser logs)

CPT = 100  # hundredths of a point


class ScanError(Exception):
    """The file could not be opened or read for scanning. Carries no detail on purpose."""


@dataclass(frozen=True, slots=True)
class PageObjects:
    number: int
    """1-based physical page number."""
    texts: tuple[TextObj, ...]
    shapes: tuple[ShapeObj, ...]
    crop: Box


def _cpt(value: Any) -> int:
    cpt: int = round(value * CPT)
    return cpt


def _box(bounds: Any) -> Box:
    left, bottom, right, top = bounds
    return (_cpt(left), _cpt(bottom), _cpt(right), _cpt(top))


def _rgba(fn: Any, raw: Any) -> RGBA:
    values = [ctypes.c_uint() for _ in range(4)]
    fn(raw, *[ctypes.byref(v) for v in values])
    return (values[0].value, values[1].value, values[2].value, values[3].value)


def _clip_box(raw: Any) -> Box | None:
    clip = pc.FPDFPageObj_GetClipPath(raw)
    if not clip:
        return None
    xs: list[Any] = []
    ys: list[Any] = []
    for i in range(pc.FPDFClipPath_CountPaths(clip)):
        for j in range(pc.FPDFClipPath_CountPathSegments(clip, i)):
            segment = pc.FPDFClipPath_GetPathSegment(clip, i, j)
            x, y = ctypes.c_float(), ctypes.c_float()
            pc.FPDFPathSegment_GetPoint(segment, ctypes.byref(x), ctypes.byref(y))
            xs.append(x.value)
            ys.append(y.value)
    if not xs:
        return None
    return (_cpt(min(xs)), _cpt(min(ys)), _cpt(max(xs)), _cpt(max(ys)))


def _text_of(raw: Any, textpage: Any) -> str:
    size = pc.FPDFTextObj_GetText(raw, textpage.raw, None, 0)
    buffer = ctypes.create_string_buffer(size)
    pc.FPDFTextObj_GetText(
        raw, textpage.raw, ctypes.cast(buffer, ctypes.POINTER(pc.FPDF_WCHAR)), size
    )
    return buffer.raw[: max(size - 2, 0)].decode("utf-16-le", "replace")


def _objects(page: Any, textpage: Any) -> tuple[tuple[TextObj, ...], tuple[ShapeObj, ...]]:
    texts: list[TextObj] = []
    shapes: list[ShapeObj] = []
    for z, obj in enumerate(page.get_objects()):
        bbox = _box(obj.get_bounds())
        if obj.type == pc.FPDF_PAGEOBJ_TEXT:
            font_size = ctypes.c_float()
            pc.FPDFTextObj_GetFontSize(obj.raw, ctypes.byref(font_size))
            matrix = obj.get_matrix().get()  # (a, b, c, d, e, f)
            vertical_scale = math.hypot(matrix[2], matrix[3]) or 1
            texts.append(
                TextObj(
                    z=z,
                    text=_text_of(obj.raw, textpage),
                    bbox=bbox,
                    mode=pc.FPDFTextObj_GetTextRenderMode(obj.raw),
                    fill=_rgba(pc.FPDFPageObj_GetFillColor, obj.raw),
                    stroke=_rgba(pc.FPDFPageObj_GetStrokeColor, obj.raw),
                    height_cpt=_cpt(font_size.value * vertical_scale),
                    clip=_clip_box(obj.raw),
                )
            )
        elif obj.type == pc.FPDF_PAGEOBJ_PATH:
            fill_mode, stroke = ctypes.c_int(), ctypes.c_int()
            pc.FPDFPath_GetDrawMode(obj.raw, ctypes.byref(fill_mode), ctypes.byref(stroke))
            filled = fill_mode.value != pc.FPDF_FILLMODE_NONE
            shapes.append(
                ShapeObj(
                    z=z,
                    kind="path",
                    bbox=bbox,
                    fill=_rgba(pc.FPDFPageObj_GetFillColor, obj.raw) if filled else None,
                    transparent=bool(pc.FPDFPageObj_HasTransparency(obj.raw)),
                )
            )
        elif obj.type == pc.FPDF_PAGEOBJ_IMAGE:
            shapes.append(
                ShapeObj(
                    z=z,
                    kind="image",
                    bbox=bbox,
                    fill=None,
                    transparent=bool(pc.FPDFPageObj_HasTransparency(obj.raw)),
                )
            )
    return tuple(texts), tuple(shapes)


def read_pages(data: bytes, *, max_pages: int) -> Iterator[PageObjects]:
    """Yield each page's objects, closing every page and text page as soon as it is read.
    More than `max_pages` pages is refused (`ScanError`), not truncated."""
    try:
        document = pdfium.PdfDocument(data)
    except MemoryError:
        raise
    except Exception as error:
        raise ScanError from error
    try:
        if len(document) > max_pages:
            raise ScanError
        for index in range(len(document)):
            page = document[index]
            try:
                textpage = page.get_textpage()
                try:
                    texts, shapes = _objects(page, textpage)
                    crop = _box(page.get_cropbox())
                finally:
                    textpage.close()
            except MemoryError:
                raise
            except Exception as error:
                raise ScanError from error
            finally:
                page.close()
            yield PageObjects(index + 1, texts, shapes, crop)
    finally:
        document.close()
