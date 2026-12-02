# Week 1 report: Saket (LLM layer, policy, structuring, challenger, CAM), snapshot 2026-12-02 evening
Branch `feat/saket-llm-policy-cam`. Machine: CPU only (no GPU, by Nikhil's decision of 2 Dec). Items needing the v1.0 contract freeze are marked as not done.

## 1. Completed
- CCR-002 rewritten as a gap list against contracts 0.2.2 (decision pending); `REQUESTS_TO_NIKHIL.md`.
- LLM layer design note with the `LLMPort` draft and the errors/fallbacks table; `FakeLLM`, fake cache and call log, with a usage guide.
- Policy engine (loader, validator, evaluator, hash), synthetic policy YAML v1, policy design note.
- CAM verifier core and lexicon; CAM design note with the claim catalogue.
- Structuring and Challenger design notes (CRITICAL definition proposed).
- Ollama on CPU (S1), S2, S3 and S4 on CPU with `qwen3:4b`; verdict file.

## 2. Implemented (code that runs)
`kernel/policy/*`, `config/policy/lending_policy_v1.yaml` (14 rules: 9 HARD, 5 SOFT, plus pricing and structuring), `agents/cam_writer/{verifier,lexicon}.py`, `llm/{draft_types,fakes,keys,hardening}.py`. Agent files for Policy, Structuring, Challenger and CAM Writer are markers only (`IS_STUB = True`, no `run`).

## 3. Tests
Last `make check`: **1298 passed** (whole repo). Mine, run by module: policy 144, CAM 88, LLM 31, stub markers 4. Failed: none. Skipped: none of mine. Not run: anything against a GPU, and any test that calls Ollama from `src` (the client does not exist yet). Coverage (measured earlier): verifier and lexicon 100% line and branch. mypy strict is clean on `kernel/policy`.
Defects the tests found and I fixed: the repo's no-float test rejected my `float` guards (removed); the verifier accepted the Roman numeral U+2163 because NFKC turns it into letters (raw characters are now checked first).

## 4. Spike results (CPU only; GPU result pending Sathwik)
| Exp | Result |
|---|---|
| S1 | PASS. `ollama/ollama:0.40.19`, `qwen3:4b` loaded, `ollama ps` shows 100% CPU, port unpublished. |
| S2 | 30/30 schema-valid (10 trials x 3 schemas, a different prompt per trial). 1/10 critiques cited an unknown evidence id; 2/18 CAM sentences failed the verifier. Latency about 34 s, 9 s, 3 s per call. Small sample. |
| S3 | 2 distinct outputs in 10 runs (counts 9 and 1) at temperature 0. Not strictly deterministic on CPU; reproducibility must come from the cache. Cause [UNVERIFIED]. |
| S4 | Server down: `ConnectionError`; missing model: `ollama.ResponseError` 404; timeout: `httpx.ReadTimeout`; `num_predict=1` and an over-long prompt: no exception, empty text. Input length must be checked locally. |
| S5 | not written (only if time; hardening helpers tested offline, T-LLM-30..33). |
| S6 | moved to Week 3 on Sathwik's GPU. |
Models: candidate table with licences checked on 2026-12-02 is in `spike_ollama_verdict.md`. Dev pair is provisional; the large tier is not run here.

## 5. Contract changes requested
CCR-002 (pending). Needs Nikhil's explicit approval: item 5 (LLM-origin objections capped at MEDIUM and never the sole blocker; touches D8/D13), the `CaseReader` additions, and the CRITICAL definition in the challenger note.

## 6. Edge cases addressed
Policy loader: duplicate keys, tags, anchors, aliases, floats, dates, NUL, non-UTF-8, oversize, rule-count limit, contradictory ranges, HARD with `on_unknown` not FAIL; evaluator: bool/float/NaN facts, lower-case enum bypass, off-by-one paise, UNKNOWN never PASS. Verifier: full-width and Arabic digits, fractions, Roman numerals, zero-width characters, look-alike letters, number words, currency, percent, dates, braces, markup, decision words, a crashing resolver.

## 7. Remaining work and Week 2 estimate
Not done: adapt local DTOs to contract types, agent `run()` stubs, Policy agent (all after the v1.0 freeze); S5 (optional). Week 2: Ollama client with HTTP timeouts, prompt registry, structured output plus one re-ask, real Policy and Structuring, Challenger checklist, claim builder and CAM Writer. The client and the CAM Writer are the largest items. Week 3 (Sathwik's GPU): S6, large tier, two models loaded, GPU determinism, model benchmark and digest pinning.

## 8. Risks and blockers
CCR-002 decision pending. The policy numbers are invented and need confirmation. CPU speed makes live demos depend on the deterministic fallbacks. Determinism is not guaranteed even at temperature 0. Contracts are still 0.2.2; `origin/integration` has newer merges that I have not brought into my branch (Nikhil has not asked for it).

## 9. Integration status
Built against contracts 0.2.2 (merged 2026-12-02, commit 15a549e). Local DTOs mirror CCR-002 and will become a thin adapter.

## 10. Git status
Branch `feat/saket-llm-policy-cam`, only owned paths changed, nothing pushed. Saket pushes and opens the PR with base `integration`, then sends Nikhil the number.

## 11. `make doctor`
`uv.lock sha256 : 1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e`; branch `feat/saket-llm-policy-cam`; python 3.12.16; ollama client 0.6.3; ALL PINNED PACKAGES MATCH. Send the hash to Nikhil to compare.

## 12. Needed from others
Sathwik: confirm `DSCR_PROFORMA` via `DscrReq`, the 6-month `BOUNCE_COUNT` window, the `INFLOW_CONCENTRATION` metric; run the GPU parts in Week 3. Rishith: risk grade readable for pricing and `RISK_GRADE_AVAILABLE`. Hansika: fields for `SECTOR_CODE`, `BUSINESS_AGE_MONTHS`, `BUREAU_SCORE`, `BUREAU_AGE_DAYS`. Nikhil: CCR-002 decision, the image pin, `app.yaml` keys, and when to merge the newer `integration`.

## Open questions for Saket
1. Do you accept the synthetic policy numbers in `config/policy/lending_policy_v1.yaml`?
2. Policy agent stays a stub until Week 2 (the default I took)?
