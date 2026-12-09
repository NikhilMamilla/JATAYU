"""Hostile tasks for the child runner tests. They run only inside the child, and only because the
tests pass `allowed_prefixes=("tests.ingestion.child.hostile_tasks",)`. Production code never allows
this module. Every document-like string here is synthetic."""

from __future__ import annotations

import json
import os
import resource
import sys
from collections.abc import Mapping
from typing import Any

SECRET_TEXT = "SYNTHETIC SECRET DOCUMENT TEXT 9,99,999.00"


def echo_ok(data: bytes, params: Mapping[str, Any]) -> bytes:
    return json.dumps({"size": len(data), "limits": dict(params["limits"])}).encode()


def loop_forever(data: bytes, params: Mapping[str, Any]) -> bytes:
    while True:
        pass


def hard_crash(data: bytes, params: Mapping[str, Any]) -> bytes:
    os.abort()


def exit_silently(data: bytes, params: Mapping[str, Any]) -> bytes:
    os._exit(0)


def raise_with_text(data: bytes, params: Mapping[str, Any]) -> bytes:
    raise ValueError(SECRET_TEXT)


def eat_memory(data: bytes, params: Mapping[str, Any]) -> bytes:
    return bytes(len(bytearray(3 * 1024**3)))  # 3 GiB against a 2 GiB cap


def not_json(data: bytes, params: Mapping[str, Any]) -> bytes:
    return b"this is not json"


def wrong_shape(data: bytes, params: Mapping[str, Any]) -> bytes:
    return json.dumps({"ok": "yes", "surprise": 1}).encode()


def flood(data: bytes, params: Mapping[str, Any]) -> bytes:
    return json.dumps({"filler": "x" * (5 * 1024 * 1024)}).encode()


def noisy_stdout(data: bytes, params: Mapping[str, Any]) -> bytes:
    print("a library printing to stdout " * 100)
    sys.stdout.write("more noise\n")
    os.write(1, b"raw bytes on fd 1 that must not reach the parent\n")
    return json.dumps({"size": len(data)}).encode()


def report_environment(data: bytes, params: Mapping[str, Any]) -> bytes:
    return json.dumps(
        {"env": sorted(os.environ), "path": os.environ.get("PATH", ""), "cwd": os.getcwd()}
    ).encode()


def report_limit_and_libraries(data: bytes, params: Mapping[str, Any]) -> bytes:
    """Proves the order: the cap is already set, and no PDF library has been imported yet."""
    libraries = ("pypdf", "pdfplumber", "pypdfium2", "PIL", "pytesseract", "reportlab")
    return json.dumps(
        {
            "cap": resource.getrlimit(resource.RLIMIT_AS)[0],
            "pdf_libraries_loaded": [name for name in libraries if name in sys.modules],
        }
    ).encode()


def render_a_huge_page(data: bytes, params: Mapping[str, Any]) -> bytes:
    """A real PDF library under the real cap: ask pdfium for a bitmap of about 83 GB."""
    import io

    import pypdfium2
    from reportlab.pdfgen import canvas

    buffer = io.BytesIO()
    page = canvas.Canvas(buffer, pagesize=(14400, 14400), invariant=1)
    page.drawString(72, 700, "SYNTHETIC")
    page.showPage()
    page.save()
    document = pypdfium2.PdfDocument(buffer.getvalue())
    document[0].render(scale=10)
    return json.dumps({"rendered": True}).encode()


def close_output_then_hang(data: bytes, params: Mapping[str, Any]) -> bytes:
    """Closes the answer pipe (the parent sees end-of-file) but keeps running."""
    os.closerange(3, 64)
    while True:
        pass


def spawn_grandchild_then_hang(data: bytes, params: Mapping[str, Any]) -> bytes:
    """Starts a grandchild (a distinctive `sleep`) and then hangs: the whole group must die."""
    import subprocess

    subprocess.Popen(["sleep", "4242"])
    while True:
        pass


def echo_param_keys(data: bytes, params: Mapping[str, Any]) -> bytes:
    """Reports which parameter KEYS arrived, and the limits it was given. Never the values of the others."""
    return json.dumps({"keys": sorted(params), "limits": dict(params["limits"])}).encode()
