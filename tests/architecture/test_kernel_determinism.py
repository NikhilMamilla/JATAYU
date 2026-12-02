"""Static determinism guard: `kernel/` must contain no source of non-determinism or I/O.

Forbidden, by AST inspection of every `.py` file under `src/saakshya/kernel/`:
- importing `random`, `time`, `uuid`, `secrets`, `socket`, `requests`, `httpx`
- calling `datetime.now()` / `.utcnow()` / `.today()`
- reading `os.environ` or calling `os.getenv(...)`
- calling `open(...)` or any `*.read_*`/`*.write_*` method (e.g. `Path.read_text`)
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

_KERNEL_ROOT = Path(__file__).resolve().parents[2] / "src" / "saakshya" / "kernel"
_FORBIDDEN_MODULES = {"random", "time", "uuid", "secrets", "socket", "requests", "httpx"}
_FORBIDDEN_DATETIME_ATTRS = {"now", "utcnow", "today"}


def _kernel_files() -> list[Path]:
    return sorted(_KERNEL_ROOT.rglob("*.py"))


def _attribute_chain_names(node: ast.expr) -> set[str]:
    """Collect every `Name` id reachable along a chain of attribute accesses."""
    names: set[str] = set()
    current = node
    while isinstance(current, ast.Attribute):
        current = current.value
    if isinstance(current, ast.Name):
        names.add(current.id)
    return names


def _violations(tree: ast.AST) -> list[str]:
    problems: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in _FORBIDDEN_MODULES:
                    problems.append(f"line {node.lineno}: import of forbidden module {root!r}")
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root in _FORBIDDEN_MODULES:
                problems.append(f"line {node.lineno}: import from forbidden module {root!r}")
        elif isinstance(node, ast.Attribute):
            if node.attr == "environ" and "os" in _attribute_chain_names(node):
                problems.append(f"line {node.lineno}: access to os.environ")
        elif isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id == "open":
                problems.append(f"line {node.lineno}: call to open(...)")
            elif isinstance(func, ast.Attribute):
                if func.attr == "getenv" and "os" in _attribute_chain_names(func):
                    problems.append(f"line {node.lineno}: call to os.getenv(...)")
                elif (
                    func.attr in _FORBIDDEN_DATETIME_ATTRS
                    and "datetime" in _attribute_chain_names(func)
                ):
                    problems.append(f"line {node.lineno}: call to datetime.{func.attr}(...)")
                elif func.attr.startswith("read_") or func.attr.startswith("write_"):
                    problems.append(f"line {node.lineno}: call to *.{func.attr}(...)")
    return problems


@pytest.mark.parametrize("path", _kernel_files(), ids=lambda p: str(p.relative_to(_KERNEL_ROOT)))
def test_kernel_file_has_no_nondeterminism_or_io(path: Path) -> None:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    violations = _violations(tree)
    assert not violations, f"{path.relative_to(_KERNEL_ROOT)}: {violations}"
