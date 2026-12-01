"""Determinism guard for kernel/finance and kernel/recon (T-GUARD-xx).

The kernel has no clock and no randomness (architecture 5.1), and pandas is a practical no-go
(no type stubs under strict mypy). This test fails if any of those appear in Sathwik's kernel
packages. A repo-wide version is requested from Nikhil (REQUESTS_TO_NIKHIL.md item 2).
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[2] / "src" / "saakshya" / "kernel"
GUARDED = [ROOT / "finance", ROOT / "recon"]
FORBIDDEN_MODULES = {"random", "secrets", "time", "pandas", "numpy"}
FORBIDDEN_CALLS = {"now", "utcnow", "today"}


def _violations(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: list[str] = []
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names = [node.module]
        for name in names:
            if name.split(".")[0] in FORBIDDEN_MODULES:
                found.append(f"{path}:{node.lineno}: import {name}")
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in FORBIDDEN_CALLS
        ):
            found.append(f"{path}:{node.lineno}: call .{node.func.attr}()")
    return found


def test_t_guard_01_kernel_finance_and_recon_are_deterministic() -> None:
    problems: list[str] = []
    for base in GUARDED:
        for file in sorted(base.rglob("*.py")):
            problems.extend(_violations(file))
    assert not problems, "\n".join(problems)


@pytest.mark.parametrize(
    "source",
    [
        "import random\n",
        "import time as t\n",
        "from time import monotonic\n",
        "import pandas as pd\n",
        "from datetime import datetime\nx = datetime.now()\n",
        "import datetime\nx = datetime.date.today()\n",
    ],
)
def test_t_guard_02_detector_catches_each_forbidden_pattern(tmp_path: Path, source: str) -> None:
    sample = tmp_path / "bad.py"
    sample.write_text(source, encoding="utf-8")
    assert _violations(sample)


def test_t_guard_03_detector_allows_pure_code(tmp_path: Path) -> None:
    sample = tmp_path / "ok.py"
    sample.write_text(
        "from datetime import date\nfrom decimal import Decimal\nx = date(2026, 4, 1)\n",
        encoding="utf-8",
    )
    assert _violations(sample) == []
