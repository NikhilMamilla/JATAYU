# STATUS (Saket's areas). Updated Wed 2 Dec 2026 evening
DONE = implemented and tested. STUB = marker only. PLANNED = designed, no code. BLOCKED = cannot proceed. CUT = dropped.
Machine: CPU only (no GPU on this laptop, by decision of 2 Dec). GPU work moves to Sathwik's laptop in Week 3.

| Item | Status | Evidence |
|---|---|---|
| Merge of `origin/integration` (contracts 0.2.2) | DONE, no conflicts | commit 15a549e; `make check`: 1297 passed |
| CCR-002 (gap list against 0.2.2) | DONE, awaiting Nikhil | `docs/contracts/requests/CCR-002-llm-policy-cam.md` |
| REQUESTS_TO_NIKHIL | DONE | `REQUESTS_TO_NIKHIL.md` |
| Ollama in Docker on CPU (S1) | DONE | image `ollama/ollama:0.40.19` (digest verified), `qwen3:4b` loaded, `ollama ps` = 100% CPU, port unpublished; verdict file |
| S2 structured output, small tier, 10 trials | RUNNING / see verdict | `spike_ollama_verdict.md` |
| S4 failure behaviour (CPU) | PLANNED next | `spikes/saket/ollama/s4_failures.py` written, not run |
| S3 determinism (CPU only; GPU pending Sathwik) | PLANNED Sat | script written, not run |
| S5 injection smoke test | PLANNED if time | helpers tested offline |
| S6 speed and memory | CUT from Saket's week; moved to Week 3 on Sathwik's GPU | Nikhil's update |
| Large tier (7-8B) | not run on CPU; Week 3 on GPU | RAM 7.6 GiB |
| LLM design note + LLMPort draft (10 sections, vs contracts 0.2.2) | DONE | `llm_layer_design.md` |
| `llm/draft_types.py` (CCR-002 shapes) | DONE (local draft) | tests/llm |
| `llm/fakes.py` FakeLLM, FakeLLMCache, FakeLLMCallLog | DONE | T-LLM-01..12, `using_fake_llm.md` |
| `llm/keys.py`, `llm/hardening.py` | DONE | T-LLM-20..33 |
| Ollama client, prompt registry loader | PLANNED (Week 2) | prompts/README.md only |
| Model benchmark, digest pinning | PLANNED (Week 3, Sathwik's GPU) | none |
| `kernel/policy` loader, validate, engine, hash | DONE (local DTOs) | T-POL-01..86, mypy strict clean |
| `config/policy/lending_policy_v1.yaml` + README | DONE (synthetic; numbers need confirmation) | T-POL-70..79 |
| Policy engine design note | DONE (two-pass flow proposed) | `policy/policy_engine_design.md` |
| Policy agent | STUB (marker, no `run`) | `agents/policy/agent.py` |
| Structuring design note / agent | DONE / STUB | `structuring/structuring_design.md` |
| Challenger design note (CRITICAL proposal) / agent | DONE / STUB | `challenger/challenger_design.md` |
| CAM design note + claim catalogue | DONE | `cam/cam_design.md` |
| CAM verifier + lexicon | DONE | T-CAM-01..55 (100% line+branch) |
| CAM claim builder, planner, agent | PLANNED / STUB | `agents/cam_writer/agent.py` |
| Adapt local DTOs to contract types, agent `run()` stubs | PLANNED Sun 6 Dec, after v1.0 freeze | CCR-002 decision needed |

Assumptions taken (no answer received): Policy agent stays a stub until Week 2; the synthetic policy numbers stand until Saket/Nikhil confirm them.
