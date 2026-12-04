# spikes/saket: throwaway experiments (never imported by `src`)
All commands run from the repo root in the **WSL terminal**, through Docker. CPU only (no GPU on this machine). Compose files in `docker/` are not edited; the CPU Ollama service lives in `spikes/saket/compose.ollama.yml` (image `ollama/ollama:0.40.19`, verified on Docker Hub 2026-12-02; port NOT published).

```bash
C="docker compose -f docker/docker-compose.yml -f spikes/saket/compose.ollama.yml"
$C up -d ollama
$C exec ollama ollama --version
$C exec ollama ollama pull qwen3:4b        # small tier; tag verified in the verdict file
$C exec ollama ollama ps                   # processor column shows "100% CPU"
```

Run a script in the dev container (same compose network as `ollama`):

```bash
$C run --rm -e OLLAMA_BASE_URL=http://ollama:11434 -e SPIKE_SMALL_MODEL=qwen3:4b -e SPIKE_TRIALS=10 \
  dev python spikes/saket/ollama/s2_structured.py
```

| Script | Experiment | Where |
|---|---|---|
| `ollama/s2_structured.py` | S2 structured output, 3 schemas, `SPIKE_TRIALS` per schema (10 on CPU) | CPU here |
| `ollama/s4_failures.py` | S4 failure behaviour: exact exception classes | CPU here |
| `ollama/s3_determinism.py` | S3 determinism x10 | CPU here, label "CPU only; GPU result pending Sathwik" |
| `ollama/s5_injection.py` | S5 injection smoke test, 15 hostile inputs, 2 prompts | CPU here |
| S6 speed and memory | **moved to Week 3, Sathwik's GPU laptop** | not attempted |

Results and verdict: `docs/architecture/llm/spike_ollama_verdict.md`. Model weights are never committed (`models/` and `*.gguf` are git-ignored); they live in the named volume `ollama_models_cpu`.
