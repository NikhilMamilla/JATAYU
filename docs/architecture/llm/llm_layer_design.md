# LLM layer design (Saket), written against contracts 0.2.2
Status: DESIGN. Code that exists: `llm/draft_types.py`, `fakes.py`, `keys.py`, `hardening.py`. The Ollama client is Week 2. Machine: CPU only for Saket; GPU measurements come from Sathwik's laptop in Week 3.

## 1. Purpose and non-goals
The LLM layer gives agents one safe way to get **text** from a local model. Correctness never depends on it: every caller has a deterministic fallback. The LLM may suggest a document type, reword CAM claims with placeholders, write Challenger critiques citing evidence ids, and summarise narrations. It may **never** compute or output a number, change a limit, call a tool, write to the store, or approve anything. Non-goals: cloud models, the Ollama `web_search`/`web_fetch` features, fine-tuning, streaming.

## 2. `LLMPort` draft
What exists today (`contracts/ports.py`, `agent_io.py`):
```python
class LLMPort(Protocol):
    def generate_text(
        self, prompt_id: str, variables: Mapping[str, str], ev_ids: tuple[EvidenceId, ...]
    ) -> LLMResult: ...
    def generate_structured(
        self, prompt_id: str, variables: Mapping[str, str], schema_name: str
    ) -> dict[str, object]: ...


# LLMResult(text: str, call: LLMCallRecord(prompt_id, model_digest min_length=1, tokens_in, tokens_out, duration_ms))
```
What CCR-002 item 1 changes (draft code in `llm/draft_types.py`; additive, parameters unchanged):
```python
class LLMStatus(StrEnum): OK, FALLBACK, FAILED
class LLMResult:  status, text: str | None, parsed_json: dict[str, JsonValue] | None, error_code: str | None, call: LLMCallRecord
class LLMCallRecord:  + prompt_version, prompt_hash, status, cached, error_code   # model_digest "" only when FAILED
def generate_structured(prompt_id, variables, schema_name, ev_ids=()) -> LLMResult   # was: dict
```
Tier (SMALL/LARGE), `max_tokens`, `schema_name` and the list of variables that carry document data are fixed per prompt in the registry front matter, so agents cannot pick a model or a token limit. **A model failure never raises**: callers check `status` (pattern tested in T-LLM-12). Each agent call gets its own port instance from the orchestrator, already bound to that agent's `Budget` (the port has no budget argument).

Usage by caller (all testable with `FakeLLM`):
```python
# Intake: doc-type tie-break, only when rules are < 0.8 confident
res = ctx.llm.generate_structured(
    "doc_type_guess", {"header": header_text}, "DocTypeGuess", (ev_id,)
)
guess = res.parsed_json if res.status is LLMStatus.OK else None  # None: the rule result stands

# Challenger layer 2: claims and ev ids only, never raw documents
res = ctx.llm.generate_structured(
    "challenger_critique", {"claims": claims_block}, "ChallengerCritique", ev_ids
)

# CAM Writer: reword one section's claims with placeholders
res = ctx.llm.generate_structured(
    "cam_reword", {"section": "cash_flow", "claims": block}, "CamSentenceDrafts"
)

# Fraud / Cash-Flow explanation text (optional)
res = ctx.llm.generate_text(
    "narration_summary", {"narrations": block}, ev_ids
)  # omitted unless status is OK
```
Agents never import `saakshya.llm` (import-linter); they only see `ctx.llm`.

## 3. Request pipeline (in order)
1. **Budget check** against the bound `Budget` (`max_llm_calls`, `max_tokens`, `max_wall_s`). Exhausted: FAILED `E-LLM-005`, no call.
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
A fallback is visible (agent status `fallback`), never a block.

## 7. Resource plan
SMALL (about 3-4B, Q4_K_M, about 2.5 GB on disk) is the only tier that fits this machine (7.6 GiB RAM, about 5.6 GiB free). The LARGE tier (7-8B, about 4.5-5.2 GB on disk) is not run on CPU here; it and the two-models-loaded setting (`OLLAMA_MAX_LOADED_MODELS=2`) are measured on Sathwik's GPU laptop in Week 3 (S6 moved there). If VRAM is insufficient Ollama offloads layers to CPU or evicts a model; Week 3 records which.

## 8. Logging
structlog, ids and sizes only. Never prompt text, document text, names or amounts.

## 9. Test plan
Done (T-LLM-01..33): FakeLLM, result validators, caller fallback pattern, cache and call-log fakes, cache key, delimiter escaping. Week 2: client against a fake HTTP server (down, 404, timeout, bad JSON, empty), re-ask logic, replay mode, registry front-matter parser. Week 3: red-team corpus, kill-ollama chaos, determinism and speed on the GPU machine.

## 10. Open questions and risks
CCR-002 pending (without it the port cannot return a failed call). Where the orchestrator constructs the budgeted port instance and wires cache and log ports (Nikhil). CPU generation is slow, so demos without a GPU depend on the deterministic fallbacks. Thinking models need `think=False` on structured calls. Model licences: verified from the registry blobs on 2026-12-02 (see the spike verdict).
