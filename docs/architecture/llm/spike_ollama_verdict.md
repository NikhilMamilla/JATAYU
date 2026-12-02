# Ollama spike verdict (DRAFT, 2026-12-02): **NOT RUN, blocked on GPU**

## Summary
No experiment S1 to S6 has been executed. On this machine (WSL2, Ubuntu 26.04, 7.6 GB RAM, Intel Core 5 320) `docker run --rm --gpus all ubuntu:24.04 nvidia-smi` fails with `nvidia-container-cli: initialization error: WSL environment detected but no adapters were found`, and `/usr/lib/wsl/lib` has no `libcuda`/`nvidia-smi`. Details and checks: `spikes/saket/ENV.md`. I did not pull any model, so every result column below is empty on purpose. Scripts are written and syntax-checked only.

| Exp | Question | Script | Status | Evidence |
|---|---|---|---|---|
| S1 | Ollama in Docker on the GPU; `ollama ps` shows GPU | compose commands in `spikes/saket/README.md` | **BLOCKED** (no NVIDIA adapter visible in WSL) | `ENV.md` error text |
| S2 | structured-output valid rate (3 schemas, 30 trials) | `ollama/s2_structured.py` | NOT RUN | none |
| S3 | determinism x10 | `ollama/s3_determinism.py` | NOT RUN | none |
| S4 | failure classes | `ollama/s4_failures.py` | NOT RUN | none |
| S5 | injection smoke test | not written yet | NOT RUN | helpers tested offline (T-LLM-30..33) |
| S6 | speed and VRAM | not written yet | NOT RUN | none |

## What I can say without running anything
- The Python client is pinned at `ollama==0.6.3` in the lockfile (`make doctor`: ok). The expected failure classes (ConnectionError for an unreachable server, `ollama.ResponseError` for HTTP errors, an httpx timeout class) are **[UNVERIFIED]** until S4 runs.
- Whether a CPU-only demo is usable is **unknown**: with 7.6 GB RAM visible to WSL, two 7B Q4 models (about 5 GB each) will not both fit; a single small model may. Needs S6 on CPU.

## Candidate models (checked 2026-12-02 via web search of ollama.com; thin results, mostly UNVERIFIED)
Only claims found in the search snippets are listed. **Nothing is chosen. A provisional dev pair is NOT picked** because I could not verify tags and licences; final choice is the Week-3 benchmark.
| Tag | Params / quant / size | Licence (as seen) | Commercial use | Structured output | Source |
|---|---|---|---|---|---|
| qwen3:4b | 4.02B, Q4_K_M, 2.5 GB | Apache-2.0 (licence block seen in registry blob) | yes | [UNVERIFIED] (thinking model: use `think=False`) | https://registry.ollama.ai/library/qwen3:4b |
| qwen2.5:7b-instruct | 7B | Apache-2.0 per model card summary [UNVERIFIED size/quant] | yes | model card claims good JSON | https://ollama.com/library/qwen2.5:7b-instruct |
| qwen2.5:3b-instruct | 3B | **Qwen licence, not Apache** (restrictions to read) | flag | model card claims good JSON | https://ollama.com/library/qwen2.5:3b-instruct |
| olmo-3:7b-instruct | 7B, Q4_K_M | Apache-2.0 text seen on quant pages [UNVERIFIED on main page] | likely yes | [UNVERIFIED] | https://ollama.com/library/olmo-3:7b-instruct |
| qwen3:8b | 8B | [UNVERIFIED]; library listing changed between snapshots | ? | ? | https://ollama.com/library/qwen3 |
Search also showed the qwen3 library listing differing between snapshots (one showed 0.8b/2b/4b/9b tags), so **tags must be re-read on the live page the day we pull**. Llama, Gemma and Phi were not covered by the search; I will not name them from memory.

## Verdict items
- Can the local stack meet structured-output and speed needs on a GPU laptop: **unknown** (no GPU, nothing run).
- CPU-only laptop usable for demos: **unknown**.
- Recommended Ollama image version and env settings: **not determined**. Starting env from the spec: `OLLAMA_MAX_LOADED_MODELS=2`, `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_KEEP_ALIVE=30m` (in `spikes/saket/compose.override.yml`).
- Risks: no GPU on the designated reference machine; Sathwik's laptop may have to become the reference (decision for Nikhil, request 1).

## What would unblock
Either (a) install/repair the NVIDIA driver on the Windows side if the laptop has an NVIDIA GPU, then rerun the check in `ENV.md`; or (b) confirm there is no NVIDIA GPU and have Sathwik run S1-S6 with the same scripts (`SPIKE_SMALL_MODEL`, `SPIKE_LARGE_MODEL`).
