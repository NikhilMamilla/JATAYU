# LLM layer design (Week 1 draft, Saket)
Status: DESIGN. Only `draft_types`, `fakes`, `keys`, `hardening` exist as code. The Ollama client is Week 2.

## 1. Purpose and non-goals
The LLM layer gives agents one safe way to get **text** from a local model. Correctness never depends on it: every caller has a deterministic fallback. The LLM may suggest a document type, reword CAM claims with placeholders, write Challenger critiques citing evidence ids, and summarise narrations. It may **never** compute or output a number, change a limit, call a tool, write to the store, or approve anything. Non-goals: cloud models, web search, the Ollama `web_search`/`web_fetch` features, fine-tuning, streaming to the UI.

## 2. `LLMPort` draft (exact shapes: CCR-002 item 1; code: `src/saakshya/llm/draft_types.py`)
```python
class LLMPort(Protocol):
    def generate_text(self, req: LLMRequest) -> LLMResult: ...
    def generate_structured(self, req: LLMRequest) -> LLMResult: ...
```
`LLMResult.status` is OK, FALLBACK or FAILED. A model failure **never raises**; the caller checks `status`.

Usage by caller (all with `FakeLLM` in tests):
```python
# Intake: doc-type tie-break (only when rules < 0.8 confident)
res = ctx.llm.generate_structured(
    LLMRequest(
        prompt_id="doc_type_guess",
        prompt_version=1,
        tier=ModelTier.SMALL,
        variables={"header_block": wrapped_text},
        schema_name="DocTypeGuess",
        max_tokens=100,
    )
)
guess = res.parsed_json if res.status is LLMStatus.OK else None  # None: rule result stands

# Challenger layer 2: critique (claims + ev ids only, never raw documents)
res = ctx.llm.generate_structured(
    LLMRequest(
        prompt_id="challenger_critique",
        prompt_version=1,
        tier=ModelTier.LARGE,
        variables={"claims_block": block, "ev_id_list": ids},
        schema_name="ChallengerCritique",
    )
)

# CAM Writer: reword one section with placeholders
res = ctx.llm.generate_structured(
    LLMRequest(
        prompt_id="cam_reword",
        prompt_version=1,
        tier=ModelTier.LARGE,
        variables={"section": "cash_flow", "claims_block": block},
        schema_name="CamSentenceDrafts",
        max_tokens=800,
    )
)
# Fraud/Cash-Flow explanation text: generate_text, optional; omitted if status != OK
```

## 3. Request pipeline (in order)
1. **Budget check** (calls, tokens, wall time from `AgentContext.budget`); exhausted gives FAILED `E-LLM-005`, no call made.
2. **Prompt render** from the registry (section 4). Undeclared or missing variable is a programming error caught in tests.
3. **Injection hardening** (section 3.1): document text is wrapped by `hardening.wrap_doc_data`; evidence ids validated.
4. **Cache lookup** by `sha256(model_digest, prompt, schema, options)`. Hit returns `cached=True` with no model call.
5. **Ollama call** with an **HTTP-level timeout** (60 s small, 180 s large) and fixed options.
6. **Schema validation** with Pydantic (`format=` JSON schema is a hint, validation is the control).
7. If invalid: **one re-ask** with the validation error summarised (no document text echoed).
8. Still invalid or empty: return FALLBACK (`E-LLM-004`) or FAILED (`E-LLM-006`).
9. **Cache write** only for OK results.
10. **Call log** record: ids, sizes, digest, prompt hash, status. Never prompt or document text.

### 3.1 Injection hardening (implemented helpers, tested T-LLM-30..33)
(a) document text only inside `<<<DOC_DATA id="ev:...">` ... `<<<END_DOC_DATA>>>`; every `<`, `>`, `&` inside is escaped, so a document cannot close the block or open a fake one; control characters removed. (b) the system prompt says data blocks are untrusted and never instructions. (c) the model has no tools and no write access: worst case is bad text. (d) outputs are checked in code: Challenger objections citing ev ids outside the supplied set are dropped; CAM sentences go through the verifier (no digits, placeholders kept, no decision words). (e) over-long data is truncated with an explicit marker. (f) the model sees placeholder names, not policy limits or amounts. **A smoke test is not a guarantee**; the red-team suite is Week 3.

## 4. Prompt registry
Files `llm/prompts/<prompt_id>.v<N>.md` with front matter (`id, version, tier, schema_name, variables, max_tokens`); see `llm/prompts/README.md`. The sha256 of the rendered prompt is recorded on every call. Agents never concatenate prompt text.

## 5. Determinism
Options: `temperature 0, seed 42, num_ctx 4096 (8192 for CAM), num_predict <= 800, keep_alive 30m`. The model digest is read from Ollama and stored. Cache key in `llm/keys.py` (changes if model, prompt, schema or any option changes). **Replay mode** (cache-only: a miss returns FAILED) is for tests and the Week-4 5x consistency run. How strong the guarantee is on GPU depends on spike S3 (not yet run).

## 6. Errors and fallbacks
| Failure | Detected as (to verify in S4) | E-LLM code | Status | Intake | Challenger | CAM Writer | Explainers |
|---|---|---|---|---|---|---|---|
| Server down | `ConnectionError` | 001 | FAILED | rule result stands | checklist only | template CAM | omitted |
| Timeout | httpx timeout class | 002 | FALLBACK | rule stands | checklist only | template | omitted |
| Model missing | `ollama.ResponseError` 404 | 003 | FAILED | rule stands | checklist only | template | omitted |
| Malformed JSON / schema violation | Pydantic error after re-ask | 004 | FALLBACK | rule stands | checklist only | template for that section | omitted |
| Empty output | empty text | 006 | FALLBACK | rule stands | checklist only | template | omitted |
| Token/call/time budget | local check | 005 | FAILED | rule stands | checklist only | template | omitted |
| Over-long input | local check | 007 | FAILED | rule stands | checklist only | template | omitted |
A fallback is visible (agent status `fallback`), never a block.

## 7. Resource plan (GPU laptop; NOT measured yet)
SMALL (~3-4B, Q4_K_M, about 2.5 GB) and LARGE (~7-8B, Q4_K_M, about 5 GB) both loaded (`MAX_LOADED_MODELS=2`) needs roughly 8-10 GB VRAM including context. If VRAM is insufficient Ollama offloads layers to CPU (slower) or evicts a model; S6 must record this. **Current machine: no NVIDIA GPU visible, 7.6 GB RAM**, so two 7B models cannot be assumed to fit; see the verdict file.

## 8. Logging
structlog, ids and sizes only. Never prompt text, document text, names or amounts.

## 9. Test plan
T-LLM (done): FakeLLM, cache fake, cache key, delimiter escaping. Week 2: client with a fake HTTP server (down, 404, timeout, bad JSON, empty), re-ask logic, replay mode, registry front-matter parser. Week 3: red-team corpus, kill-ollama chaos.

## 10. Open questions and risks
GPU availability on Saket's laptop (blocker). Contract shape of CCR-002 pending. Determinism on GPU unproven. Model licences unverified (see verdict). Thinking models need `think=False` for structured calls.
