"""T-ASC-01..: ingestion reads ASCII digits only (hardening, Tue 15 Dec 2026).

In Python and in pydantic's regex engine `\\d` matches every Unicode decimal digit (full-width, Devanagari,
Arabic-Indic, and more), and `int()` accepts them. A pattern that must mean 0 to 9 says `[0-9]`. This file pins
the places where non-ASCII digits could have been read, and fails the build if a `\\d` is written again in
ingestion source. (Amounts and dates were already guarded by an `isascii()` check before their patterns; the
patterns now say `[0-9]` as well, so the guard is not the only line of defence.)"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from saakshya.ingestion.child.results import StatementReport
from saakshya.ingestion.parsers.bank.profile import GENERIC
from saakshya.ingestion.scan import structure_signals

pytestmark = pytest.mark.unit

SRC = Path(__file__).resolve().parents[2] / "src" / "saakshya" / "ingestion"


def _digits(zero: int) -> str:
    """Decimal digits 1 to 4 from the Unicode block whose zero is `zero` (built with chr, never typed)."""
    return "".join(chr(zero + d) for d in (1, 2, 3, 4))


NON_ASCII_DIGITS = [
    _digits(0xFF10),  # full-width
    _digits(0x0966),  # Devanagari
    _digits(0x0660),  # Arabic-Indic
    chr(0x00B2) * 4,  # superscript two (str.isdigit() is True for it)
]


def statement(account_masked: str | None) -> dict[str, object]:
    return {
        "profile_id": "GENERIC",
        "page_count": 1,
        "account_masked": account_masked,
        "period_start": None,
        "period_end": None,
        "opening_paise": None,
        "stated_opening_paise": None,
        "stated_debits_paise": None,
        "stated_credits_paise": None,
        "stated_closing_paise": None,
        "rows": (),
        "issues": (),
        "breaks": (),
        "info_rows": 0,
        "ignored_lines": 0,
    }


def test_asc_01_an_ascii_masked_account_is_accepted() -> None:
    assert (
        StatementReport.model_validate(statement("XXXXXXXX1234")).account_masked == "XXXXXXXX1234"
    )
    assert StatementReport.model_validate(statement(None)).account_masked is None


@pytest.mark.parametrize("digits", NON_ASCII_DIGITS)
def test_asc_02_a_masked_account_with_non_ascii_digits_is_refused(digits: str) -> None:
    with pytest.raises(ValidationError):
        StatementReport.model_validate(statement("XXXXXXXX" + digits))


@pytest.mark.parametrize("digits", NON_ASCII_DIGITS)
def test_asc_03_a_pdf_metadata_date_in_non_ascii_digits_is_not_a_date(digits: str) -> None:
    assert structure_signals._PDF_DATE.match("D:2026" + digits) is None
    assert (
        structure_signals._PDF_DATE.match("D:20261201120000") is not None
    )  # the ASCII form still reads


@pytest.mark.parametrize("digits", NON_ASCII_DIGITS)
def test_asc_04_a_footer_with_non_ascii_page_digits_is_not_a_footer(digits: str) -> None:
    footer = re.compile(GENERIC.footer_pattern, re.IGNORECASE)
    assert footer.match("page " + digits) is None
    assert footer.match("page 2 of 9") is not None


def _docstring_nodes(tree: ast.AST) -> set[int]:
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            first = node.body[0] if node.body else None
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                ids.add(id(first.value))
    return ids


def test_asc_05_no_pattern_in_ingestion_source_uses_backslash_d() -> None:
    offenders: list[str] = []
    for path in sorted(SRC.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        docs = _docstring_nodes(tree)
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and id(node) not in docs
                and re.search(r"\\d", node.value)
            ):
                offenders.append(f"{path.relative_to(SRC)}:{node.lineno}")
    assert offenders == [], f"use [0-9], not \\d: {offenders}"
