"""Run one task on document bytes in a limited child process, and re-validate what comes back.

R-ING-01 (design note section 2): every step that parses document bytes runs in a child with a hard
wall-clock timeout (`IngestLimits.parse_timeout_s`) and an address-space cap
(`IngestLimits.parse_memory_bytes`). This module is the parent side.

What the parent guarantees:
- It imports no PDF library (a test checks `sys.modules` in a fresh interpreter).
- The child is a fresh interpreter (`python -m`), not a fork: it inherits no memory, no open file and
  no environment variable of the parent except the few listed in `_child_env`. In particular no
  secret reaches the process that parses hostile input. stderr is discarded.
- It never blocks on the child: reads and writes are non-blocking with one overall deadline, so a
  child that hangs, floods its output or stops reading its input cannot hang the parent.
- The answer is JSON, never pickle, at most `max_result_bytes` long, and is validated with the
  `result_model` the caller passes before any field is used. Anything else is `E-ING-003`.
- It never retries (parsing is deterministic) and never logs. The outcome carries a code and one of a
  few fixed strings, never the child's own message.

Failure mapping (CCR-001 decision Q10, design note section 2):
- deadline passed, child killed: `E-ING-001`
- the child reported `MemoryError` under its cap: `E-ING-002`
- crash, non-zero exit, a kill by signal, no or oversize or malformed output, or a result that fails
  validation: `E-ING-003`. A signal kill is not told apart from a crash here: when C code fails an
  allocation under the cap it often aborts, and we cannot tell that from any other abort.
"""

from __future__ import annotations

import contextlib
import json
import os
import selectors
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Any, Final

from pydantic import BaseModel, ValidationError

from saakshya.contracts import ERROR_CATALOGUE
from saakshya.ingestion.child.allowlist import is_allowed
from saakshya.ingestion.validate.limits import IngestLimits

CHILD_MODULE = "saakshya.ingestion.child.worker"
CHILD_PATH = "/usr/bin:/bin"
"""A fixed PATH for the child, never the parent's: nothing the parent has installed or added is found."""
DEFAULT_ALLOWED_PREFIXES: tuple[str, ...] = ("saakshya.ingestion.child.tasks",)
DEFAULT_MAX_RESULT_BYTES = 32 * 1024 * 1024

TIMEOUT_CODE: str = ERROR_CATALOGUE["E-ING-001"].code
MEMORY_CODE: str = ERROR_CATALOGUE["E-ING-002"].code
CRASH_CODE: str = ERROR_CATALOGUE["E-ING-003"].code

DETAIL_TIMEOUT = "parsing did not finish within the time limit"
DETAIL_MEMORY = "parsing needed more memory than the limit"
DETAIL_CRASH = "the parser stopped abnormally"
DETAIL_BAD_RESULT = "the parser returned an unusable result"

_CHUNK = 64 * 1024
_KILL_GRACE_S = 5
_NS = 1_000_000_000
_POLL_S = 1
"""Whole seconds only (no float anywhere in ingestion, T-VAL-14): the deadline is checked at least once
a second, so a child is killed at most about a second after its limit."""


@dataclass(frozen=True, slots=True)
class ChildOutcome[M: BaseModel]:
    """Exactly one of `result` and `error_code` is set. `detail` is a fixed generic string."""

    result: M | None
    error_code: str | None
    detail: str

    @property
    def ok(self) -> bool:
        return self.result is not None


def _failure[M: BaseModel](code: str, detail: str) -> ChildOutcome[M]:
    return ChildOutcome(result=None, error_code=code, detail=detail)


def _child_env() -> dict[str, str]:
    """The only environment the child sees. Everything else, secrets included, is left out."""
    paths = [os.path.abspath(p) for p in sys.path if p]
    return {
        "PATH": CHILD_PATH,
        "PYTHONPATH": os.pathsep.join(paths),
        "PYTHONHASHSEED": "0",
        "LANG": "C.UTF-8",
        "TZ": "UTC",
    }


def _kill(proc: subprocess.Popen[bytes]) -> None:
    """Kill the child's whole process group (it is its own session leader), then reap it."""
    if proc.poll() is None:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)
    with contextlib.suppress(subprocess.TimeoutExpired):  # SIGKILL cannot be ignored
        proc.wait(timeout=_KILL_GRACE_S)


