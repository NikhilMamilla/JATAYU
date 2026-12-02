"""Shared helpers for the Ollama spike scripts (messy on purpose, but reproducible)."""

import os
import time

from ollama import Client

HOST = os.environ.get("OLLAMA_BASE_URL", "http://ollama:11434")
SMALL = os.environ.get("SPIKE_SMALL_MODEL", "")
LARGE = os.environ.get("SPIKE_LARGE_MODEL", "")
TRIALS = int(os.environ.get("SPIKE_TRIALS", "30"))
OPTIONS = {"temperature": 0, "seed": 42, "num_ctx": 4096, "num_predict": 800}


def client(timeout: float = 900.0) -> Client:
    return Client(host=HOST, timeout=timeout)


def chat(
    c: Client,
    model: str,
    prompt: str,
    schema: dict | None = None,
    options: dict | None = None,
    seed: int | None = None,
):
    t0 = time.perf_counter()
    resp = c.chat(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        format=schema,
        options={**(options or OPTIONS), **({} if seed is None else {"seed": seed})},
        keep_alive="30m",
        think=False,
    )
    return resp, (time.perf_counter() - t0) * 1000
