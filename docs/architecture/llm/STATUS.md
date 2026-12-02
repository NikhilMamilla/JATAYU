# STATUS (Saket's areas). Updated 2026-12-02
DONE = implemented and tested. STUB = marker only. PLANNED = designed, no code. BLOCKED = cannot proceed.

| Item | Status | Evidence |
|---|---|---|
| GPU visible to Docker | **BLOCKED** | `spikes/saket/ENV.md`: "WSL environment detected but no adapters were found" |
| Ollama running in Docker (S1) | **BLOCKED** | same; nothing pulled |
| Spike S2/S3/S4 scripts | DONE (written, syntax-checked, **never run**) | `spikes/saket/ollama/` |
| Spike S5, S6 | PLANNED (not written) | `spike_ollama_verdict.md` |
| Spike verdict | PARTIAL (honest "not run") | `spike_ollama_verdict.md` |
| CCR-002 | DONE (awaiting Nikhil's decision) | `docs/contracts/requests/CCR-002-llm-policy-cam.md` |
| REQUESTS_TO_NIKHIL | DONE | `REQUESTS_TO_NIKHIL.md` |
| LLM design note + LLMPort draft | DONE | `llm_layer_design.md` |
| `llm/draft_types.py` (CCR-002 port shapes) | DONE (local draft) | tests/llm |
| `llm/fakes.py` FakeLLM, cache, call log | DONE | tests/llm (T-LLM-01..11), `using_fake_llm.md` |
| `llm/keys.py` cache key | DONE | T-LLM-20..22 |
| `llm/hardening.py` delimiter escaping | DONE (helpers only) | T-LLM-30..33 |
| Ollama client, prompt registry loader | PLANNED (Week 2) | prompts/README.md only |
| Model benchmark, digest pinning | PLANNED (Week 3) | none |
| `kernel/policy` loader, validate, engine, hash | DONE | tests/policy T-POL-01..86, mypy strict clean |
| `config/policy/lending_policy_v1.yaml` + README | DONE (synthetic; numbers need Saket/Nikhil confirmation) | T-POL-70..79 |
| Policy engine design note | DONE | `policy/policy_engine_design.md` |
| Policy agent | STUB (marker, no `run`) | `agents/policy/agent.py` |
| Structuring design note | DONE | `structuring/structuring_design.md` |
| Structuring agent | STUB | `agents/structuring/agent.py` |
| Challenger design note (CRITICAL proposal) | DONE | `challenger/challenger_design.md` |
| Challenger agent | STUB | `agents/challenger/agent.py` |
| CAM design note + claim catalogue | DONE | `cam/cam_design.md` |
| CAM verifier + lexicon | DONE | tests/cam T-CAM-01..55 |
| CAM claim builder, planner, agent | PLANNED / STUB | `agents/cam_writer/agent.py` |
| Contract adapters (local DTO to contracts) | PLANNED (needs merge of integration) | REQUESTS_TO_NIKHIL item 7 |

Assumptions taken (questions unanswered): Policy agent stays a stub until Week 2 (default).
