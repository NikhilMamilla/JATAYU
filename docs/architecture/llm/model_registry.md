# Model registry and the local Ollama service

Owner: Saket. Status: the service is WORKING; no model is CHOSEN yet (the benchmark is Week 3).

## The service (docker/docker-compose.yml)
- `ollama`: CPU only, behind the `llm` profile, so `docker compose up`, `make check` and CI never start or pull it. Start: `docker compose -f docker/docker-compose.yml --profile llm up -d ollama`.
- The image is pinned by digest, not by tag: `ollama/ollama:0.40.19@sha256:7e8c7ba387b11b09dcce1eff1118b1ab433564ed263434a7730c209f2ee346f4` (the multi-arch index, linux/amd64 and linux/arm64). Read from the registry on 15 Dec 2026 with `docker buildx imagetools inspect ollama/ollama:0.40.19`. The GPU file uses the same digest; a test checks that the two stay equal.
- No port is published. The service is on the internal network `llm_internal` only, so nothing outside Docker can reach it and it cannot reach the internet. A client container joins `llm_internal` and calls `http://ollama:11434`.
- Checked live on 15 Dec 2026 [VERIFIED]: the container reports healthy; `docker port` shows nothing; a connection to an outside address fails with "Network is unreachable"; nothing listens on port 11434 of the host; a container on `llm_internal` gets `{"version":"0.40.19"}` from `http://ollama:11434/api/version`.
- Models live in the named volume `ollama_models_cpu`. No weights are committed (a test fails if a weight file appears in the repository).

## Pulling a model by hand
The server has no internet by design, so models are pulled by a separate one-off container that shares the volume and publishes nothing:
`OLLAMA_MODEL=<name> docker compose -f docker/docker-compose.yml --profile llm-pull run ollama-pull`
With no `OLLAMA_MODEL` it refuses and exits 2 (checked). Then record the model below.

## Models (name, digest, licence)
| Model | Full digest (from `/api/tags`) | Size | Quant | Licence | State |
|---|---|---|---|---|---|
| `qwen3:4b` | `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7` | 2,497,293,931 bytes | Q4_K_M | Apache License 2.0 (from the Week 2 spike, `spike_ollama_verdict.md`) | In the local volume from the Week 2 spike. **Not chosen.** The small tier is decided by the Week 3 benchmark. |
| any other | none pulled | | | | The large tier is measured on Sathwik's GPU laptop in Week 3. |

Nothing in the application reads this table. The pinned model name and digest go into `config/app.yaml` after the benchmark, and a call is only cached or replayed against the digest the server reports.