def _exchange(
    proc: subprocess.Popen[bytes], request: bytes, deadline_ns: int, max_out: int
) -> tuple[bytes | None, str | None]:
    """Write `request`, read the answer. Returns (answer, None) or (None, reason) where reason is
    "timeout" or "too_big". Non-blocking on both pipes; one deadline for everything."""
    assert proc.stdin is not None and proc.stdout is not None
    stdin, stdout = proc.stdin, proc.stdout
    os.set_blocking(stdin.fileno(), False)
    os.set_blocking(stdout.fileno(), False)
    selector = selectors.DefaultSelector()
    selector.register(stdout, selectors.EVENT_READ)
    view = memoryview(request)
    sent = 0
    selector.register(stdin, selectors.EVENT_WRITE)  # a request always has a header
    answer = bytearray()
    try:
        while True:
            if time.monotonic_ns() >= deadline_ns:
                return None, "timeout"
            for key, _ in selector.select(_POLL_S):
                if key.fileobj is stdout:
                    chunk = os.read(stdout.fileno(), _CHUNK)
                    if not chunk:
                        return bytes(answer), None
                    answer += chunk
                    if len(answer) > max_out:
                        return None, "too_big"
                else:
                    try:
                        sent += os.write(stdin.fileno(), view[sent : sent + _CHUNK])
                    except BrokenPipeError:
                        sent = len(view)  # the child closed its input; its answer says why
                    if sent >= len(view):
                        selector.unregister(stdin)
                        stdin.close()
    finally:
        selector.close()


MAX_CHILDREN: Final = 6
"""Children at once in one process, the most the worker starts too (`ahead.workers`). Each takes about
105 MB, and the API answers up to 40 requests at once: 40 pages opened together would need more memory
than the machine has. The others wait, and their time limit starts after that."""
_SLOTS: Final = threading.BoundedSemaphore(MAX_CHILDREN)


def run_in_child[M: BaseModel](
    task: str,
    data: bytes,
    *,
    limits: IngestLimits,
    result_model: type[M],
    allowed_prefixes: tuple[str, ...] = DEFAULT_ALLOWED_PREFIXES,
    max_result_bytes: int = DEFAULT_MAX_RESULT_BYTES,
    params: Mapping[str, Any] | None = None,
) -> ChildOutcome[M]:
    """Run `task` ("package.module:function") on `data` in a child limited by `limits`.

    `task` and `allowed_prefixes` are chosen by our own code, never by a document; a task outside
    the prefixes is a programming error and raises `ValueError` before anything is started. Every
    failure of the child itself is returned as a `ChildOutcome`, never raised.

    `params` are extra values for the task (a password to try, for example). They travel in the request on the
    child's stdin pipe, like the document bytes: never on the command line, never in the environment, never in a
    log. The key `limits` is reserved and cannot be overridden.
    """
    module_name, _, function_name = task.partition(":")
    if not is_allowed(module_name, allowed_prefixes) or not function_name:
        raise ValueError("task is not an allowed 'module:function'")

    header = json.dumps(
        {
            "task": task,
            "allowed": list(allowed_prefixes),
            "params": {**(params or {}), "limits": asdict(limits)},
        }
    ).encode()
    request = len(header).to_bytes(8, "big") + header + data
    with _SLOTS:
        deadline_ns = time.monotonic_ns() + limits.parse_timeout_s * _NS
        proc = subprocess.Popen(  # noqa: S603  (fixed argv, no shell, minimal environment)
            [sys.executable, "-m", CHILD_MODULE, str(limits.parse_memory_bytes)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=_child_env(),
            cwd="/",
            close_fds=True,
            start_new_session=True,
        )
        try:
            answer, problem = _exchange(proc, request, deadline_ns, max_result_bytes)
            if problem == "timeout":
                return _failure(TIMEOUT_CODE, DETAIL_TIMEOUT)
            if problem == "too_big" or answer is None:
                return _failure(CRASH_CODE, DETAIL_BAD_RESULT)
            try:
                proc.wait(timeout=max(0, (deadline_ns - time.monotonic_ns()) // _NS))
            except subprocess.TimeoutExpired:
                return _failure(TIMEOUT_CODE, DETAIL_TIMEOUT)
            if proc.returncode != 0:
                return _failure(CRASH_CODE, DETAIL_CRASH)
            return _validate(answer, result_model)
        finally:
            _kill(proc)
            for pipe in (proc.stdin, proc.stdout):
                if pipe is not None and not pipe.closed:
                    pipe.close()


def _validate[M: BaseModel](answer: bytes, result_model: type[M]) -> ChildOutcome[M]:
    try:
        envelope = json.loads(answer)
    except (ValueError, RecursionError):
        return _failure(CRASH_CODE, DETAIL_BAD_RESULT)
    if not isinstance(envelope, dict):
        return _failure(CRASH_CODE, DETAIL_BAD_RESULT)
    status = envelope.get("status")
    if status == "memory":
        return _failure(MEMORY_CODE, DETAIL_MEMORY)
    if status != "ok" or set(envelope) != {"status", "result"}:
        return _failure(CRASH_CODE, DETAIL_CRASH if status == "error" else DETAIL_BAD_RESULT)
    try:
        # JSON mode on purpose: the models are strict, and strict still accepts a date written as an
        # ISO string or a tuple written as a list in JSON, but never a string where an int belongs.
        model = result_model.model_validate_json(json.dumps(envelope["result"]))
    except ValidationError:
        return _failure(CRASH_CODE, DETAIL_BAD_RESULT)
    return ChildOutcome(result=model, error_code=None, detail="ok")
