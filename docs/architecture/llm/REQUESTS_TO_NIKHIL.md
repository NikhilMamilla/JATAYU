# Requests to Nikhil (files I do not own)
Numbered, exact, with reason. Nothing here has been applied by me.

1. **GPU for Docker/Ollama (blocker, see `spikes/saket/ENV.md`).** Not a file change; information: WSL reports "no adapters found", so there is no NVIDIA driver visible. Decision needed on the plan if Saket's laptop has no NVIDIA GPU (Sathwik's machine as the reference, or CPU-only demo).
2. **Pin the Ollama image** in `docker/docker-compose.gpu.yml`: replace `ollama/ollama:latest` with an exact version tag (I will report the working one once S1 runs). Reason: `latest` breaks NFR-4 replay.
3. **Add `extra_hosts: ["host.docker.internal:host-gateway"]`** to the `dev` service in `docker/docker-compose.yml`, only if the native-Ollama fallback is needed on Linux/WSL.
4. **`config/app.yaml`:** add `cam.max_deleted_ratio_pct: 20`, `challenger.near_limit_pct: 10`, `challenger.stale_bureau_days: 90`, `cam.max_sentence_chars: 600`.
5. **Accept CCR-002** (`docs/contracts/requests/CCR-002-llm-policy-cam.md`); especially item 5 (LLM objections capped, needs your D8/D13 approval) and item 12 (CaseReader additions).
6. **Approve the proposed definition of CRITICAL** in `docs/architecture/challenger/challenger_design.md` section 1.
7. **Lock/branch note:** my branch lacks contracts. Tell me when to run `git fetch origin && git merge origin/integration` on my own branch so I can replace the local DTOs with a thin adapter and write the real agent stubs.
