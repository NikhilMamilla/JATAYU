"""The child process: `python -m saakshya.ingestion.child.worker <memory_bytes>`.

Protocol (the parent is `saakshya.ingestion.child.parent`):
- argv[1] is the address-space cap in bytes. It is applied FIRST, before anything that could import
  a PDF library, so the cap covers every library the task loads.
- stdin carries one request: 8 bytes (big-endian) header length, the JSON header, then the document
  bytes. The header is `{"task": "package.module:function", "allowed": [prefixes], "params": {...}}`.
- stdout carries one JSON envelope and nothing else: `{"status": "ok", "result": ...}`,
  `{"status": "memory"}` or `{"status": "error"}`. Real stdout is a duplicate of fd 1 taken before
  fd 1 is pointed at stderr, so a library that prints cannot corrupt the envelope.
- stderr is discarded by the parent. Nothing from an exception (message, traceback) is ever put in the
  envelope: it could contain document text.

The child never opens a database, a stored file or a socket.
"""

from __future__ import annotations

import importlib
import json
import os
import sys

from saakshya.ingestion.child.allowlist import is_allowed

try:
    import resource
except ImportError:  # pragma: no cover  (Windows: the runner is Linux and Docker only)
    resource = None  # type: ignore[assignment]

_STATUS_MEMORY = b'{"status":"memory"}'
_STATUS_ERROR = b'{"status":"error"}'


def _write_all(fd: int, payload: bytes) -> None:
    view = memoryview(payload)
    while view:
        written = os.write(fd, view)
        view = view[written:]


def _run(raw: bytes) -> bytes:
    header_len = int.from_bytes(raw[:8], "big")
    header = json.loads(raw[8 : 8 + header_len])
    data = raw[8 + header_len :]
    module_name, _, function_name = str(header["task"]).partition(":")
    allowed = tuple(str(p) for p in header["allowed"])
    if not is_allowed(module_name, allowed) or not function_name:
        raise ValueError("task not allowed")
    task = getattr(importlib.import_module(module_name), function_name)
    result: bytes = task(data, header["params"])
    return b'{"status":"ok","result":' + result + b"}"


def main(argv: list[str]) -> int:
    cap = int(argv[1])
    if resource is None:  # pragma: no cover
        raise RuntimeError("the child runner needs the resource module (Linux and Docker only)")
    resource.setrlimit(resource.RLIMIT_AS, (cap, cap))
    out_fd = os.dup(1)
    os.dup2(2, 1)
    try:
        envelope = _run(sys.stdin.buffer.read())
    except MemoryError:
        envelope = _STATUS_MEMORY
    except Exception:  # never forward the message: it may hold document text
        envelope = _STATUS_ERROR
    _write_all(out_fd, envelope)
    os.close(out_fd)
    return 0


if __name__ == "__main__":  # pragma: no cover  (this line is what every child process runs)
    raise SystemExit(main(sys.argv))
