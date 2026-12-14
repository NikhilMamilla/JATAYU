"""T-RUN-40..: the child's own code, called in-process so coverage can see it. The real child
process runs the same code in `test_runner.py`; these tests pin its details (request parsing, the
allow-list, what is and is not put in the answer)."""

from __future__ import annotations

import io
import json
import os
from dataclasses import asdict
from typing import Any

import pytest
from tests.ingestion.conftest import make_pdf
from tests.ingestion.hostile_pdfs import bomb_pdf

from saakshya.ingestion.child import worker
from saakshya.ingestion.child.results import FileCheckReport
from saakshya.ingestion.child.tasks import validate_pdf
from saakshya.ingestion.validate.limits import IngestLimits

pytestmark = pytest.mark.unit

ECHO = "tests.ingestion.child.hostile_tasks:echo_ok"
ALLOWED = ["tests.ingestion.child.hostile_tasks"]


def request(task: str, allowed: list[str], data: bytes = b"") -> bytes:
    header = json.dumps(
        {"task": task, "allowed": allowed, "params": {"limits": asdict(IngestLimits())}}
    ).encode()
    return len(header).to_bytes(8, "big") + header + data


def test_run_40_a_request_runs_the_task_and_wraps_its_result() -> None:
    answer = json.loads(worker._run(request(ECHO, ALLOWED, b"abc")))
    assert answer["status"] == "ok"
    assert answer["result"]["size"] == 3


@pytest.mark.parametrize(
    "task", ["os:system", "tests.ingestion.child.hostile_tasks", "saakshya.store.db:connect"]
)
def test_run_41_the_child_checks_the_allow_list_itself(task: str) -> None:
    with pytest.raises(ValueError, match="not allowed"):
        worker._run(request(task, ALLOWED))


def test_run_42_main_sets_the_cap_first_and_answers_on_the_duplicated_stdout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []
    read_end, write_end = os.pipe()

    monkeypatch.setattr(
        worker.resource, "setrlimit", lambda which, limits: calls.append(f"setrlimit {limits}")
    )
    monkeypatch.setattr(worker.os, "dup", lambda fd: write_end)
    monkeypatch.setattr(worker.os, "dup2", lambda a, b: calls.append(f"dup2 {a} {b}"))
    monkeypatch.setattr(worker.os, "close", lambda fd: calls.append("close"))
    monkeypatch.setattr(
        worker.sys, "stdin", type("S", (), {"buffer": io.BytesIO(request(ECHO, ALLOWED))})()
    )

    assert worker.main(["worker", "123456789"]) == 0
    assert calls[0] == "setrlimit (123456789, 123456789)"  # before anything else
    assert calls[1] == "dup2 2 1"
    assert json.loads(os.read(read_end, 65536))["status"] == "ok"
    monkeypatch.undo()
    os.close(read_end)
    os.close(write_end)


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (MemoryError(), {"status": "memory"}),
        (ValueError("SYNTHETIC SECRET TEXT"), {"status": "error"}),
    ],
)
def test_run_43_failures_become_a_status_with_no_message(
    monkeypatch: pytest.MonkeyPatch, error: Exception, expected: dict[str, str]
) -> None:
    read_end, write_end = os.pipe()

    def boom(_raw: bytes) -> bytes:
        raise error

    monkeypatch.setattr(worker.resource, "setrlimit", lambda *_: None)
    monkeypatch.setattr(worker.os, "dup", lambda fd: write_end)
    monkeypatch.setattr(worker.os, "dup2", lambda a, b: None)
    monkeypatch.setattr(worker.os, "close", lambda fd: None)
    monkeypatch.setattr(worker, "_run", boom)
    monkeypatch.setattr(worker.sys, "stdin", type("S", (), {"buffer": io.BytesIO(b"")})())

    assert worker.main(["worker", "1"]) == 0
    raw = os.read(read_end, 65536)
    assert json.loads(raw) == expected
    assert b"SECRET" not in raw
    monkeypatch.undo()
    os.close(read_end)
    os.close(write_end)


def test_run_44_write_all_handles_partial_writes(monkeypatch: pytest.MonkeyPatch) -> None:
    written: list[bytes] = []

    def short_write(fd: int, data: Any) -> int:
        chunk = bytes(data[:3])
        written.append(chunk)
        return len(chunk)

    monkeypatch.setattr(worker.os, "write", short_write)
    worker._write_all(1, b"0123456789")
    assert b"".join(written) == b"0123456789" and len(written) == 4


def test_run_45_validate_pdf_reports_a_good_file() -> None:
    report = FileCheckReport.model_validate_json(
        validate_pdf(make_pdf(pages=2), {"limits": asdict(IngestLimits())})
    )
    assert (report.ok, report.outcome, report.page_count) == (True, "OK", 2)


def test_run_46_validate_pdf_reports_a_bomb_as_pathological_structure() -> None:
    limits = IngestLimits(max_decompressed_stream_bytes=1024 * 1024)
    report = FileCheckReport.model_validate_json(
        validate_pdf(bomb_pdf(2 * 1024 * 1024), {"limits": asdict(limits)})
    )
    assert (report.ok, report.outcome, report.error_code) == (
        False,
        "PATHOLOGICAL_STRUCTURE",
        "E-ING-005",
    )
    assert report.page_count == 1  # the page tree was readable; the structure was the problem


def test_run_47_validate_pdf_reports_a_file_check_failure() -> None:
    report = FileCheckReport.model_validate_json(
        validate_pdf(b"", {"limits": asdict(IngestLimits())})
    )
    assert (report.ok, report.outcome, report.error_code) == (False, "EMPTY", "E-UPL-007")


@pytest.mark.parametrize(
    "task",
    [
        "tests.ingestion.child.hostile_tasksX:echo_ok",
        "tests.ingestion.child.hostile_tasks_evil:echo_ok",
        "tests.ingestion.child:echo_ok",
    ],
)
def test_run_48_the_child_refuses_a_look_alike_module_even_if_the_parent_did_not(task: str) -> None:
    with pytest.raises(ValueError, match="not allowed"):
        worker._run(request(task, ALLOWED))
