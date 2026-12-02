# spikes/saket: throwaway experiments (never imported by `src`)

All commands run from the repo root, inside WSL, through Docker.

## Ollama spike (`ollama/`)

Compose files are used unedited; extra env settings go through `spikes/saket/compose.override.yml`.

```bash
C="docker compose -f docker/docker-compose.yml -f docker/docker-compose.gpu.yml -f spikes/saket/compose.override.yml"
$C up -d ollama
$C exec ollama ollama --version
$C exec ollama nvidia-smi          # needs a visible NVIDIA GPU (see ENV.md)
$C exec ollama ollama pull <tag>   # tag chosen in docs/architecture/llm/spike_ollama_verdict.md
$C exec ollama ollama ps           # processor column must say GPU
```

Run a script in the dev container (shares the compose network with `ollama`):

```bash
docker compose -f docker/docker-compose.yml run --rm -e OLLAMA_BASE_URL=http://ollama:11434 \
  -e SPIKE_SMALL_MODEL=<tag> -e SPIKE_LARGE_MODEL=<tag> dev python spikes/saket/ollama/s2_structured.py
```

| Script | Experiment | Status |
|---|---|---|
| `s2_structured.py` | S2 structured output, 3 schemas, 30 trials per model | written, NOT yet run (no GPU / no model) |
| `s3_determinism.py` | S3 determinism x10 | written, NOT yet run |
| `s4_failures.py` | S4 failure behaviour (exception classes) | written, NOT yet run |

Model weights are never committed (`models/` and `*.gguf` are git-ignored).
