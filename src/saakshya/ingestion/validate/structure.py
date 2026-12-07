"""Pathological-structure check: too many objects, or a stream that decodes to far too much.

`check_structure` is a pure function over bytes: no filesystem, no network, no clock, no logging of
content, and it never raises. It enforces the two caps of CCR-001 Addendum B (accepted by Nikhil):
`IngestLimits.max_pdf_objects` and `IngestLimits.max_decompressed_stream_bytes`. A failure is
`E-ING-005` ("pathological structure"), read from `contracts.ERROR_CATALOGUE`.

It runs inside the child process (R-ING-01), after `check_pdf_bytes` has passed, because walking the
objects parses hostile input.

What it decodes, and what it does not (a decision, Sun 6 Dec 2026):
- `FlateDecode` is decoded in 1 MiB steps and stopped the moment the cap is crossed, so a bomb never
  has to fit in memory. `ASCII85Decode` in front of it is allowed (reportlab, which our own renderer
  uses, writes `[/ASCII85Decode /FlateDecode]`); Ascii85 never makes data larger.
- Image filters (`DCTDecode`, `JPXDecode`, `CCITTFaxDecode`, `JBIG2Decode`) are not decoded here. Their
  decoded size is bounded by the child's memory cap (`parse_memory_bytes`), not by this check.
- Any other filter (`LZWDecode`, `RunLengthDecode`, `ASCIIHexDecode`, `Crypt`, an unknown name) is
  refused as `E-ING-005`, because this check cannot bound it. That is conservative: the synthetic
  layouts we render never use them. It can be relaxed with a test when a real need appears.
- A stream that is simply corrupt is not a bomb; it is skipped here and surfaces later, as an
  extraction error on the page that needs it. An object pypdf cannot read is skipped the same way.
  Known gap: this check sees the file as pypdf does; pdfium and pdfplumber parse it independently, so
  the child's memory cap and timeout, not this check, are the last line of defence.
- A structure that cannot be walked at all is refused (fail closed), also as `E-ING-005`.
"""

from __future__ import annotations

import base64
import io
import zlib
from dataclasses import dataclass

from pypdf import PdfReader
from pypdf.generic import IndirectObject, StreamObject

from saakshya.contracts import ERROR_CATALOGUE
from saakshya.ingestion.validate import _quiet_libraries  # noqa: F401  (silences pypdf logs)
from saakshya.ingestion.validate.limits import IngestLimits

PATHOLOGICAL_STRUCTURE_CODE: str = ERROR_CATALOGUE["E-ING-005"].code

DETAIL_OK = "ok"
DETAIL_TOO_MANY_OBJECTS = "file has more PDF objects than the object limit"
DETAIL_STREAM_TOO_LARGE = "a stream decodes to more than the decoded-stream limit"
DETAIL_UNSUPPORTED_FILTER = "a stream uses a filter that cannot be size-checked"
DETAIL_UNWALKABLE = "the object structure could not be walked"

_STEP_BYTES = 1024 * 1024
_FLATE = frozenset({"/FlateDecode", "/Fl"})
_ASCII85 = frozenset({"/ASCII85Decode", "/A85"})
_IMAGE_FILTERS = frozenset(
    {"/DCTDecode", "/DCT", "/JPXDecode", "/CCITTFaxDecode", "/CCF", "/JBIG2Decode"}
)


@dataclass(frozen=True, slots=True)
class StructureResult:
    ok: bool
    error_code: str | None
    detail: str
    """One of the fixed `DETAIL_*` strings; never file content."""


_OK = StructureResult(True, None, DETAIL_OK)


def _fail(detail: str) -> StructureResult:
    return StructureResult(False, PATHOLOGICAL_STRUCTURE_CODE, detail)


def _filter_names(stream: StreamObject) -> list[str]:
    if "/Filter" not in stream:
        return []
    raw = stream["/Filter"]  # indexing resolves an indirect reference to the whole value
    items = list(raw) if isinstance(raw, list) else [raw]
    # elements of an array are not resolved for us
    return [str(i.get_object() if isinstance(i, IndirectObject) else i) for i in items]


def _flate_exceeds(data: bytes, cap: int) -> bool:
    """True if inflating `data` produces more than `cap` bytes. Never holds more than one step."""
    decoder = zlib.decompressobj()
    total = 0
    pending = data
    try:
        while pending and not decoder.eof:
            piece = decoder.decompress(pending, _STEP_BYTES)
            total += len(piece)
            if total > cap:
                return True
            pending = decoder.unconsumed_tail
    except zlib.error:
        return False  # a corrupt stream is not a bomb
    return False


def _read_object(reader: PdfReader, idnum: int, gen: int) -> object | None:
    """The object, or None if pypdf cannot read it. Never logs: a message could hold file content."""
    try:
        return reader.get_object(IndirectObject(idnum, gen, reader))
    except Exception:  # one unreadable object is not a structure failure
        return None


def _stream_result(stream: StreamObject, cap: int) -> StructureResult | None:
    """None if the stream is fine, otherwise the failure."""
    names = _filter_names(stream)
    data: bytes = bytes(stream._data)  # raw, still-encoded bytes
    for name in names:
        if name in _IMAGE_FILTERS:
            return None  # bounded by the child's memory cap, see the module docstring
        if name in _ASCII85:
            try:
                data = base64.a85decode(data, adobe=True)
            except ValueError:
                return None  # corrupt, not a bomb
        elif name in _FLATE:
            return _fail(DETAIL_STREAM_TOO_LARGE) if _flate_exceeds(data, cap) else None
        else:
            return _fail(DETAIL_UNSUPPORTED_FILTER)
    return None


def check_structure(data: bytes, limits: IngestLimits) -> StructureResult:
    """Count the objects, then decode every stream within `limits.max_decompressed_stream_bytes`."""
    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        entries = [(idnum, gen) for gen, ids in reader.xref.items() for idnum in ids]
        object_count = len(entries) + len(reader.xref_objStm)
        if object_count > limits.max_pdf_objects:
            return _fail(DETAIL_TOO_MANY_OBJECTS)
        for idnum, gen in entries:
            obj = _read_object(reader, idnum, gen)
            if isinstance(obj, StreamObject):
                failure = _stream_result(obj, limits.max_decompressed_stream_bytes)
                if failure is not None:
                    return failure
    except MemoryError:
        raise  # the child reports this as E-ING-002; it must not be swallowed here
    except Exception:  # fail closed: a structure we cannot walk is not one we can size-check
        return _fail(DETAIL_UNWALKABLE)
    return _OK
