# Using `FakeLLM` in your tests (no Ollama needed)
Import path today: `saakshya.llm.fakes` (draft port types in `saakshya.llm.draft_types`; they move to `contracts` if CCR-002 is accepted, and only the import path changes). **Agents must not import `saakshya.llm`** (import-linter): import it in tests only and hand it to your agent through `AgentContext.llm`.

The call shapes match `contracts.ports.LLMPort` today (`prompt_id`, `variables`, `ev_ids`; `generate_structured` takes `schema_name`), but the result carries a `status`, because a model failure must come back as a value, never as an exception.

```python
from saakshya.llm.draft_types import LLMStatus
from saakshya.llm.fakes import FakeLLM, failed, fallback, ok_json, ok_text

fake = FakeLLM([ok_text("The balance is {{ABB}}."), failed()])  # results come back in order
first = fake.generate_text("cam_reword", {"section": "cash_flow"}, ())
assert first.status is LLMStatus.OK and first.text == "The balance is {{ABB}}."
second = fake.generate_text("cam_reword", {}, ())
assert second.status is LLMStatus.FAILED  # scripted outage: use your deterministic fallback
assert fake.call_count == 2 and fake.calls[0].prompt_id == "cam_reword"

per_prompt = FakeLLM(by_prompt={"challenger_critique": [ok_json({"items": []})]})
res = per_prompt.generate_structured("challenger_critique", {}, "ChallengerCritique", ())
assert res.parsed_json == {"items": []}
```

Rules of thumb:
- Always branch on `result.status`. Never wrap an LLM call in try/except.
- An empty queue behaves like a dead server (`FAILED`, `E-LLM-001`), so a forgotten script fails loudly.
- `failed(code)` and `fallback(code)` take an error code (`E-LLM-001` to `E-LLM-007`). Use them to test your fallback path.
- `fake.calls` records `method`, `prompt_id`, `variables`, `ev_ids`, `schema_name` for assertions.
- `FakeLLMCache` and `FakeLLMCallLog` are in-memory versions of the two ports the real client will use.
- For an agent that must not use an LLM (Policy), pass `llm=None` and assert that it is never touched.
