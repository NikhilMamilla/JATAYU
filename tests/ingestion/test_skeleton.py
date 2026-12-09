"""The ingestion skeleton is honest: every package says who owns it and where its status lives."""

from __future__ import annotations

import importlib

import pytest

pytestmark = pytest.mark.unit

PACKAGES = [
    "saakshya.ingestion",
    "saakshya.ingestion.upload",
    "saakshya.ingestion.validate",
    "saakshya.ingestion.child",
    "saakshya.ingestion.classify",
    "saakshya.ingestion.parsers",
    "saakshya.ingestion.parsers.bank",
    "saakshya.ingestion.parsers.gst",
    "saakshya.ingestion.parsers.itr",
    "saakshya.ingestion.parsers.financials",
    "saakshya.ingestion.parsers.kyc",
    "saakshya.ingestion.parsers.bureau",
    "saakshya.ingestion.ocr",
    "saakshya.ingestion.scan",
    "saakshya.ingestion.normalize",
    "saakshya.ingestion.evidence_builder",
    "saakshya.agents.intake",
]

SHA = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"  # SHA-256 of b"abc"


@pytest.mark.parametrize("name", PACKAGES)
def test_every_package_has_an_honest_docstring(name: str) -> None:
    doc = importlib.import_module(name).__doc__ or ""
    assert "Owner: Hansika" in doc
    assert "Layer: L" in doc
    assert "Allowed imports:" in doc
    assert "STATUS: see docs/architecture/ingestion/STATUS.md." in doc
