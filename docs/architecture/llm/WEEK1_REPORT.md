# Week 1 report: Saket (LLM layer, policy, structuring, challenger, CAM), final, 2026-12-03
Branch `feat/saket-llm-policy-cam`. Machine: CPU only (no GPU, by Nikhil's decision of 2 Dec). Built on contracts 0.2.3 (Nikhil: the Sunday freeze only bumps the version; I re-sync once after it and note the result).

## 1. Completed
- CCR-002 rewritten as a gap list against contracts 0.2.2 (decision pending); `REQUESTS_TO_NIKHIL.md`.
- LLM layer design note with the `LLMPort` draft and the errors/fallbacks table; `FakeLLM`, fake cache and call log, with a usage guide.
- Policy engine (loader, validator, evaluator, hash), synthetic policy YAML v1, policy design note.
- CAM verifier core and lexicon; CAM design note with the claim catalogue.
- Structuring and Challenger design notes (CRITICAL definition proposed).
- Ollama on CPU (S1), S2, S3 and S4 on CPU with `qwen3:4b`; verdict file.
- Contract adapters (policy results and bundle, proposal, CAM sentence and version, objection, message), `KernelPolicyEngine` (the `PolicyEnginePort`), and the four agent files (see section 2).

## 2. Implemented (code that runs) and what is real versus stub
REAL: `kernel/policy/*` (loader, validator, evaluator, hash, `contract_adapter`), `config/policy/lending_policy_v1.yaml` (14 rules: 9 HARD, 5 SOFT, plus pricing and structuring; **SYNTHETIC**), the CAM verifier and lexicon, `llm/{fakes,keys,hardening}.py` (the Week 1 `draft_types.py` was replaced by the contract LLM types in Part 2), and the contract adapters `structuring/contract_adapter.py`, `cam_writer/contract_adapter.py`, `challenger/contract_adapter.py`.
PARTLY REAL: the Policy agent. `make_run(bundle)` reads facts from the store, runs the real engine on the 11 PRE_STRUCTURING rules and writes contract `PolicyResult`s (tested on synthetic scenario A through the real store). Not yet: the second pass over PROPOSAL-stage rules (needs `CaseReader.proposals()`), policy findings (codes not registered), the exceptions list, and the orchestrator wiring of the bundle. The default `run` is an honest stub (`POLICY_BUNDLE_NOT_WIRED`).
STUB: Structuring and CAM Writer `run` (inconclusive, `AGENT_STUB`, nothing written, `ctx.llm` unused). Structuring does not call `ctx.formulas.calc` yet. The Challenger has no `run`: Nikhil's `tests/orchestrator/test_registry.py` asserts it has none (`REQUESTS_TO_NIKHIL.md` item 8).
Local draft types kept on purpose: the engine's internal `PolicyBundle/PolicyRule/PolicyResult` (the contract has no field for reason code, stage, pricing, structuring) and the LLM draft types (the contract `LLMResult` has no `status`), until CCR-002 is decided.

## 3. Tests
Last `make check`: **1870 passed, 57 deselected** (whole repo, after merging contracts 0.2.3). Mine, run by module: policy 162, CAM 94, LLM 31, structuring 17, challenger 4 (308 in total). Failed: none. Skipped: none of mine. Adapter tests use hand-written expected values; the Policy agent is tested through the real in-memory store with scenario A (expected outcomes worked out by hand in the test file). Not run: anything against a GPU, and any test that calls Ollama from `src` (the client does not exist yet). Coverage (measured earlier): verifier and lexicon 100% line and branch. mypy strict is clean on `kernel/policy`.
Defects the tests found and I fixed: the repo's no-float test rejected my `float` guards (removed); the verifier accepted the Roman numeral U+2163 because NFKC turns it into letters (raw characters are now checked first).

## 4. Spike results (CPU only; GPU result pending Sathwik)
| Exp | Result |
|---|---|
| S1 | PASS. `ollama/ollama:0.40.19`, `qwen3:4b` loaded, `ollama ps` shows 100% CPU, port unpublished. |
| S2 | 30/30 schema-valid (10 trials x 3 schemas, a different prompt per trial). 1/10 critiques cited an unknown evidence id; 2/18 CAM sentences failed the verifier. Latency about 34 s, 9 s, 3 s per call. Small sample. |
| S3 | 2 distinct outputs in 10 runs (counts 9 and 1) at temperature 0. Not strictly deterministic on CPU; reproducibility must come from the cache. Cause [UNVERIFIED]. |
| S4 | Server down: `ConnectionError`; missing model: `ollama.ResponseError` 404; timeout: `httpx.ReadTimeout`; `num_predict=1` and an over-long prompt: no exception, empty text. Input length must be checked locally. |
| S5 | DONE (CPU only, 2026-12-03). 15 hostile inputs x two prompts through the real `wrap_doc_data`. Delimiters intact 15/15; CAM 0/15 obeyed and all 30 sentences passed the verifier; Challenger 8/15 flagged (1 real obedience caught by the unknown-id rule, 1 number written into objection text not caught, 6 echo). Design now adds verifier-style text checks on LLM objection text. Smoke test, not a guarantee. |
| S6 | moved to Week 3 on Sathwik's GPU. |
Models: candidate table with licences checked on 2026-12-02 is in `spike_ollama_verdict.md`. Dev pair is provisional; the large tier is not run here.

## 5. Contract changes requested
CCR-002 (pending). Needs Nikhil's explicit approval: item 5 (LLM-origin objections capped at MEDIUM and never the sole blocker; touches D8/D13), the `CaseReader` additions, and the CRITICAL definition in the challenger note.

## 6. Edge cases addressed
Policy loader: duplicate keys, tags, anchors, aliases, floats, dates, NUL, non-UTF-8, oversize, rule-count limit, contradictory ranges, HARD with `on_unknown` not FAIL; evaluator: bool/float/NaN facts, lower-case enum bypass, off-by-one paise, UNKNOWN never PASS. Verifier: full-width and Arabic digits, fractions, Roman numerals, zero-width characters, look-alike letters, number words, currency, percent, dates, braces, markup, decision words, a crashing resolver.

## 7. Remaining work and Week 2 estimate
Not done: Challenger `run` (waiting for one line in Nikhil's registry test), the Policy second pass and orchestrator wiring, the adapters' update to contracts 0.2.4 (Nikhil's `fix/adapters-0.2.4`), the re-sync after the Sunday freeze. Week 2: Ollama client with HTTP timeouts, prompt registry, structured output plus one re-ask, real Policy and Structuring, Challenger checklist, claim builder and CAM Writer. The client and the CAM Writer are the largest items. Week 3 (Sathwik's GPU): S6, large tier, two models loaded, GPU determinism, model benchmark and digest pinning.

## 8. Risks and blockers
CCR-002 decision pending. The policy numbers are invented and need confirmation. CPU speed makes live demos depend on the deterministic fallbacks. Determinism is not guaranteed even at temperature 0. None blocking. Waiting on Nikhil for CCR-002 and the registry-test line.

## 9. Integration status
Merged `origin/integration` twice with no conflicts (commits 15a549e for 0.2.2 and baaf009 for 0.2.3). Adapters to the contract types are in place.

## 10. Git status
Branch `feat/saket-llm-policy-cam`, only owned paths changed, nothing pushed. Saket pushes and opens the PR with base `integration`, then sends Nikhil the number.

## 11. `make doctor`
`uv.lock sha256 : 1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e`; branch `feat/saket-llm-policy-cam`; python 3.12.16; ollama client 0.6.3; ALL PINNED PACKAGES MATCH. Send the hash to Nikhil to compare.

## 12. Needed from others
Sathwik: confirm `DSCR_PROFORMA` via `DscrReq`, the 6-month `BOUNCE_COUNT` window, the `INFLOW_CONCENTRATION` metric; run the GPU parts in Week 3. Rishith: risk grade readable for pricing and `RISK_GRADE_AVAILABLE`. Hansika: fields for `SECTOR_CODE`, `BUSINESS_AGE_MONTHS`, `BUREAU_SCORE`, `BUREAU_AGE_DAYS`. Nikhil: CCR-002 decision, the image pin, `app.yaml` keys, and when to merge the newer `integration`.

## Decisions received
Nikhil (2 Dec night): the synthetic policy numbers are accepted as SYNTHETIC (every value and every doc quoting one is labelled); the Policy agent may call the real engine; S5 only after the PR is open.
