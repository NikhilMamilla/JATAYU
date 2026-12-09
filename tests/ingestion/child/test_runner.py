"""T-RUN-01..: the child-process runner (R-ING-01), with real child processes and hostile inputs.

The limits are proved here, not assumed: the memory cap is shown biting a Python allocation and a real
pdfium render inside the dev container, the timeout is shown killing a busy loop, and every other way
a child can go wrong is shown to become a code, never a hang and never a raise. Codes are literals."""

from __future__ import annotations

import logging
import os
import time
from collections.abc import Iterator
from dataclasses import asdict

import pytest
from pydantic import BaseModel, ConfigDict
from tests.ingestion.conftest import make_pdf, synthetic_key
from tests.ingestion.hostile_pdfs import bomb_pdf

from saakshya.ingestion.child import parent
from saakshya.ingestion.child.parent import ChildOutcome, run_in_child
from saakshya.ingestion.child.results import FileCheckReport
from saakshya.ingestion.validate.file_checks import check_pdf_bytes
from saakshya.ingestion.validate.limits import IngestLimits

pytestmark = pytest.mark.unit

MIB = 1024 * 1024
HOSTILE = "tests.ingestion.child.hostile_tasks"
PREFIXES = (HOSTILE,)
FAST = IngestLimits(parse_timeout_s=2)
# Used by every test that is NOT about the clock. Child start-up on a loaded machine can take longer than 2 s; with
# FAST the test then got E-ING-001 (timeout) instead of the code it checks (seen on integration 2065a72, one random
# parametrisation of test_run_09 failed, a different one on the rerun). Only test_run_04 needs the 2 s limit.
GENEROUS = IngestLimits(parse_timeout_s=30)


class Loose(BaseModel):
    model_config = ConfigDict(extra="allow")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    ok: bool


class EnvReport(BaseModel):
    env: list[str]
    path: str
    cwd: str


class LimitReport(BaseModel):
    cap: int
    pdf_libraries_loaded: list[str]


def hostile[M: BaseModel](
    name: str,
    model: type[M],
    *,
    data: bytes = b"",
    limits: IngestLimits = GENEROUS,
    **kwargs: int,
) -> ChildOutcome[M]:
    return run_in_child(
        f"{HOSTILE}:{name}",
        data,
        limits=limits,
        result_model=model,
        allowed_prefixes=PREFIXES,
        **kwargs,
    )


def child_processes_of_this_test() -> list[int]:
    """Pids of live worker children of this process, and of ANY zombie child, read from /proc."""
    found: list[int] = []
    me = os.getpid()
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            with open(f"/proc/{entry}/stat", encoding="utf-8") as stat:
                fields = stat.read().rsplit(")", 1)[1].split()
            with open(f"/proc/{entry}/cmdline", "rb") as cmd:
                cmdline = cmd.read()
        except OSError:
            continue
        is_ours = fields[1] == str(me)
        if is_ours and (fields[0] == "Z" or b"ingestion.child.worker" in cmdline):
            found.append(int(entry))
    return found


def reap_orphans() -> None:
    """Collect zombies re-parented to this process. Only needed when this process is PID 1 (the dev
    container has no init), where the runner's dead grandchildren end up; in production the worker
    container should run with an init process (compose `init: true`, request R-HK-04)."""
    while True:
        try:
            pid, _status = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            return
        if pid == 0:
            return


PARAM_VALUE = synthetic_key("runner-param")


def processes_with_argument(marker: bytes) -> list[int]:
    """Pids of any live process whose command line contains `marker`."""
    found: list[int] = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            with open(f"/proc/{entry}/stat", encoding="utf-8") as stat:
                state = stat.read().rsplit(")", 1)[1].split()[0]
            with open(f"/proc/{entry}/cmdline", "rb") as cmd:
                cmdline = cmd.read()
        except OSError:
            continue
        if state != "Z" and marker in cmdline:
            found.append(int(entry))
    return found


