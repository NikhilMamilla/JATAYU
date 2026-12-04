"""S3 add-on: do outputs match across an Ollama restart, and which of the 10 calls differs?

Owner: Sathwik. Never imported by src/. Saket's s3_determinism.py prints only counts; this prints
a short sha256 of each of the 10 outputs (same prompt and options as his script: temperature 0,
seed 42, num_ctx 4096, num_predict 800, think off), so two runs can be compared line by line.
Run it, ``restart ollama``, run it again, and compare:

    docker compose -f docker/docker-compose.yml -f docker/docker-compose.gpu.yml \
      -f spikes/saket/compose.override.yml run --rm -T -e OLLAMA_BASE_URL=http://ollama:11434 \
      -e S3_MODELS=qwen3:1.7b,qwen3:4b-q4_K_M,qwen2.5:7b-instruct-q4_K_M \
      dev python spikes/sathwik/llm/s3_reload_match.py
"""

from __future__ import annotations

import hashlib
import os

from ollama import Client

HOST = os.environ.get("OLLAMA_BASE_URL", "http://ollama:11434")
MODELS = [m for m in os.environ.get("S3_MODELS", "").split(",") if m]
PROMPT = "List three reasons a lender checks bank statement bounces. Answer in 60 words."
OPTIONS = {"temperature": 0, "seed": 42, "num_ctx": 4096, "num_predict": 800}


def main() -> None:
    client = Client(host=HOST, timeout=900)
    for model in MODELS:
        loaded = any(m.model == model for m in client.ps().models)
        hashes = []
        for _ in range(10):
            resp = client.chat(
                model=model,
                messages=[{"role": "user", "content": PROMPT}],
                options=OPTIONS,
                keep_alive="30m",
                think=False,
            )
            hashes.append(hashlib.sha256((resp.message.content or "").encode()).hexdigest()[:12])
        print(f"{model} loaded_before_call_1={loaded} hashes={' '.join(hashes)}", flush=True)


if __name__ == "__main__":
    main()
