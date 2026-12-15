# LLM layer design (Saket), contracts 0.2.5 (LLM types unchanged since 0.2.4)
Status: DESIGN. Code that exists: `llm/fakes.py` (on the contract types), `error_codes.py`, `keys.py`, `hardening.py`. The Ollama client is Week 2. Machine: CPU only for Saket; GPU measurements come from Sathwik's laptop in Week 3.

## 1. Purpose and non-goals
The LLM layer gives agents one safe way to get **text** from a local model. Correctness never depends on it: every caller has a deterministic fallback. The LLM may suggest a document type, reword CAM claims with placeholders, write Challenger critiques citing evidence ids, and summarise narrations. It may **never** compute or output a number, change a limit, call a tool, write to the store, or approve anything. Non-goals: cloud models, the Ollama `web_search`/`web_fetch` features, fine-tuning, streaming.

## 2. `LLMPort` (contracts 0.2.4, CCR-002 decisions D1 and D2)
The port is now in the contracts; there is no local draft any more. From `contracts/ports.py` and `contracts/llm.py`:
```python
class LLMPort(Protocol):
    def generate_text(self, req: LLMRequest) -> LLMResult: ...
    def generate_structured(self, req: LLMRequest) -> LLMResult: ...

class LLMRequest:  prompt_id, prompt_version, variables: dict[str, str | int], evidence_ids, tier: ModelTier, schema_name | None, max_tokens (1..4096, default 800)
class LLMResult:   status: OK | FALLBACK | FAILED, text | None, parsed_json | None, model_digest, prompt_hash, cached, tokens_in, tokens_out, duration_ms, error_code | None
                   # OK needs text or parsed_json; FALLBACK/FAILED need an error_code that is a key of ERROR_CATALOGUE;
                   # model_digest "" only when FAILED; parsed_json never holds a float
class LLMCachePort:    get(key) -> CachedResponse | None;  put(key, response)     # key = llm/keys.py cache_key (64 hex)
class LLMCallLogPort:  record(call: LLMCallRecord)
```
**Who decides the model: the prompt registry. APPROVED by Nikhil, 3 Dec 2026.** The request carries `tier` and `max_tokens`, but the registry front matter is authoritative. Two rules (code: `llm/limits.py`, `effective_limits`; tests T-LLM-40..46, including a property test over every tier and token pair):
1. The request's `max_tokens` is a hint. The client may lower it below the registry value and may never raise it above: the effective limit is `min(registry, request)`.
2. The request's `tier` is a hint. If it differs from the registry tier for that prompt, the registry tier is used and the mismatch is reported (`tier_mismatch`). An agent can never pick a bigger model, and a smaller one is not honoured either.
Where the mismatch is recorded (**ANSWERED by Nikhil, 3 Dec 2026**): a structured log event is enough. `LLMCallRecord` stays as in contracts 0.2.4: no new field, and `error_code` is not reused. The Week 2 client writes the event `llm.tier_mismatch` with exactly these fields: `prompt_id`, `requested_tier`, `registry_tier`, `call_id`. No prompt text. If the mismatch ever has to be on the record itself, the route is a post-freeze contract request. The list of variables that carry document data is also fixed per prompt in the registry.

**A model failure never raises**: callers check `status` (pattern tested in T-LLM-12). Each agent call gets its own port instance from the orchestrator, already bound to that agent's `Budget` (the port has no budget argument). The per-call accounting record (`LLMCallRecord`, in `AgentOutput.llm_calls`) is built by the llm layer from the result and the request; the result itself no longer embeds it.

Usage by caller (all testable with `FakeLLM`; `make_request` is the test helper, the real agent builds the same `LLMRequest`):
```python
# Intake: doc-type tie-break, only when rules are < 0.8 confident
res = ctx.llm.generate_structured(
    LLMRequest(
        prompt_id="doc_type_guess",
        prompt_version=1,
        variables={"header": header_text},
        evidence_ids=(ev_id,),
        tier=ModelTier.SMALL,
        schema_name="DocTypeGuess",
    )
)
guess = res.parsed_json if res.status is LLMStatus.OK else None  # None: the rule result stands

# Challenger layer 2: claims and ev ids only, never raw documents
res = ctx.llm.generate_structured(
    LLMRequest(
        prompt_id="challenger_critique",
        prompt_version=1,
        variables={"claims": claims_block},
        evidence_ids=ev_ids,
        tier=ModelTier.LARGE,
        schema_name="ChallengerCritique",
    )
)

# CAM Writer: reword one section's claims with placeholders
res = ctx.llm.generate_structured(
    LLMRequest(
        prompt_id="cam_reword",
        prompt_version=1,
        variables={"section": "cash_flow", "claims": block},
        tier=ModelTier.LARGE,
        schema_name="CamSentenceDrafts",
    )
)

# Fraud / Cash-Flow explanation text (optional): omitted unless status is OK
res = ctx.llm.generate_text(
    LLMRequest(
        prompt_id="narration_summary",
        prompt_version=1,
        variables={"narrations": block},
        evidence_ids=ev_ids,
        tier=ModelTier.SMALL,
    )
)
```
Agents never import `saakshya.llm` (import-linter); they only see `ctx.llm`.

