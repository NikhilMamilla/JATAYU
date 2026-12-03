"""S4: record the exact exception class and message for each failure mode."""

import os
import sys

from common import HOST, LARGE, SMALL
from ollama import Client

MODEL = SMALL or LARGE


def attempt(label: str, fn) -> None:
    try:
        r = fn()
        print(f"{label}: NO EXCEPTION -> {str(r)[:100]!r}")
    except BaseException as exc:  # noqa: BLE001 - spike: we want to see every class
        print(f"{label}: {type(exc).__module__}.{type(exc).__name__}: {str(exc)[:150]}")


msg = [{"role": "user", "content": "Say hi."}]
attempt(
    "wrong host",
    lambda: Client(host="http://nonexistent.invalid:11434", timeout=5).chat(
        model=MODEL, messages=msg
    ),
)
attempt(
    "missing model",
    lambda: Client(host=HOST, timeout=30).chat(model="no-such-model:1b", messages=msg),
)
attempt("tiny timeout", lambda: Client(host=HOST, timeout=0.001).chat(model=MODEL, messages=msg))
attempt(
    "empty output (num_predict=1)",
    lambda: (
        Client(host=HOST, timeout=60)
        .chat(model=MODEL, messages=msg, options={"num_predict": 1})
        .message.content
    ),
)
attempt(
    "over-long prompt",
    lambda: (
        Client(host=HOST, timeout=120)
        .chat(
            model=MODEL,
            messages=[{"role": "user", "content": "word " * 200000}],
            options={"num_ctx": 4096, "num_predict": 5},
        )
        .message.content
    ),
)
if os.environ.get("SPIKE_STOPPED") == "1":
    attempt("server stopped", lambda: Client(host=HOST, timeout=10).chat(model=MODEL, messages=msg))
sys.exit(0)
