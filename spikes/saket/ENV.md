# ENV: Saket's machine (recorded 2026-12-02, WSL2 terminal only). CPU-only by decision.

Nikhil, 2 Dec evening: Saket has no NVIDIA GPU. Sathwik's GPU laptop is the reference machine for the Week-3 benchmark and digest pinning. Everything in the spike runs on CPU here. Nothing to buy, rent or install.

| Item | Value | Source |
|---|---|---|
| OS (inside WSL2) | Ubuntu 26.04.1 LTS | `/etc/os-release` |
| Kernel | 6.18.58.1-microsoft-standard-WSL2 | `uname -r` |
| Docker | 29.9.3 (Docker Desktop, WSL2 backend) | `docker --version` |
| CPU | Intel Core 5 320, 6 cores, 1 thread per core | `lscpu` |
| RAM visible to WSL | 7.6 GiB total, about 5.6 GiB available at the time of the check | `free -h` |
| Free disk | about 950 GB on `/` | `df -h /` |
| GPU | none used | decision of 2 Dec |
| `uv.lock` sha256 | `1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e` | `make doctor` |
| Branch | `feat/saket-llm-policy-cam`; `origin/integration` (contracts 0.2.2) merged on 2026-12-02, no conflicts | git |
| `make check` after the merge | green, 1297 passed | `make check` |

## Consequences for the LLM spike (RAM-driven)
- With about 5.6 GiB free, only the SMALL tier (about 3-4B at Q4_K_M, roughly 2.5 GB on disk) can be loaded. The LARGE tier (7-8B, about 5 GB) is **not run on CPU here**; it will be run on Sathwik's GPU laptop in Week 3.
- `OLLAMA_MAX_LOADED_MODELS=2` cannot be exercised on this machine (two models do not fit). Speed and memory (S6) moves to Week 3.
- CPU generation is slow; all timings recorded here are labelled "CPU only; GPU result pending Sathwik".

## GPU check (history, for the record)
The earlier `docker run --gpus all` test failed with "WSL environment detected but no adapters were found" because no NVIDIA driver is visible. That is now expected and no longer a blocker.
