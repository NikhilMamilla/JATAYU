"""T-VAL-14 (no float anywhere in ingestion) and T-VAL-15 (no document content in logs)."""

from __future__ import annotations

import ast
import logging
from pathlib import Path

import pytest
from tests.ingestion.conftest import make_pdf

from saakshya.ingestion.validate import (
    IngestLimits,
    check_pdf_bytes,
    decrypt_in_memory,
    sanitize_display_name,
    sha256_hex,
    verify_chunk,
)

pytestmark = pytest.mark.unit

INGESTION_SRC = Path(__file__).resolve().parents[3] / "src" / "saakshya" / "ingestion"


def _float_uses(tree: ast.AST) -> list[int]:
    lines: list[int] = []
    for node in ast.walk(tree):
        if (
            (isinstance(node, ast.Name) and node.id == "float")
            or (isinstance(node, ast.Constant) and isinstance(node.value, float))
            or (isinstance(node, ast.Constant) and node.value == "float")
        ):
            lines.append(node.lineno)
    return lines


def test_val_14_no_float_anywhere_in_ingestion() -> None:
    files = sorted(INGESTION_SRC.rglob("*.py"))
    assert files, "ingestion sources not found"
    offenders = {
        str(path.relative_to(INGESTION_SRC)): found
        for path in files
        if (found := _float_uses(ast.parse(path.read_text(encoding="utf-8"))))
    }
    assert offenders == {}


def test_val_14_detector_catches_floats() -> None:
    # Guard against a detector that silently finds nothing.
    sample = "x: float = 1.5\ny = float('2')\nz: 'float'\n"
    assert sorted(_float_uses(ast.parse(sample))) == [1, 1, 2, 3]


MARKER = "ZQXJ-SYNTHETIC-MARKER-4471"
PASSWORD = "Synthetic-Pw-Marker-8812"


def test_val_15_no_content_in_logs(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    plain = make_pdf(pages=2, text=MARKER, compress=False)
    assert MARKER.encode() in plain  # uncompressed, so the marker is literally in the bytes
    encrypted = make_pdf(pages=1, text=MARKER, encrypt_password=PASSWORD)
    limits = IngestLimits()
    inputs = [
        plain,
        encrypted,
        plain[: len(plain) // 2],
        plain.replace(b"%%EOF", b""),
        b"%PDF-1.7\n" + MARKER.encode() + b"\n%%EOF",
        MARKER.encode(),
    ]
    for data in inputs:
        check_pdf_bytes(data, limits)
        decrypt_in_memory(data, PASSWORD)
        verify_chunk(data, sha256_hex(data))
    check_pdf_bytes(plain, IngestLimits(max_pages=1))
    sanitize_display_name(MARKER + ".pdf")

    text = caplog.text
    assert MARKER not in text
    assert PASSWORD not in text
    for record in caplog.records:
        message = record.getMessage()
        assert MARKER not in message
        assert PASSWORD not in message
        # no raw bytes: a bytes repr in a log line starts with b' or b"
        assert "b'%PDF" not in message
        assert 'b"%PDF' not in message