@pytest.fixture(autouse=True)
def no_child_is_left_behind() -> Iterator[None]:
    yield
    assert child_processes_of_this_test() == []


# ---- the happy path, through the real validation task ------------------------------------------


def test_run_01_a_good_pdf_is_validated_in_a_child() -> None:
    data = make_pdf(pages=2)
    outcome = run_in_child(
        "saakshya.ingestion.child.tasks:validate_pdf",
        data,
        limits=IngestLimits(),
        result_model=FileCheckReport,
    )
    direct = check_pdf_bytes(data, IngestLimits())
    assert outcome.ok and outcome.error_code is None and outcome.result is not None
    report = outcome.result
    assert (report.ok, report.outcome, report.page_count) == (True, "OK", 2)
    assert (report.sha256, report.size_bytes) == (direct.sha256, direct.size_bytes)


@pytest.mark.parametrize(
    ("data", "outcome_name", "code"),
    [
        (b"", "EMPTY", "E-UPL-007"),
        (b"not a pdf at all", "NOT_PDF", "E-UPL-002"),
        (make_pdf()[: len(make_pdf()) // 2], "TRUNCATED_OR_CORRUPT", "E-UPL-004"),
    ],
)
def test_run_02_file_check_failures_come_back_as_results_not_child_errors(
    data: bytes, outcome_name: str, code: str
) -> None:
    outcome = run_in_child(
        "saakshya.ingestion.child.tasks:validate_pdf",
        data,
        limits=IngestLimits(),
        result_model=FileCheckReport,
    )
    assert outcome.result is not None
    assert (outcome.result.ok, outcome.result.outcome, outcome.result.error_code) == (
        False,
        outcome_name,
        code,
    )


def test_run_03_a_decompression_bomb_is_refused_as_e_ing_005() -> None:
    # 200 MiB of zeros in a few hundred KB, against the default 128 MiB stream cap, under the real
    # 2 GiB memory cap: the bounded decoder never needs the memory.
    data = bomb_pdf(200 * MIB)
    assert len(data) < 1 * MIB
    outcome = run_in_child(
        "saakshya.ingestion.child.tasks:validate_pdf",
        data,
        limits=IngestLimits(),
        result_model=FileCheckReport,
    )
    assert outcome.result is not None
    assert outcome.result.outcome == "PATHOLOGICAL_STRUCTURE"
    assert outcome.result.error_code == "E-ING-005"
    assert outcome.result.ok is False


# ---- the limits bind -------------------------------------------------------------------------


def test_run_04_the_time_limit_kills_a_busy_loop_as_e_ing_001() -> None:
    started = time.monotonic()
    outcome = hostile("loop_forever", Loose, limits=FAST)
    elapsed = time.monotonic() - started
    assert (outcome.result, outcome.error_code) == (None, "E-ING-001")
    assert 1.5 <= elapsed < 8  # the 2 s limit, plus start-up and the kill


def test_run_05_a_child_that_never_reads_a_large_input_cannot_hang_the_parent() -> None:
    started = time.monotonic()
    outcome = hostile(
        "loop_forever", Loose, data=bytes(30 * MIB), limits=IngestLimits(parse_timeout_s=3)
    )
    assert outcome.error_code == "E-ING-001"
    assert time.monotonic() - started < 10


def test_run_06_the_memory_cap_stops_a_python_allocation_as_e_ing_002() -> None:
    outcome = hostile("eat_memory", Loose, limits=IngestLimits(parse_timeout_s=30))
    assert (outcome.result, outcome.error_code) == (None, "E-ING-002")


def test_run_07_the_memory_cap_stops_a_real_pdf_library_as_e_ing_002() -> None:
    # pypdfium2 asked for an 83 GB bitmap inside the child, under the real 2 GiB cap.
    outcome = hostile("render_a_huge_page", Loose, limits=IngestLimits(parse_timeout_s=60))
    assert (outcome.result, outcome.error_code) == (None, "E-ING-002")


def test_run_08_the_cap_is_set_before_any_pdf_library_is_imported() -> None:
    limits = IngestLimits(parse_timeout_s=30, parse_memory_bytes=1_500_000_000)
    outcome = hostile("report_limit_and_libraries", LimitReport, limits=limits)
    assert outcome.result is not None
    assert outcome.result.cap == 1_500_000_000
    assert outcome.result.pdf_libraries_loaded == []


# ---- every other way a child can go wrong ---------------------------------------------------


@pytest.mark.parametrize(
    "task", ["hard_crash", "exit_silently", "raise_with_text", "not_json", "wrong_shape"]
)
def test_run_09_crashes_and_bad_answers_are_e_ing_003(task: str) -> None:
    outcome = hostile(task, Strict)
    assert (outcome.result, outcome.error_code) == (None, "E-ING-003")


def test_run_10_an_oversize_answer_is_cut_off_as_e_ing_003() -> None:
    outcome = hostile("flood", Loose, max_result_bytes=1 * MIB)
    assert (outcome.result, outcome.error_code) == (None, "E-ING-003")


def test_run_11_noise_on_stdout_cannot_corrupt_the_answer() -> None:
    outcome = hostile("noisy_stdout", Loose)
    assert outcome.ok
    assert outcome.result is not None and outcome.result.model_dump() == {"size": 0}


def test_run_12_document_text_in_an_exception_never_reaches_the_outcome_or_the_logs(
    caplog: pytest.LogCaptureFixture,
) -> None:
    from tests.ingestion.child.hostile_tasks import SECRET_TEXT

    with caplog.at_level(logging.DEBUG):
        outcome = hostile("raise_with_text", Loose)
    assert outcome.error_code == "E-ING-003"
    assert SECRET_TEXT not in repr(outcome)
    assert SECRET_TEXT not in caplog.text
    assert outcome.detail == parent.DETAIL_CRASH


def test_run_13_the_child_sees_a_minimal_environment_and_no_parent_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SAAKSHYA_TEST_SECRET", "synthetic-secret-value")
    monkeypatch.setenv("JWT_SECRET", "synthetic-secret-value")
    outcome = hostile("report_environment", EnvReport, limits=IngestLimits(parse_timeout_s=30))
    assert outcome.result is not None
    assert set(outcome.result.env) <= {"PATH", "PYTHONPATH", "PYTHONHASHSEED", "LANG", "TZ"}
    assert outcome.result.cwd == "/"


def test_run_14_a_task_outside_the_allowed_prefixes_is_refused_before_anything_starts() -> None:
    for task in ("os:system", "saakshya.ingestion.child.tasks", "saakshya.store.db:connect"):
        with pytest.raises(ValueError, match="allowed"):
            run_in_child(task, b"", limits=FAST, result_model=Loose)
    assert child_processes_of_this_test() == []


def test_run_15_the_parent_logs_nothing(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG):
        hostile("echo_ok", Loose)
        hostile("hard_crash", Loose)
        hostile("loop_forever", Loose)
    assert caplog.records == []


def test_run_16_the_limits_reach_the_child_unchanged() -> None:
    limits = IngestLimits(parse_timeout_s=30, max_pdf_objects=777)
    outcome = hostile("echo_ok", Loose, limits=limits)
    assert outcome.result is not None
    assert outcome.result.model_dump()["limits"] == asdict(limits)


def test_run_17_a_child_that_closes_its_answer_pipe_and_keeps_running_is_still_timed_out() -> None:
    outcome = hostile("close_output_then_hang", Loose)
    assert (outcome.result, outcome.error_code) == (None, "E-ING-001")


def test_run_18_a_child_that_stops_reading_its_input_does_not_break_the_parent() -> None:
    import subprocess
    import sys

    proc = subprocess.Popen(
        [sys.executable, "-c", "import os, time; os.close(0); time.sleep(1)"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    deadline = time.monotonic_ns() + 10 * 1_000_000_000
    answer, problem = parent._exchange(proc, bytes(4 * MIB), deadline, 1024)
    proc.wait()
    assert (answer, problem) == (b"", None)  # input abandoned, answer is simply end-of-file


@pytest.mark.parametrize(
    "raw",
    [
        b"[1, 2]",
        b'"text"',
        b"{}",
        b'{"status": "ok"}',
        b'{"status": "ok", "result": {}, "x": 1}',
        b'{"status": "weird", "result": {}}',
        b"\xff\xfe",
        b"[" * 100_000,
    ],
)
def test_run_19_odd_answers_are_e_ing_003(raw: bytes) -> None:
    outcome = parent._validate(raw, Strict)
    assert (outcome.result, outcome.error_code) == (None, "E-ING-003")


def test_run_20_a_look_alike_module_name_is_refused_before_anything_starts() -> None:
    for task, prefixes in (
        ("saakshya.ingestionX.evil:run", ("saakshya.ingestion",)),
        ("saakshya.ingestion_evil:run", ("saakshya.ingestion",)),
        (f"{HOSTILE}X:echo_ok", PREFIXES),
        ("saakshya.ingestion.child.tasksX:validate_pdf", ("saakshya.ingestion.child.tasks",)),
    ):
        with pytest.raises(ValueError, match="allowed"):
            run_in_child(task, b"", limits=FAST, result_model=Loose, allowed_prefixes=prefixes)
    assert child_processes_of_this_test() == []


def test_run_21_the_child_gets_a_fixed_path_never_the_parents(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PATH", "/tmp/not-the-real-path:/usr/local/bin:/usr/bin")
    outcome = hostile("report_environment", EnvReport, limits=IngestLimits(parse_timeout_s=30))
    assert outcome.result is not None
    assert outcome.result.path == parent.CHILD_PATH == "/usr/bin:/bin"


def test_run_22_a_timeout_kills_the_childs_whole_process_group() -> None:
    marker = b"4242"
    outcome = hostile("spawn_grandchild_then_hang", Loose)
    assert outcome.error_code == "E-ING-001"
    deadline = time.monotonic() + 5
    while processes_with_argument(b"sleep\x00" + marker) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert processes_with_argument(b"sleep\x00" + marker) == []  # the grandchild did not outlive it
    reap_orphans()  # in the dev container pytest is PID 1, so the dead grandchild is re-parented to it


def test_run_23_no_zombie_is_left_after_a_timeout_a_crash_a_memory_hit_or_a_bad_answer() -> None:
    for task in ("loop_forever", "hard_crash", "eat_memory", "not_json", "exit_silently"):
        hostile(task, Loose, limits=IngestLimits(parse_timeout_s=2))
        assert child_processes_of_this_test() == [], task


def test_run_24_a_memory_limit_hit_returns_a_structured_outcome_and_never_raises() -> None:
    outcome = hostile("eat_memory", Loose, limits=IngestLimits(parse_timeout_s=30))
    assert isinstance(outcome, ChildOutcome)
    assert (outcome.result, outcome.error_code, outcome.detail) == (
        None,
        "E-ING-002",
        parent.DETAIL_MEMORY,
    )


def test_run_25_extra_params_reach_the_task_but_can_never_replace_the_limits() -> None:
    limits = IngestLimits(parse_timeout_s=30)
    outcome = run_in_child(
        f"{HOSTILE}:echo_param_keys",
        b"",
        limits=limits,
        result_model=Loose,
        allowed_prefixes=PREFIXES,
        params={
            "password": PARAM_VALUE,
            "limits": {"max_pdf_objects": 1},
        },  # ggignore: made up
    )
    assert outcome.result is not None
    answer = outcome.result.model_dump()
    assert answer["keys"] == ["limits", "password"]
    assert answer["limits"] == asdict(limits)  # the caller's limits, not the one smuggled in
    assert PARAM_VALUE not in repr(outcome)
