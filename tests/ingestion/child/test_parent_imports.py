"""T-RUN-20..: the parent process never imports a PDF library (R-ING-01). Checked in a fresh
interpreter, because pytest itself has already imported pypdf by the time this test runs."""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

pytestmark = pytest.mark.unit

PDF_LIBRARIES = ("pypdf", "pdfplumber", "pdfminer", "pypdfium2", "PIL", "pytesseract", "reportlab")


def _fresh(code: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}
    return subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
        check=False,
    )


def _loaded(statement: str) -> list[str]:
    code = (
        "import sys, json\n"
        f"{statement}\n"
        f"print(json.dumps([n for n in {PDF_LIBRARIES!r} if n in sys.modules]))\n"
    )
    result = _fresh(code)
    assert result.returncode == 0, result.stderr
    import json

    loaded: list[str] = json.loads(result.stdout.strip().splitlines()[-1])
    return loaded


def test_run_20_the_parent_modules_import_no_pdf_library() -> None:
    assert _loaded("import saakshya.ingestion.child.parent, saakshya.ingestion.child.results") == []


def test_run_21_importing_limits_and_hashing_from_validate_imports_none_either() -> None:
    assert (
        _loaded("from saakshya.ingestion.validate import IngestLimits, sha256_hex, doc_short") == []
    )


def test_run_22_the_lazy_names_do_load_the_library_when_they_are_used() -> None:
    # The negative control: if this printed [], the checks above would prove nothing.
    assert "pypdf" in _loaded("from saakshya.ingestion.validate import check_pdf_bytes")


def test_run_23_the_child_side_modules_do_import_them() -> None:
    assert "pypdf" in _loaded("import saakshya.ingestion.child.tasks")


def test_run_24_the_service_and_the_conversion_import_no_pdf_library() -> None:
    assert _loaded("import saakshya.ingestion.service, saakshya.ingestion.bank_evidence") == []
