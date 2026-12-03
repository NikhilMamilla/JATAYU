# Using `FakeLLM` in your tests (no Ollama needed)
`FakeLLM`, `FakeLLMCache` and `FakeLLMCallLog` live in `saakshya.llm.fakes` and implement the contract ports (`contracts.ports.LLMPort`, `LLMCachePort`, `LLMCallLogPort`). They build the contract types from `saakshya.contracts.llm` (`LLMRequest`, `LLMResult`, `CachedResponse`, `LLMCallRecord`); there are no draft types any more (contracts 0.2.4, CCR-002 decisions D1 and D2). **Agents must not import `saakshya.llm`** (import-linter): import it in tests only and hand it to your agent through `AgentContext.llm`.

Both port methods take one `LLMRequest` and return one `LLMResult`. A model failure comes back as a value (`status` FAILED or FALLBACK plus an `error_code`), never as an exception.

```python
from saakshya.contracts.llm import LLMStatus
from saakshya.llm.fakes import FakeLLM, failed, fallback, make_request, ok_json, ok_text

fake = FakeLLM([ok_text("The balance is {{ABB}}."), failed()])  # results come back in order
first = fake.generate_text(make_request("cam_reword", {"section": "cash_flow"}))
assert first.status is LLMStatus.OK and first.text == "The balance is {{ABB}}."
second = fake.generate_text(make_request("cam_reword"))
assert second.status is LLMStatus.FAILED  # scripted outage: use your deterministic fallback
assert fake.call_count == 2 and fake.calls[0].prompt_id == "cam_reword"

per_prompt = FakeLLM(by_prompt={"challenger_critique": [ok_json({"items": []})]})
req = make_request("challenger_critique", schema_name="ChallengerCritique")
assert per_prompt.generate_structured(req).parsed_json == {"items": []}
```

`make_request(prompt_id, variables, *, evidence_ids=(), tier=SMALL, schema_name=None, prompt_version=1, max_tokens=800)` builds a valid `LLMRequest` so a test states only what it cares about. Your agent will build the real request itself.

Rules of thumb:
- Always branch on `result.status`. Never wrap an LLM call in try/except.
- An empty queue behaves like a dead server (`FAILED`, `E-LLM-001`, empty `model_digest`), so a forgotten script fails loudly.
- `failed(code)` and `fallback(code)` take an error code that is a key of `ERROR_CATALOGUE` (`E-LLM-001` to `E-LLM-007`; names in `saakshya.llm.error_codes`). Use them to test your fallback path.
- The contract rejects an impossible result: an OK result needs `text` or `parsed_json`, a FALLBACK or FAILED result needs an `error_code`, `model_digest` may be empty only when FAILED, and `parsed_json` may not contain a float.
- `fake.calls` records `method` and the whole `request`, with shortcuts `prompt_id`, `variables`, `evidence_ids`, `schema_name`, for assertions.
- `FakeLLMCache` and `FakeLLMCallLog` are in-memory versions of the two ports the real client will use (`CachedResponse` needs a non-empty `model_digest` and `prompt_hash`).
- For an agent that must not use an LLM (Policy), pass `llm=None` and assert that it is never touched.
