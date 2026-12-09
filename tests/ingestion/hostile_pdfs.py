"""Hand-built hostile PDFs for the structure check and the child runner. All synthetic, built in code,
never committed as binaries. They are tiny on disk: a decompression bomb is a few KB that inflates to
megabytes, and it is never held in memory by the code under test."""

from __future__ import annotations

import base64
import zlib

_MIB = 1024 * 1024


def raw_pdf(objects: list[bytes]) -> bytes:
    """A PDF whose object `n` has the body `objects[n - 1]`. Object 1 must be the catalog."""
    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref_at = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode() + b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_at}\n%%EOF\n"
    ).encode()
    return bytes(out)


def stream_object(payload: bytes, filter_entry: bytes | None = b"/FlateDecode") -> bytes:
    head = b"<< /Length " + str(len(payload)).encode()
    if filter_entry is not None:
        head += b" /Filter " + filter_entry
    return head + b" >>\nstream\n" + payload + b"\nendstream"


def zeros_flate(decoded_bytes: int) -> bytes:
    """Flate data that inflates to exactly `decoded_bytes` zero bytes, built one MiB at a time."""
    compressor = zlib.compressobj(9)
    parts: list[bytes] = []
    remaining = decoded_bytes
    while remaining > 0:
        step = min(remaining, _MIB)
        parts.append(compressor.compress(bytes(step)))
        remaining -= step
    parts.append(compressor.flush())
    return b"".join(parts)


def pdf_with_stream(
    payload: bytes,
    filter_entry: bytes | None = b"/FlateDecode",
    extra_objects: tuple[bytes, ...] = (),
) -> bytes:
    """One empty page plus one extra stream object (number 5), plus `extra_objects` (6, 7, ...)."""
    return raw_pdf(
        [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 100 100] /Contents 4 0 R >>",
            stream_object(b"", filter_entry=None),
            stream_object(payload, filter_entry),
            *extra_objects,
        ]
    )


def bomb_pdf(decoded_bytes: int, *, ascii85: bool = False) -> bytes:
    """A valid PDF with one stream that inflates to `decoded_bytes` zeros."""
    data = zeros_flate(decoded_bytes)
    if ascii85:
        return pdf_with_stream(base64.a85encode(data, adobe=True), b"[/ASCII85Decode /FlateDecode]")
    return pdf_with_stream(data)


def many_objects_pdf(total_objects: int) -> bytes:
    """A valid PDF with exactly `total_objects` indirect objects (at least 4)."""
    assert total_objects >= 4
    bodies = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 100 100] >>",
    ]
    bodies += [b"<< /Type /Filler >>"] * (total_objects - 3)
    return raw_pdf(bodies)
