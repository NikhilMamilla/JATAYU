"""S6: speed and memory of the local LLM on the GPU laptop (throwaway spike, reproducible).

Owner: Sathwik. Never imported by src/. Run in the dev container on the compose network:

    docker compose -f docker/docker-compose.yml -f docker/docker-compose.gpu.yml \
      -f spikes/saket/compose.override.yml run --rm -T \
      -e OLLAMA_BASE_URL=http://ollama:11434 \
      -e SPIKE_SMALL_MODEL=qwen3:4b-q4_K_M -e SPIKE_LARGE_MODEL=qwen2.5:7b-instruct-q4_K_M \
      dev python spikes/sathwik/llm/s6_speed.py

Per model it reports: time to first token cold (model unloaded first) and warm, tokens per
second (Ollama's eval_count / eval_duration), memory from Ollama's /api/ps (size and size_vram,
so the GPU share is measured without nvidia-smi in this container), num_ctx 4096 against 8192,
what /api/ps shows after loading both models, and the wall time of an about-800-token
generation with the large model (budget 6 minutes). Options as Saket's spike: temperature 0,
seed 42, think off. Prints one line per measurement and a JSON summary at the end.
"""

from __future__ import annotations

import json
import os
import time
from typing import Any

from ollama import Client

HOST = os.environ.get("OLLAMA_BASE_URL", "http://ollama:11434")
SMALL = os.environ.get("SPIKE_SMALL_MODEL", "")
LARGE = os.environ.get("SPIKE_LARGE_MODEL", "")
BUDGET_S = 360
MIB = 1024 * 1024
SHORT = "Explain in about 80 words why a lender reads six months of bank statements."
CAM = (
    "Write a credit appraisal memo section of about 600 words for a small trading firm. Cover: "
    "business profile, banking conduct (average balance, bounces, cash deposits), GST turnover "
    "against bank credits, existing debt service, and a recommendation. Use placeholders such as "
    "{{ABB}} and {{DSCR}} instead of numbers. Write full paragraphs, no lists."
)

client = Client(host=HOST, timeout=900)
results: dict[str, Any] = {"host": HOST}


def opts(num_ctx: int, num_predict: int) -> dict[str, Any]:
    return {"temperature": 0, "seed": 42, "num_ctx": num_ctx, "num_predict": num_predict}


def unload_all() -> None:
    for m in client.ps().models:
        client.generate(model=m.model, prompt="", keep_alive=0)
    for _ in range(60):
        if not client.ps().models:
            return
        time.sleep(0.5)
    raise RuntimeError("models did not unload")


def ps() -> list[dict[str, Any]]:
    return [
        {
            "model": m.model,
            "size_mib": (m.size or 0) // MIB,
            "size_vram_mib": (m.size_vram or 0) // MIB,
            "gpu_share_pct": round(100 * (m.size_vram or 0) / m.size) if m.size else None,
            "context": getattr(m, "context_length", None),
        }
        for m in client.ps().models
    ]


def stream(model: str, prompt: str, num_ctx: int, num_predict: int) -> dict[str, Any]:
    """One streamed chat: wall time to the first content chunk, total wall time, and the
    server's counters from the final chunk."""
    t0 = time.perf_counter()
    first: float | None = None
    text: list[str] = []
    final: Any = None
    for chunk in client.chat(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        options=opts(num_ctx, num_predict),
        stream=True,
        think=False,
        keep_alive="30m",
    ):
        piece = chunk.message.content or ""
        if piece and first is None:
            first = time.perf_counter() - t0
        text.append(piece)
        if chunk.done:
            final = chunk
    wall = time.perf_counter() - t0
    eval_count = final.eval_count or 0
    eval_s = (final.eval_duration or 0) / 1e9
    return {
        "ttft_s": round(first, 2) if first is not None else None,
        "wall_s": round(wall, 2),
        "load_s": round((final.load_duration or 0) / 1e9, 2),
        "prompt_tokens": final.prompt_eval_count,
        "eval_tokens": eval_count,
        "tokens_per_s": round(eval_count / eval_s, 2) if eval_s else None,
        "done_reason": final.done_reason,
        "chars": len("".join(text)),
    }


def measure(model: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for num_ctx in (4096, 8192):
        unload_all()
        cold = stream(model, SHORT, num_ctx, 120)
        mem = ps()
        warm = stream(model, SHORT, num_ctx, 120)
        out[f"ctx{num_ctx}"] = {"cold": cold, "warm": warm, "ps_one_model": mem}
        print(f"{model} num_ctx={num_ctx} cold={cold}", flush=True)
        print(f"{model} num_ctx={num_ctx} warm={warm}", flush=True)
        print(f"{model} num_ctx={num_ctx} ps={mem}", flush=True)
    return out


def main() -> None:
    models = [m for m in (SMALL, LARGE) if m]
    for model in models:
        results[model] = measure(model)
    if SMALL and LARGE:
        unload_all()
        stream(SMALL, "Say hi.", 4096, 5)
        stream(LARGE, "Say hi.", 4096, 5)
        both = ps()
        results["ps_after_loading_both"] = both
        print(f"ps after loading small then large: {both}", flush=True)
    if LARGE:
        unload_all()
        stream(LARGE, "Say hi.", 4096, 5)  # load first: the CAM budget is for generation
        cam = stream(LARGE, CAM, 4096, 800)
        cam["within_budget"] = cam["wall_s"] <= BUDGET_S
        results["cam_800_large_warm"] = cam
        print(f"CAM-sized generation, {LARGE}, warm, num_predict=800: {cam}", flush=True)
    print("JSON " + json.dumps(results, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
