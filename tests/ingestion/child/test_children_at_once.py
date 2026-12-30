"""T-RUN-30: forty people who open a page at once must not start forty children: each takes about 105 MB."""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from saakshya.ingestion.child import parent
from saakshya.ingestion.child.results import FileCheckReport
from saakshya.ingestion.validate.limits import IngestLimits

pytestmark = pytest.mark.unit


def test_run_30_only_a_few_children_run_at_the_same_time(monkeypatch: pytest.MonkeyPatch) -> None:
    guard, running, most = threading.Lock(), 0, 0

    def exchange(*_: object) -> tuple[None, str]:
        nonlocal running, most
        with guard:
            running += 1
            most = max(most, running)
        time.sleep(0.02)
        with guard:
            running -= 1
        return None, "timeout"

    child = SimpleNamespace(stdin=None, stdout=None)
    monkeypatch.setattr(parent.subprocess, "Popen", lambda *_, **__: child)
    monkeypatch.setattr(parent, "_exchange", exchange)
    monkeypatch.setattr(parent, "_kill", lambda _: None)

    def draw(_: int) -> str | None:
        task = "saakshya.ingestion.child.tasks:validate_pdf"
        return parent.run_in_child(
            task, b"x", limits=IngestLimits(), result_model=FileCheckReport
        ).error_code

    with ThreadPoolExecutor(40) as people:
        codes = list(people.map(draw, range(40)))
    assert codes == ["E-ING-001"] * 40  # everybody gets an answer, so every slot is given back
    assert 1 < most <= parent.MAX_CHILDREN == 6