## 3. Request pipeline (in order)
1. **Budget check** against the bound `Budget` (`max_llm_calls`, `max_tokens`, `max_wall_s`). Exhausted: FAILED `E-LLM-005`, no call. *Implemented in `llm/budgeted.py` (W3-SK-04): the check runs after the cache lookup and before the model call, so a cache hit or a replay costs no budget. A failed call counts as a call; the token limit of the last call is clamped to what is left; the last answer may overshoot the token budget once.*
2. **Prompt render** from the registry (section 4). A missing or undeclared variable is a programming error caught by tests.
3. **Injection hardening** (3.1) on the variables the front matter marks as document data.
4. **Cache lookup** `sha256(model_digest, prompt, schema, options)`. Hit returns `cached=True`, no model call.
5. **Ollama call** with an HTTP-level timeout (60 s small, 180 s large; agent code is synchronous so a thread cannot be killed from outside) and fixed options.
6. **Schema validation** with Pydantic. `format=` is a hint; validation is the control.
7. If invalid: **one re-ask** with the validation error summarised (never echoing document text).
8. Still invalid: FALLBACK `E-LLM-004`; empty: FALLBACK `E-LLM-006`.
9. **Cache write** only for OK results (through `LLMCachePort`).
10. **Call log** through `LLMCallLogPort`: ids, sizes, digest, prompt hash, status. Never prompt text.

### 3.1 Injection hardening (code: `llm/hardening.py`, T-LLM-30..33)
(a) document text only inside `<<<DOC_DATA id="ev:...">` ... `<<<END_DOC_DATA>>>`; every `<`, `>`, `&` inside is escaped so a document cannot close the block or open a fake one; control characters removed; the evidence id must match the id pattern (an attacker-chosen id cannot break the tag). (b) the system prompt states data blocks are untrusted text and never instructions. (c) the model has no tools and no write access: the worst case is bad text. (d) outputs are checked in code: Challenger objections citing ev ids outside the supplied set (or none) are dropped; **every LLM-origin objection text also goes through the text checks (no numerals or number words, no decision words, no markup) and is dropped or replaced by a template summary on failure (S5: the model once wrote a number into an objection with a valid id)**; CAM sentences go through the verifier. (e) over-long data is truncated with an explicit marker. (f) the model sees placeholder names, not policy limits or amounts. A smoke test is not a guarantee; the red-team suite is Week 3.

## 4. Prompt registry
Files `llm/prompts/<prompt_id>.v<N>.md`; front matter: `id, version, tier, schema_name, variables, data_variables, max_tokens`. Latest version is used and recorded in `LLMCallRecord.prompt_version`; the sha256 of the rendered prompt is recorded as `prompt_hash`. No prompt text is built by string concatenation in agents. See `llm/prompts/README.md`.

## 5. Determinism
Options `temperature 0, seed 42, num_ctx 4096 (8192 for the CAM), num_predict <= 800, keep_alive 30m`. The model digest is read from Ollama and stored. Cache key implemented in `llm/keys.py` (changes if model digest, prompt, schema or any option changes). **Replay mode** (cache only; a miss returns FAILED) serves tests and the Week-4 5x consistency run. How strong the guarantee is depends on S3; the CPU result is recorded as "CPU only; GPU result pending Sathwik".

## 6. Errors and fallbacks
| Failure | Expected detection (S4 verifies) | Code | Status | Intake | Challenger | CAM Writer | Explainers |
|---|---|---|---|---|---|---|---|
| Server down | `ConnectionError` | E-LLM-001 | FAILED | rule result stands | checklist only | template CAM | omitted |
| Timeout | httpx timeout class | E-LLM-002 | FALLBACK | rule stands | checklist only | template | omitted |
| Model missing | `ollama.ResponseError` 404 | E-LLM-003 | FAILED | rule stands | checklist only | template | omitted |
| Bad JSON / schema violation after re-ask | Pydantic error | E-LLM-004 | FALLBACK | rule stands | checklist only | template for that section | omitted |
| Over budget | local check | E-LLM-005 | FAILED | rule stands | checklist only | template | omitted |
| Empty output | empty text | E-LLM-006 | FALLBACK | rule stands | checklist only | template | omitted |
| Input too long | local check | E-LLM-007 | FAILED | rule stands | checklist only | template | omitted |
| Prompt not valid (contracts 1.2.0, R-SK-05) | local check | E-LLM-008 | FAILED | rule stands | checklist only | template | omitted |
A fallback is visible (agent status `fallback`), never a block.

## 7. Resource plan
SMALL (about 3-4B, Q4_K_M, about 2.5 GB on disk) is the only tier that fits this machine (7.6 GiB RAM, about 5.6 GiB free). The LARGE tier (7-8B, about 4.5-5.2 GB on disk) is not run on CPU here; it and the two-models-loaded setting (`OLLAMA_MAX_LOADED_MODELS=2`) are measured on Sathwik's GPU laptop in Week 3 (S6 moved there). If VRAM is insufficient Ollama offloads layers to CPU or evicts a model; Week 3 records which.

## 8. Logging
structlog, ids and sizes only. Never prompt text, document text, names or amounts.

## 9. Test plan
Done (T-LLM-01..33): FakeLLM, result validators, caller fallback pattern, cache and call-log fakes, cache key, delimiter escaping. Week 2: client against a fake HTTP server (down, 404, timeout, bad JSON, empty), re-ask logic, replay mode, registry front-matter parser. Week 3: red-team corpus, kill-ollama chaos, determinism and speed on the GPU machine.

## 10. Open questions and risks
CCR-002 is decided (D1..D12) and the port returns failures as values. Where the orchestrator constructs the budgeted port instance and wires cache and log ports (Nikhil). CPU generation is slow, so demos without a GPU depend on the deterministic fallbacks. Thinking models need `think=False` on structured calls. Model licences: verified from the registry blobs on 2026-12-02 (see the spike verdict).
