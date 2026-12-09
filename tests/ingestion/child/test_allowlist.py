"""T-RUN-50..: the task allow-list matches a module exactly or below a dotted prefix, never by plain
string start."""

from __future__ import annotations

import pytest

from saakshya.ingestion.child.allowlist import is_allowed

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("module", "prefixes", "expected"),
    [
        ("saakshya.ingestion", ("saakshya.ingestion",), True),  # exactly the prefix
        ("saakshya.ingestion.child.tasks", ("saakshya.ingestion",), True),  # below it
        (
            "saakshya.ingestion.child.tasks",
            ("saakshya.ingestion.",),
            True,
        ),  # a trailing dot is fine
        ("saakshya.ingestionX", ("saakshya.ingestion",), False),  # the look-alike
        ("saakshya.ingestion_evil.tasks", ("saakshya.ingestion",), False),
        ("saakshya.ingestionX.tasks", ("saakshya.ingestion.",), False),
        ("saakshya", ("saakshya.ingestion",), False),  # a parent is not below it
        ("os", ("saakshya.ingestion",), False),
        ("saakshya.ingestion.child.tasks", (), False),  # no prefixes: nothing is allowed
        ("anything", ("",), False),  # an empty prefix allows nothing
        ("anything", ("", "."), False),
        ("b.c", ("a.b", "b.c"), True),  # any prefix may match
    ],
)
def test_run_50_prefix_matching(module: str, prefixes: tuple[str, ...], expected: bool) -> None:
    assert is_allowed(module, prefixes) is expected
