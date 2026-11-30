"""Architecture rule FC-1: no `float` in contracts/ or kernel/ (money is integer paise, ratios are Decimal)."""

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[2] / "src" / "saakshya"
GUARDED = [ROOT / "contracts", ROOT / "kernel"]


def _violations(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == "float":
            found.append(f"{path}:{node.lineno}: name 'float'")
        elif isinstance(node, ast.Constant) and isinstance(node.value, float):
            found.append(f"{path}:{node.lineno}: float literal {node.value!r}")
    return found


def test_no_float_in_guarded_packages() -> None:
    problems: list[str] = []
    for base in GUARDED:
        for file in base.rglob("*.py"):
            problems.extend(_violations(file))
    assert not problems, "\n".join(problems)


def test_detector_catches_float(tmp_path: Path) -> None:
    sample = tmp_path / "bad.py"
    sample.write_text("x: float = 1.5\n", encoding="utf-8")
    assert len(_violations(sample)) == 2
