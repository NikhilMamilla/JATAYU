"""No `float` anywhere in the synthetic generator, scenarios, labels or their tests (W1-08
acceptance criterion; same AST technique as tests/contracts/test_no_float.py)."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[2]
GUARDED = [ROOT / "synthetic", ROOT / "tests" / "synthetic"]
_SELF = Path(__file__).resolve()


def _violations(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == "float":
            found.append(f"{path}:{node.lineno}: name 'float'")
        elif isinstance(node, ast.Constant) and isinstance(node.value, float):
            found.append(f"{path}:{node.lineno}: float literal {node.value!r}")
    return found


def test_no_float_in_synthetic_and_its_tests() -> None:
    problems: list[str] = []
    for base in GUARDED:
        for file in base.rglob("*.py"):
            if file.resolve() == _SELF:
                continue  # this scanner's own `isinstance(..., float)` check, not a violation
            problems.extend(_violations(file))
    assert not problems, "\n".join(problems)
