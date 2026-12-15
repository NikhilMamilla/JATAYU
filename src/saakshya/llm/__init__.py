"""L1 llm: Ollama client, routing, cache, structured output, prompt registry, deterministic fallback.

Owner: Saket
Allowed imports: contracts (and `ollama` inside this package only)
Status: PARTIAL (see docs/architecture/llm/STATUS.md).
  DONE in Week 1:  fakes (FakeLLM, built on the contract LLM types), keys (cache key), hardening,
                   error_codes (E-LLM names), limits (the registry decides tier and token limit).
  DONE in Week 3:  budgeted (the per-agent `LLMPort`: budget, cache, call log, replay-only mode),
                   over an `LlmEngine` interface; registry (prompt files, rendering, hardening);
                   ollama_client (the engine: pinned digest, one re-ask, failures as values).
                   Tested with a fake HTTP layer; no live-model test in CI.
  PLANNED Week 2:  Ollama client, prompt registry loader, structured output + re-ask, fallbacks.
  PLANNED Week 3:  model benchmark and digest pinning.
There is no real LLM client here yet. Nothing in this package calls the network.
"""
