"""Which task modules the child may import. Standard library only, used by both sides.

A prefix matches a module if the module IS the prefix or sits below it (`prefix.` + something). It
never matches by plain string start, so the prefix `saakshya.ingestion` does not admit
`saakshya.ingestionX`, and `saakshya.ingestion.child.tasks` does not admit `...tasksX`.
"""

from __future__ import annotations

from collections.abc import Iterable


def is_allowed(module_name: str, prefixes: Iterable[str]) -> bool:
    for prefix in prefixes:
        base = prefix.rstrip(".")
        if base and (module_name == base or module_name.startswith(base + ".")):
            return True
    return False
