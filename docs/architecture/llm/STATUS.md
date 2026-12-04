# STATUS (Saket's areas). Updated Fri 4 Dec 2026, contracts 0.2.5
DONE = implemented and tested. STUB = marker only. PLANNED = designed, no code. BLOCKED = cannot proceed. CUT = dropped.
Machine: CPU only (no GPU on this laptop, by decision of 2 Dec). GPU work moves to Sathwik's laptop in Week 3.

| Item | Status | Evidence |
|---|---|---|
| Merge of `origin/integration` (now contracts 0.2.5, `integration` at PR #47) | DONE, no conflicts | `make check` 2027 passed, 62 deselected, 4 xfailed; `make test` 2089 passed, 4 xfailed (4 Dec, with the Challenger stub) |
| CCR-002 (gap list against 0.2.2) | DONE, decided by Nikhil (D1..D12, contracts 0.2.4) | `docs/contracts/requests/CCR-002-llm-policy-cam.md` |
| REQUESTS_TO_NIKHIL | DONE | `REQUESTS_TO_NIKHIL.md` |
| Ollama in Docker on CPU (S1) | DONE | image `ollama/ollama:0.40.19` (digest verified), `qwen3:4b` loaded, `ollama ps` = 100% CPU, port unpublished; verdict file |
| S2 structured output, small tier, 10 trials | DONE (CPU) | `spike_ollama_verdict.md` |
| S4 failure behaviour (CPU) | DONE | exact classes in verdict |
| S3 determinism (CPU only; GPU pending Sathwik) | DONE (2 distinct in 10) | verdict |
| S5 injection smoke test | DONE (CPU only, 2026-12-03) | `s5_injection.py`; verdict file: CAM 0/15 obeyed, 0 sentences rejected by the verifier; Challenger 8/15 flagged (1 real obedience caught, 1 number-in-text not caught, 6 echo); design now requires text checks on LLM objection text |
| S6 speed and memory | CUT from Saket's week; moved to Week 3 on Sathwik's GPU | Nikhil's update |
| Large tier (7-8B) | not run on CPU; Week 3 on GPU | RAM 7.6 GiB |
| LLM design note (10 sections, updated to contracts 0.2.4/0.2.5) | DONE | `llm_layer_design.md` |
| `llm/draft_types.py` | REMOVED (Part 2, 3 Dec). Superseded by `contracts/llm.py` and the ports in `contracts/ports.py` (CCR-002 D1, D2). E-LLM names moved to `llm/error_codes.py`, checked against `ERROR_CATALOGUE` | tests/llm (T-LLM-11) |
| `llm/limits.py` (registry decides tier and max tokens) | DONE (rule only; the registry loader is Week 2) | T-LLM-40..46; approved by Nikhil 3 Dec |
| `llm/fakes.py` FakeLLM, FakeLLMCache, FakeLLMCallLog | DONE, rebuilt on the contract types; signatures changed to `generate_*(req: LLMRequest)` (nobody outside my paths used them) | T-LLM-01..15, `using_fake_llm.md` (snippet executed) |
| `llm/keys.py`, `llm/hardening.py` | DONE | T-LLM-20..33 |
| Ollama client, prompt registry loader | PLANNED (Week 2) | prompts/README.md only |
| Model benchmark, digest pinning | PLANNED (Week 3, Sathwik's GPU) | none |
| `kernel/policy` loader, validate, engine, hash | DONE (local DTOs) | T-POL-01..86, mypy strict clean |
| `config/policy/lending_policy_v1.yaml` + README | DONE (synthetic; numbers need confirmation) | T-POL-70..79 |
| Policy engine design note | DONE (two-pass flow proposed) | `policy/policy_engine_design.md` |
| Policy agent | PARTLY REAL, `IS_STUB = True`. REAL: `make_run(bundle)` builds pre-structuring facts from the store, evaluates the 11 PRE_STRUCTURING rules with the real engine, writes contract `PolicyResult`s (T-PAG-01..07, scenario A). STUB: default `run` (bundle not wired, INCONCLUSIVE), second pass over PROPOSAL rules, findings, exceptions list | `agents/policy/{agent,case_facts}.py` |
| Structuring design note / agent | DONE / STUB. `run` is inconclusive (`AGENT_STUB`), computes nothing, does not call `ctx.formulas.calc` yet. REAL: `build_proposal` adapter (hash and id) | `structuring/structuring_design.md`, `agents/structuring/contract_adapter.py`, T-PRA, T-AGS |
| Challenger design note (CRITICAL definition APPROVED 3 Dec) / agent | DONE / STUB. `run` added 4 Dec: inconclusive, `AGENT_STUB`, writes nothing, `ctx.llm` unused (registry test fixed by PR #46). REAL: `build_objection` / `build_message` adapters | `challenger/challenger_design.md`, T-OBA, T-CHL-90..92 |
| CAM design note + claim catalogue | DONE | `cam/cam_design.md` |
| CAM verifier + lexicon | DONE | T-CAM-01..55 (100% line+branch) |
| CAM claim builder, planner / agent | PLANNED / STUB. `run` is inconclusive (`AGENT_STUB`), writes no CAM. REAL: `build_sentence`, `build_cam_version` adapters (id, `compute_cam_hash`) | T-CAD, T-AGS |
| Contract adapters | DONE for policy (`kernel/policy/contract_adapter.py`, `KernelPolicyEngine` = `PolicyEnginePort`), proposal, CAM, objection, message (T-POL-90..100). Engine keeps its internal `PolicyBundle/PolicyRule/PolicyResult` (Nikhil, 3 Dec: replacing them is not worth about 160 test changes; the adapter converts at the boundary). The LLM draft types are gone (contract types, PR #37) | adapters + tests |

Decisions received (Nikhil, 2 Dec night): merge now; the synthetic policy numbers are ACCEPTED as SYNTHETIC (every value and every doc quoting one is labelled); S5 only after the PR is open, 45 minutes. The Policy agent stays partly a stub until Week 2.
