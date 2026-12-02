# Using `FakeLLM` in your tests (no Ollama, no GPU)
Import path today: `saakshya.llm.fakes` (draft port types in `saakshya.llm.draft_types`; they will move to `contracts` if CCR-002 is accepted). **Agents must not import `saakshya.llm`** (import-linter); import it in tests only, and receive it through `AgentContext.llm`.

```python
from saakshya.llm.draft_types import LLMRequest, ModelTier
from saakshya.llm.fakes import FakeLLM, failed, fallback, ok_json, ok_text

fake = FakeLLM([ok_text("The balance is {{ABB}}."), failed()])  # results are returned in order
req = LLMRequest(prompt_id="cam_reword", prompt_version=1, tier=ModelTier.LARGE)
assert fake.generate_text(req).text == "The balance is {{ABB}}."
assert fake.generate_text(req).status.value == "FAILED"  # scripted outage
assert fake.call_count == 2 and fake.requests[0].prompt_id == "cam_reword"

per_prompt = FakeLLM(by_prompt={"challenger_critique": [ok_json({"items": []})]})
```
- An empty queue behaves like a dead server (`FAILED`, `E-LLM-001`), so a forgotten script fails loudly.
- `fallback()` and `failed()` accept an error code. Use them to test your deterministic fallback path.
- `FakeLLMCache` and `FakeLLMCallLog` are in-memory versions of the two ports the real client will use.
- For agents that must not use an LLM (Policy), pass `llm=None` and assert it is never touched.
